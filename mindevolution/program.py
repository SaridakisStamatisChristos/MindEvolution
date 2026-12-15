"""Immutable integer expression language; no host code execution."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

LIMIT = 1_000_000_000
MAX_NODES = 63
MAX_DEPTH = 12
ARITY = {"neg": 1, "abs": 1, "add": 2, "sub": 2, "mul": 2,
         "min": 2, "max": 2, "lt": 2, "eq": 2, "div": 2,
         "mod": 2, "and": 2, "or": 2, "xor": 2, "if": 3}


def integer(value: object) -> int:
    if type(value) is not int or abs(value) > LIMIT:
        raise ValueError("expected bounded integer")
    return value


@dataclass(frozen=True, slots=True)
class Expr:
    op: str
    args: tuple[Expr, ...] = ()
    value: int | None = None

    def __post_init__(self):
        if type(self.args) is not tuple or any(type(a) is not Expr for a in self.args):
            raise ValueError("invalid children")
        if self.op in ("x", "c"):
            integer(self.value)
            if self.args or (self.op == "x" and not 0 <= self.value < 8):
                raise ValueError("invalid terminal")
        elif self.op not in ARITY or len(self.args) != ARITY[self.op] or self.value is not None:
            raise ValueError("invalid operation")

    @property
    def size(self) -> int:
        return 1 + sum(a.size for a in self.args)

    @property
    def depth(self) -> int:
        return 1 + max((a.depth for a in self.args), default=0)

    def data(self) -> list:
        return [self.op, self.value] if self.op in ("x", "c") else [self.op, *[a.data() for a in self.args]]

    @property
    def canonical(self) -> str:
        return json.dumps(self.data(), separators=(",", ":"))

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.canonical.encode()).hexdigest()

    def validate(self, width: int) -> None:
        if type(width) is not int or not 1 <= width <= 8:
            raise ValueError("invalid input width")
        count = 0
        stack = [(self, 1)]
        while stack:
            node, depth = stack.pop()
            count += 1
            if count > MAX_NODES or depth > MAX_DEPTH:
                raise ValueError("program exceeds structural budget")
            if node.op == "x" and node.value >= width:
                raise ValueError("input index outside signature")
            stack.extend((a, depth + 1) for a in node.args)

    def run(self, inputs: tuple[int, ...]) -> int:
        self.validate(len(inputs))
        for x in inputs:
            integer(x)
        return self._run(inputs)

    def _run(self, inputs: tuple[int, ...]) -> int:
        op = self.op
        if op == "x":
            return inputs[self.value]
        if op == "c":
            return self.value
        if op == "if":
            return self.args[1 if self.args[0]._run(inputs) else 2]._run(inputs)
        v = tuple(a._run(inputs) for a in self.args)
        a = v[0]
        b = v[-1]
        if op == "neg": out = -a
        elif op == "abs": out = abs(a)
        elif op == "add": out = a + b
        elif op == "sub": out = a - b
        elif op == "mul": out = a * b
        elif op == "min": out = min(a, b)
        elif op == "max": out = max(a, b)
        elif op == "lt": out = int(a < b)
        elif op == "eq": out = int(a == b)
        elif op == "div": out = a // b if b else 0
        elif op == "mod": out = a % b if b else 0
        elif op == "and": out = int(bool(a) and bool(b))
        elif op == "or": out = int(bool(a) or bool(b))
        elif op == "xor": out = int(bool(a) != bool(b))
        else: raise ValueError("unknown operation")
        return max(-LIMIT, min(LIMIT, out))


def parse(raw: str, width: int) -> Expr:
    if not isinstance(raw, str) or len(raw) > 4096:
        raise ValueError("invalid program encoding")
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ValueError("invalid program JSON") from exc
    count = 0
    def visit(node: object, depth: int) -> Expr:
        nonlocal count
        count += 1
        if count > MAX_NODES or depth > MAX_DEPTH:
            raise ValueError("program exceeds structural budget")
        if type(node) is not list or not node or type(node[0]) is not str:
            raise ValueError("invalid expression")
        op = node[0]
        if op in ("x", "c"):
            if len(node) != 2:
                raise ValueError("invalid terminal")
            return Expr(op, value=integer(node[1]))
        if op not in ARITY or len(node) != ARITY[op] + 1:
            raise ValueError("invalid operation")
        return Expr(op, tuple(visit(a, depth+1) for a in node[1:]))
    result = visit(data, 1)
    result.validate(width)
    return result


def subtrees(expr: Expr):
    yield (), expr
    for i, child in enumerate(expr.args):
        for path, subtree in subtrees(child):
            yield (i, *path), subtree


def replace(expr: Expr, path: tuple[int, ...], replacement: Expr) -> Expr:
    if not path:
        return replacement
    i, *tail = path
    children = list(expr.args)
    children[i] = replace(children[i], tuple(tail), replacement)
    return Expr(expr.op, tuple(children), expr.value)
