import unittest
from mindevolution.v8 import Expr,ExpressionError,Config,synthesize,assess
from mindevolution.v8.arithmetic import polynomial

class ExpressionTests(unittest.TestCase):
    def test_roundtrip_types_and_alias(self):
        e=Expr("record",(Expr.path("a",0),Expr.path("a",1)),("first","second"))
        x={"a":[{"n":1},True]}
        y=e.run(x)
        self.assertEqual(y,{"first":{"n":1},"second":True})
        y["first"]["n"]=99
        self.assertEqual(x["a"][0]["n"],1)
        self.assertEqual(Expr.from_data(e.data()),e)
        self.assertEqual(Expr.from_data(e.data()).digest,e.digest)
        self.assertFalse(Expr("eq",(Expr.constant(True),Expr.constant(1))).run(None))
        with self.assertRaises(ExpressionError):
            Expr("add",(Expr.constant(True),Expr.constant(1))).run(None)

    def test_bad_paths_grammar_and_lazy_condition(self):
        with self.assertRaises(ExpressionError): Expr.path("missing").run({})
        with self.assertRaises(ExpressionError): Expr.path(True)
        with self.assertRaises(ExpressionError): Expr.path(0).run({"0":1})
        with self.assertRaises(ExpressionError): Expr("record",(Expr.path(),Expr.path()),("x","x"))
        with self.assertRaises(ExpressionError): Expr.from_data({"op":"eval","args":[],"params":[]})
        with self.assertRaises(ExpressionError): Expr.constant(float("nan"))
        e=Expr("if",(Expr.constant(False),Expr.path("missing"),Expr.constant(7)))
        self.assertEqual(e.run({}),7)
        with self.assertRaises(ExpressionError):
            Expr("poly",(Expr.path(),),(0,0,1)).run(10**12)

    def test_sequences_and_graphs(self):
        self.assertEqual(Expr("sum",(Expr.path(),)).run([]),0)
        self.assertEqual(Expr("squares",(Expr.path(),)).run([-2,3]),[4,9])
        self.assertEqual(Expr("positive",(Expr.path(),)).run([-1,0,2]),[2])
        with self.assertRaises(ExpressionError): Expr("sum",(Expr.path(),)).run([True])
        g={"edges":[[1,2],[3],[3],[]],"start":0,"goal":3}
        self.assertEqual(Expr("path_graph",(Expr.path(),)).run(g),[0,1,3])
        self.assertEqual(Expr("game",(Expr.path(),)).run(g),-1)

class ArithmeticTests(unittest.TestCase):
    def test_exact_fits_and_rejection(self):
        self.assertEqual(polynomial([(x,7*x*x-3*x+2) for x in range(-4,5)],2),(2,-3,7))
        self.assertIsNone(polynomial([(0,0),(0,1),(1,1)],1))
        self.assertIsNone(polynomial([(0,0),(2,1)],1))
        self.assertIsNone(polynomial([(1,2),(1,2)],1))
        self.assertIsNone(polynomial([(0,0),(1,1),(2,5)],1))

class SynthesisTests(unittest.TestCase):
    def check(self,f,inputs,config=Config()):
        pairs=[[x,f(x)] for x in inputs]
        r=synthesize(pairs[:8],pairs[8:12],config)
        self.assertEqual(r.training["correct"],8,r.data())
        self.assertEqual(r.selection["correct"],4,r.data())
        self.assertEqual(assess(r.program,pairs[12:])["correct"],len(pairs)-12,r.data())
        self.assertLessEqual(r.evaluations,config.budget)
        return r

    def test_nested_and_composition(self):
        xs=[{"outer":{"inner":{"data":x}},"noise":x*x} for x in range(-9,9)]
        self.check(lambda a:3*a["outer"]["inner"]["data"]+7,xs)
        self.check(lambda a:{"left":[2*a["outer"]["inner"]["data"]+1,3*a["outer"]["inner"]["data"]-2],"right":a["outer"]["inner"]["data"]**2},xs)
        r=synthesize([[x,3*x["outer"]["inner"]["data"]+7] for x in xs[:8]],
                     [[x,3*x["outer"]["inner"]["data"]+7] for x in xs[8:12]],Config(max_path=1))
        self.assertLess(r.selection["correct"],4)

    def test_offset_distance_and_cubic(self):
        xs=[[x,(x*x)%17-8] for x in range(-9,9)]
        self.check(lambda a:abs(a[0]-a[1])+7,xs)
        self.check(lambda a:3*a[0]**3-2*a[0]**2+5*a[0]-6,xs)

    def test_variable_length_and_disjointness(self):
        xs=[[x,-2,4]+[x+1]*(abs(x)%4) for x in range(-9,9)]
        self.check(lambda a:[v*v for v in a],xs)
        with self.assertRaises(ValueError): synthesize([[1,2],[2,3]],[[2,3]])
        with self.assertRaises(ValueError): synthesize([[1,2],[1,3]],[[2,3]])
        with self.assertRaises(ValueError): Config(budget=0)
        r=synthesize([[1,2],[2,3],[3,4]],[[4,5]],Config(budget=32))
        self.assertLessEqual(r.evaluations,32)
        self.assertGreaterEqual(r.behavioral_signatures,1)

    def test_repeatability(self):
        tr=[[x,5*x-3] for x in range(-4,4)]
        ho=[[x,5*x-3] for x in range(10,15)]
        a=synthesize(tr,ho)
        b=synthesize(tr,ho)
        self.assertEqual(a.data(),b.data())
        self.assertEqual(assess(a.program,[[100,497]])["correct"],1)

if __name__=="__main__":
    unittest.main()
