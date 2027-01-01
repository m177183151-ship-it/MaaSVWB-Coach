import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'agent'))
from coach.tactics import *

class Projections(unittest.TestCase):
    def setUp(self):
        self.s=GameState(10,2,12,2,6,True,0,((STORM,2),(HEAL,8),(SONG,3)))

    def test_order(self):
        result=search(self.s)['routes'][0]
        self.assertTrue(result['lethal'])
        self.assertIn('第2张',result['steps'][0])
        self.assertEqual(self.s.me,2)

    def test_ward_cost_and_slots(self):
        s=replace(self.s,slots=None,grave=None,attack=9,open=False)
        self.assertFalse(list(s.moves()))
        self.assertFalse(list(replace(s,slots=2,hand=((SNAKE,None),)).moves()))

    def test_equal_hp(self):
        s=replace(self.s,me=3,them=3,hand=((LOW,2),))
        self.assertFalse(list(s.moves()))
        self.assertEqual(next(replace(s,me=4).moves())[1].them,0)

    def test_efficient(self):
        s=replace(self.s,me=10,them=2,attack=2)
        self.assertEqual(search(s)['routes'][0]['pp'],10)
        self.assertEqual(search(s,0)['limited'],True)

    def test_grave(self):
        s=replace(self.s,hand=((SONG,3),)*2)
        self.assertEqual(search(s)['routes'][0]['damage'],2)
