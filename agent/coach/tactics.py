"""Immutable damage projections. No implicit base costs or inferred combat permission."""
from dataclasses import dataclass, replace
import time
from battle_engine.models import BattleState, CardEffects, Target
from battle_engine.simulation import damage_after
from .store import BATTLE, CARDS, PARTIAL

SONG, HEAL, STORM, CAPTAIN, LOW, SNAKE = PARTIAL
RULES = {k:CardEffects(**BATTLE[k]['effects']) for k in PARTIAL[3:]}
RULES.update({SONG:CardEffects(leader_damage=2),HEAL:CardEffects(leader_damage=4),
              STORM:CardEffects(leader_damage=8,self_damage=2)})
MODES={SONG:'唤灵 6',HEAL:'直伤回复',STORM:'疾驰攻击主战者',SNAKE:'指定主战者'}
FACE=Target('enemy_leader')

@dataclass(frozen=True)
class GameState:
    pp:int
    me:int
    them:int
    slots:int|None
    grave:int|None
    open:bool
    attack:int
    hand:tuple[tuple[str,int|None],...]
    cap:int=20

    def __post_init__(self):
        for x,a,b in ((self.pp,0,20),(self.me,0,self.cap),(self.them,-99,99),
                      (self.slots,0,5),(self.grave,0,999),(self.attack,0,99)):
            if x is not None and (type(x)!=int or not a<=x<=b):
                raise ValueError('状态值超出范围')
        if len(self.hand)>9 or any(c is not None and (type(c)!=int or not 0<=c<=99) for _,c in self.hand):
            raise ValueError('手牌或费用超出范围')

    def moves(self):
        if self.me<=0 or self.them<=0:
            return
        if self.open and self.attack:
            yield -1,replace(self,attack=0,them=self.them-self.attack)
        battle=BattleState(self.pp,self.slots or 0,not self.open,(),ally_health=self.me,enemy_health=self.them)
        seen=set()
        for i,(cid,cost) in enumerate(self.hand):
            if cid not in RULES or cost is None or cost>self.pp or (cid,cost) in seen:
                continue
            seen.add((cid,cost))
            body=CARDS[cid]['type']=='follower'
            if (body and not self.slots) or (cid==STORM and not self.open):
                continue
            if cid==SONG and (self.grave or 0)<6:
                continue
            hp,enemy=damage_after(RULES[cid],battle,FACE)
            if hp<=0 or enemy>=self.them:
                continue
            yield i,replace(self,pp=self.pp-cost,me=min(self.cap,hp+4) if cid==HEAL else hp,
                            them=enemy,slots=self.slots-1 if body else self.slots,
                            grave=self.grave-6 if cid==SONG else self.grave,
                            hand=self.hand[:i]+(('',None),)+self.hand[i+1:])

    def describe(self,i):
        if i<0:
            return f'已确认场攻 {self.attack}'
        cid,cost=self.hand[i]
        return f'第{i+1}张 {CARDS[cid]["name"]}（{cost} PP）'+MODES.get(cid,'')

def search(start,seconds=.35,preference=None):
    if start.me<=0 or start.them<=0:
        raise ValueError('请输入存活双方的生命值')
    deadline=time.perf_counter()+seconds
    stack=[(start,())]
    visited=set()
    best=[]
    while stack and time.perf_counter()<deadline:
        state,path=stack.pop()
        if state in visited:
            continue
        visited.add(state)
        if path:
            lethal=state.them<=0
            rank=(lethal,state.pp if lethal else -state.them,state.me,state.pp,-len(path))
            best.append((rank,path,state))
        stack.extend((after,path+(i,)) for i,after in state.moves())
    def key(row):
        rank,path,_=row
        i=path[0]
        prior=preference.get(start.hand[i][0],0) if preference and i>=0 else 0
        return (*rank,prior)
    rows=[]
    for rank,path,end in sorted(best,key=key,reverse=True)[:3]:
        rows.append(dict(steps=[start.describe(i) for i in path],damage=start.them-end.them,
                         hp=end.me,enemy=max(end.them,0),pp=end.pp,lethal=rank[0],
                         reason='达到斩杀线，优先保留 PP' if rank[0] else '优先提高可确认伤害，再比较剩余生命和 PP'))
    return dict(routes=rows,limited=bool(stack),states=len(visited))
