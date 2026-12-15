"""Immutable runtime-typed expression language. No generated Python execution."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json

from ..ecosystem.laws import (
    LawError, canonical, validate_value, shortest_path, winning_move,
)

MAX_NODES = 256
MAX_DEPTH = 24
MAX_PATH = 8
MAX_INTEGER = 10**12

class ExpressionError(ValueError):
    """Invalid expression, type, path, or result."""

def integer(x):
    if type(x) is not int or abs(x)>MAX_INTEGER:
        raise ExpressionError("bounded integer required")
    return x

def boolean(x):
    if type(x) is not bool:
        raise ExpressionError("Boolean required")
    return x

def array(x):
    if type(x) is not list:
        raise ExpressionError("array required")
    return x

def sequence(x):
    if type(x) not in (str,list):
        raise ExpressionError("sequence required")
    return x

def checked(value):
    try:
        return validate_value(value)
    except LawError as exc:
        raise ExpressionError(str(exc)) from exc

_ARITY = {"path":0,"constant":0,"poly":1,"add":2,"sub":2,"mul":2,
          "abs":1,"neg":1,"lt":2,"eq":2,"xor":2,"not":1,"boolint":1,
          "if":3,"sum":1,"length":1,"minimum":1,"maximum":1,
          "reverse":1,"sort":1,"squares":1,"positive":1,"path_graph":1,
          "game":1,"list":None,"record":None}

@dataclass(frozen=True, slots=True)
class Expr:
    op: str
    args: tuple[Expr,...] = ()
    params: tuple[str|int,...] = ()

    def __post_init__(self):
        if type(self.op) is not str or self.op not in _ARITY:
            raise ExpressionError("unknown operation")
        if type(self.args) is not tuple or any(type(a) is not Expr for a in self.args):
            raise ExpressionError("immutable child expressions required")
        if type(self.params) is not tuple:
            raise ExpressionError("immutable parameters required")
        arity=_ARITY[self.op]
        if arity is not None and len(self.args)!=arity:
            raise ExpressionError("wrong arity")
        if self.op=="path":
            if len(self.params)>MAX_PATH or any(not (
                (type(k) is int and 0<=k<256) or (type(k) is str and len(k)<=128)
            ) for k in self.params):
                raise ExpressionError("invalid path")
        elif self.op=="constant":
            if len(self.params)!=1 or type(self.params[0]) is not str:
                raise ExpressionError("invalid constant")
            try:
                value=json.loads(self.params[0])
                checked(value)
                if canonical(value)!=self.params[0]:
                    raise ExpressionError("noncanonical constant")
            except (ValueError,TypeError,RecursionError) as exc:
                raise ExpressionError("invalid constant") from exc
        elif self.op=="poly":
            if not 1<=len(self.params)<=4:
                raise ExpressionError("polynomial degree exceeds grammar")
            for c in self.params: integer(c)
        elif self.op=="record":
            if len(self.params)!=len(self.args) or len(self.params)>128 or any(type(k) is not str or len(k)>128 for k in self.params):
                raise ExpressionError("invalid record fields")
            if tuple(sorted(set(self.params)))!=self.params:
                raise ExpressionError("record fields must be unique and sorted")
        elif self.params:
            raise ExpressionError("unexpected parameters")
        if self.size>MAX_NODES or self.depth>MAX_DEPTH:
            raise ExpressionError("expression exceeds grammar budget")

    @classmethod
    def path(cls,*keys):
        return cls("path",params=keys)

    @classmethod
    def constant(cls,value):
        return cls("constant",params=(canonical(checked(value)),))

    @property
    def size(self):
        return 1+sum(a.size for a in self.args)

    @property
    def depth(self):
        return 1+max((a.depth for a in self.args),default=0)

    @property
    def cost(self):
        # Penalize literal size and path/coefficients as well as operator count.
        return self.size+sum(len(str(p)) for p in self.params)+sum(a.cost-a.size for a in self.args)

    def data(self):
        return {"op":self.op,"args":[a.data() for a in self.args],"params":list(self.params)}

    @classmethod
    def from_data(cls,data):
        def read(d,depth,budget):
            budget[0]-=1
            if depth>MAX_DEPTH or budget[0]<0 or type(d) is not dict or set(d)!={"op","args","params"}:
                raise ExpressionError("invalid serialized expression")
            if type(d["args"]) is not list or type(d["params"]) is not list:
                raise ExpressionError("invalid expression arrays")
            return cls(d["op"],tuple(read(a,depth+1,budget) for a in d["args"]),tuple(d["params"]))
        return read(data,1,[MAX_NODES])

    @property
    def digest(self):
        return hashlib.sha256(canonical(self.data()).encode()).hexdigest()

    def run(self,value):
        checked(value)
        # Serialization detaches output from input and constants.
        return json.loads(canonical(checked(self._run(value))))

    def _run(self,x):
        op=self.op
        if op=="path":
            v=x
            for key in self.params:
                if type(key) is str and type(v) is dict and key in v:
                    v=v[key]
                elif type(key) is int and type(v) is list and key<len(v):
                    v=v[key]
                else:
                    raise ExpressionError("missing or mistyped path")
            return v
        if op=="constant":
            return json.loads(self.params[0])
        if op=="if":
            return self.args[1 if boolean(self.args[0]._run(x)) else 2]._run(x)
        values=[a._run(x) for a in self.args]
        if op=="list": return values
        if op=="record": return dict(zip(self.params,values))
        if op=="poly":
            z=integer(values[0])
            acc=0
            for c in reversed(self.params):
                acc=integer(acc*z+c)
            return acc
        if op in ("add","sub","mul","lt"):
            a,b=map(integer,values)
            if op=="lt": return a<b
            return integer(a+b if op=="add" else a-b if op=="sub" else a*b)
        if op=="eq": return canonical(values[0])==canonical(values[1])
        if op=="xor": return boolean(values[0]) != boolean(values[1])
        v=values[0]
        if op=="not": return not boolean(v)
        if op=="boolint": return int(boolean(v))
        if op=="abs": return abs(integer(v))
        if op=="neg": return integer(-integer(v))
        if op=="sum": return integer(sum(integer(a) for a in array(v)))
        if op=="length":
            if type(v) not in (str,list,dict): raise ExpressionError("sized value required")
            return len(v)
        if op in ("minimum","maximum"):
            nums=[integer(a) for a in array(v)]
            if not nums: raise ExpressionError("nonempty array required")
            return (min if op=="minimum" else max)(nums)
        if op=="reverse": return sequence(v)[::-1]
        if op=="sort": return sorted(sequence(v),key=canonical)
        if op=="squares": return [integer(integer(a)**2) for a in array(v)]
        if op=="positive": return [integer(a) for a in array(v) if integer(a)>0]
        try:
            if op=="path_graph": return shortest_path(v)
            if op=="game": return winning_move(v)
        except (LawError,TypeError,KeyError,IndexError) as exc:
            raise ExpressionError("invalid graph input") from exc
        raise ExpressionError("unimplemented operator")
