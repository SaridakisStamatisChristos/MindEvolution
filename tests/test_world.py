import unittest
from mindevolution.program import Expr, parse
from mindevolution.store import Store
from mindevolution.world import World, line_world, learn_world

class WorldTests(unittest.TestCase):
    def test_policy_evolution_and_external_rollout(self):
        with Store(":memory:") as store:
            result = learn_world(store,line_world(),name="navigation")
            self.assertTrue(result["accepted"])
            self.assertEqual(result["world_before"],10)
            self.assertEqual(result["world_after"],20)
            _,policy = store.current("navigation")
            external = line_world(30).evaluate(policy)
            self.assertEqual(sum(ok for ok,_ in external.values()),60)
            self.assertEqual(policy.run((-15,)),1)
            self.assertEqual(policy.run((15,)),0)
            store.rollback("navigation")
            self.assertEqual(store.current("navigation")[1].run((-15,)),0)

    def test_world_registry_and_gate(self):
        world = line_world(3)
        self.assertEqual(World.from_data(world.data()),world)
        with Store(":memory:") as store:
            goal = world.curriculum("nav")
            store.register(goal,world=world)
            with self.assertRaises(ValueError):
                store.register(goal,world=line_world(4))
            rid,_ = store.current("nav")
            self.assertFalse(store.promote("nav",rid,Expr("c",value=1),{}))
            self.assertEqual(store.history("nav")[-1]["kind"],"reject")
            self.assertIn("world regression",store.history("nav")[-1]["detail"])
            self.assertEqual(store.current("nav")[0],rid)

    def test_invalid_action_and_cycle(self):
        world = line_world(3)
        self.assertFalse(world.rollout(Expr("c",value=9),0)[0])
        self.assertFalse(world.rollout(Expr("c",value=0),0)[0])
        self.assertEqual(world.rollout(parse('["lt",["x",0],["c",0]]',1),0),(True,3))

    def test_invalid_world(self):
        with self.assertRaises(ValueError):
            World(((0,),(1,),(2,)),((0,0),(0,0),(0,9)),frozenset({1}))
        with self.assertRaises(ValueError):
            World(((0,),(0,),(2,)),((0,0),(0,0),(0,0)),frozenset({1}))
