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

class CoachChecks(unittest.TestCase):
    def test_mask_matches_projection(self):
        from coach.arena import mask, COST
        import numpy as np
        rng=np.random.default_rng(111)
        for _ in range(250):
            me,them,pp,grave,slots,opened=map(int,rng.integers([1,1,0,0,0,0],[21,21,11,13,6,2]))
            state=GameState(pp,me,them,slots,grave,bool(opened),0,tuple(zip(PARTIAL,map(int,COST))))
            legal=mask(*(np.array([v]) for v in [me,them,pp,grave,slots,bool(opened)]),
                       np.ones((1,6)),COST[None,:])[0]
            self.assertEqual(set(np.where(legal)[0]),{i for i,_ in state.moves()} or {6})

    def test_symmetry(self):
        from coach.arena import benchmark
        self.assertEqual(benchmark('greedy','greedy',32)['score'],.5)

    def test_blank(self):
        import numpy as np
        from coach.vision import scan
        self.assertFalse(scan(np.zeros((720,1280,3),'uint8')))

    def test_ocr_title(self):
        from coach.vision import identify
        self.assertEqual(identify('信仰天使·迪纳'),'11002110')
        self.assertIsNone(identify('信仰'))

    def test_no_base_cost(self):
        from coach.service import Live
        from unittest.mock import Mock,patch
        r=Mock(_phase_hits=2,phase='playing',_pending_phase='playing')
        r.session.history=[]
        r.backend.read_follower_count.return_value=None
        r.coach_hand.cards=[Mock(card=Mock(card_id=STORM,observed_cost=8))]
        live=Live()
        with patch('coach.vision.scan',return_value=dict(layout='展开',hand=[],stats={})),patch.object(live,'publish') as send:
            live.observe(r,object())
            self.assertIsNone(send.call_args.args[0]['hand'][0]['cost'])

    def test_two_frames_and_reset(self):
        from coach.service import Live
        from unittest.mock import patch
        live=Live()
        s=dict(phase='playing',stats=dict(me=12,them=6,handSize=1,pp=2),
               hand=[dict(id=SNAKE,cost=2)])
        with patch('coach.service.record') as record,patch('coach.service.save') as save:
            live.publish(s)
            self.assertFalse(record.called)
            live.publish(s)
            self.assertIn('3 伤',save.call_args.args[1]['advice'])
            live.publish(s)
            self.assertEqual(record.call_count,1)
            live.publish({})
            self.assertNotIn('3 伤',save.call_args.args[1]['advice'])

    def test_unknown_and_blocked(self):
        from coach.service import plan
        self.assertIn('没有可计算',plan(dict(cards='苇剑:?,伽罗塔德:1',pp='10',me=10,them=5,slots=3)))

