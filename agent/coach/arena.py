"""Headless two-player damage decision drills. One choice per side per round.
Resources reset each round, hidden action offers are redrawn independently.
No game client, ranked results, or unsupported card effects enter this benchmark.
"""
import numpy as np
from .store import PARTIAL, CARDS
from .tactics import RULES

COST=np.array([CARDS[i]['base_cost'] for i in PARTIAL])
HIT=np.array([RULES[i].leader_damage for i in PARTIAL]+[0])
SELF=np.array([RULES[i].self_damage for i in PARTIAL]+[0])
WIDTH=6+len(PARTIAL)*2

def features(me,them,pp,grave,slots,opened,counts,costs):
    return np.column_stack((me/20,them/20,pp/10,grave/12,slots/5,opened,
                            counts/4,costs/10)).astype('float32')

def logits(x,w):
    return np.tanh(x@w[0].T+w[1])@w[2].T+w[3]

def prior(state,model):
    counts=np.zeros(6)
    costs=COST.copy()
    for cid,c in state.hand:
        if cid in PARTIAL and c is not None:
            j=PARTIAL.index(cid)
            costs[j]=min(costs[j],c) if counts[j] else c
            counts[j]+=1
    x=features(state.me,state.them,state.pp,state.grave or 0,state.slots or 0,state.open,
               counts[None,:],costs[None,:])
    return dict(zip(PARTIAL,logits(x,[np.array(a,dtype='f') for a in model['weights']])[0]))

def mask(me,them,pp,grave,slots,opened,counts,costs):
    ok=(counts>0)&(costs<=pp[:,None])&(me[:,None]>SELF[:6])
    ok[:,0]&=grave>=6
    ok[:,1:4]&=slots[:,None]>0
    ok[:,2]&=opened
    ok[:,4]&=(me>them)|((me==them)&(me>3))
    return np.column_stack((ok,~ok.any(1)))

def play(n,seed,weights,rival=None):
    rng=np.random.default_rng(seed)
    hp=rng.integers(7,21,(2,n))
    steps=[]
    live=np.arange(n)
    for turn in range(24):
        if not len(live):
            break
        side=turn%2
        k=len(live)
        me,them=hp[side,live],hp[1-side,live]
        pp=rng.integers(4,11,k)
        grave=rng.integers(0,13,k)
        slots=rng.integers(0,6,k)
        opened=rng.random(k)<.75
        counts=rng.multinomial(4,[1/6]*6,k)
        costs=np.tile(COST,(k,1))
        legal=mask(me,them,pp,grave,slots,opened,counts,costs)
        x=features(me,them,pp,grave,slots,opened,counts,costs)
        actor=weights if rival is None or side==0 else rival
        if isinstance(actor,str):
            score=rng.random((k,7)) if actor=='random' else np.broadcast_to(HIT,(k,7))
        else:
            score=logits(x,actor)
            if rival is None:
                score+=rng.gumbel(size=score.shape)
        chosen=np.where(legal,score,-np.inf).argmax(1)
        if rival is None:
            steps.append((live,side,x,legal,chosen))
        hp[side,live]=np.minimum(20,me-SELF[chosen]-3*((chosen==4)&(me==them))+4*(chosen==1))
        hp[1-side,live]-=HIT[chosen]
        live=live[hp[1-side,live]>0]
    outcome=(hp[1]<=0).astype(int)-(hp[0]<=0).astype(int)
    if rival is not None:
        return outcome
    return (np.vstack([s[2] for s in steps]),np.vstack([s[3] for s in steps]),
            np.concatenate([s[4] for s in steps]),
            np.concatenate([outcome[idx]*(1-2*side) for idx,side,*_ in steps]).astype('f'),
            int((outcome==0).sum()))

def benchmark(weights,enemy,n=512):
    scores=np.concatenate([play(n,912340000,weights,enemy),-play(n,912340000,enemy,weights)])
    return dict(wins=int((scores>0).sum()),losses=int((scores<0).sum()),draws=int((scores==0).sum()),
                total=len(scores),score=float(.5+scores.mean()/2))
