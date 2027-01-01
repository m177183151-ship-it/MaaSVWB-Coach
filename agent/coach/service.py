"""Read-only bridge from the upstream independent tracker to the coach view."""
import json
import re
import time
from datetime import datetime
from .store import CARDS, HOME, PARTIAL, db, record, save, read, tips, LIB
from .tactics import GameState, search

LABELS={'me':'我方生命','them':'对方生命','pp':'我方 PP','cap':'上限','theirPP':'对方 PP',
        'theirCap':'上限','grave':'墓场','theirGrave':'对方墓场','handSize':'手牌','theirHand':'对方手牌',
        'deckLeft':'牌库','theirDeck':'对方牌库','ally':'我方随从','enemy':'对方随从','ward':'疑似守护位'}
ALIASES={'演唱会':PARTIAL[0],'苇剑':PARTIAL[1],'伽罗塔德':PARTIAL[2],'队长':PARTIAL[3],
         '炸裂':PARTIAL[4],'蛇神':PARTIAL[5]}
PHASES={'playing':'我方回合','opponent':'对方回合','mulligan':'换牌','ended':'已结束'}

def card_id(name):
    if name in CARDS:
        return name
    if name in ALIASES:
        return ALIASES[name]
    ids=[c for c,t in CARDS.items() if name and (t['name']==name or name in t['aliases'])]
    if len(ids)!=1:
        raise ValueError(f'请用卡牌 ID 或精确名称确认「{name}」')
    return ids[0]

def plan(data):
    hand=[]
    for token in re.split(r'[,，;\n；]+',data.get('cards','')):
        if not token.strip():
            continue
        name,_,cost=token.strip().replace('：',':').partition(':')
        hand.append((card_id(name.strip()) if name.strip()!='?' else '',
                     int(cost) if cost.strip().isdigit() else None))
    def optional(k):
        return int(data[k]) if str(data.get(k,'')).strip().isdigit() else None
    if any(optional(k) is None for k in ('pp','me','them')):
        raise ValueError('请先确认双方生命和当前 PP')
    state=GameState(optional('pp'),optional('me'),optional('them'),optional('slots'),optional('grave'),
                    data.get('open') is True,optional('attack') or 0,tuple(hand))
    model=read(HOME/'models/active.json')
    pref=None
    if model:
        from .arena import prior
        pref=prior(state,model)
    result=search(state,preference=pref)
    lines=[]
    for n,row in enumerate(result['routes'],1):
        label='条件斩杀' if row['lethal'] else f"{row['damage']} 伤"
        lines.append(f"{n}  ·  {label}    余 {row['pp']} PP    生命 {row['hp']} / {row['enemy']}\n"+
                     ' → '.join(row['steps'])+'\n'+row['reason'])
    if not lines:
        lines.append('当前已确认信息下没有可计算的直伤路线。')
    skipped=[str(i+1) for i,(c,cost) in enumerate(hand) if c not in PARTIAL or cost is None]
    if skipped:
        lines.append('未计入手牌位次  '+ '、'.join(skipped)+'  ·  现费未知或效果未支持')
    if result['limited']:
        lines.append('已到达搜索时限，显示此前找到的路线。')
    if model:
        lines.append(f"同分排序模型  {model['games']:,} 局")
    return '\n\n'.join(lines)

def present(s,source):
    if s.get('phase')=='home':
        return dict(summary='已识别主界面',advice='等待对局画面。')
    if not s:
        return {'summary':'画面未确认，等待可识别的战场','advice':'暂无建议'}
    stats=s.get('stats',{})
    hand=s.get('hand',[])
    phase=s.get('phase')
    text=[f"{source}  ·  {PHASES.get(phase,'回合未知')}  ·  {s.get('layout','未知')}  ·  第 {s.get('turn','?')} 回合"]
    if s.get('outcome'):
        text.append('结算  '+s['outcome'])
    keys=list(LABELS)
    for i in range(0,len(keys),4):
        text.append('    '.join(f"{LABELS[k]} {stats.get(k,'?')}" for k in keys[i:i+4]))
    tokens=[]
    for i,c in enumerate(hand,1):
        price=c.get('cost') if c.get('cost') is not None else '?'
        tokens.append(f"{c.get('id') or '?'}:{price}")
        text.append(f"{i}    {c.get('name') or '待核对'}    {price} PP    匹配分 {c.get('score',0):.2f}")
    if s.get('draw'):
        text.append('下一抽估计    '+s['draw'])
    if s.get('public'):
        names=tips(s['public'])
        text.append(f"公开牌匹配（库 {LIB['version']}）  {len(names)} 套  "+'、'.join(names[:3]))
    data={**stats,'cards':','.join(tokens)}
    advice='请核对手牌及现费后手动试算。'
    if phase=='playing' and hand and len(hand)==stats.get('handSize'):
        try:
            advice=plan(data)
        except ValueError as e:
            advice=str(e)
    elif phase=='opponent':
        advice='对方回合，暂停出牌建议。'
    return {'summary':'\n'.join(text),'advice':advice,'fields':data,'raw':s}

def signature(s):
    return (s.get('phase'),s.get('layout'),s.get('turn'),s.get('stats'),
            [(c.get('id'),c.get('cost')) for c in s.get('hand',[])],s.get('events'),s.get('outcome'))

class Live:
    def __init__(self,dest=HOME/"live.json"):
        self.dest=dest
        self.last=self.committed=None

    def publish(self,s):
        sig=signature(s)
        if sig!=self.last or not s:
            out=present({},'')
            self.last=sig
        else:
            out=present(s,'连续两帧')
            if self.committed!=sig:
                record('实战',out)
                self.committed=sig
        save(self.dest,out)

    def observe(self,runner,frame):
        if runner._phase_hits<2 or frame is None or runner._pending_phase!=runner.phase or runner.phase not in PHASES:
            self.publish({})
            return
        from .vision import scan
        result=scan(frame,runner.phase) if runner.phase!='ended' else dict(phase='ended',stats={})
        if not result:
            self.publish({})
            return
        session=runner.session
        result.update(turn=session.turn,events=session.history)
        stats=result['stats']
        if runner.phase=='ended':
            from pipeline_nodes import BATTLE_VICTORY, BATTLE_DEFEAT
            won=runner.backend.probe(BATTLE_VICTORY,frame)
            lost=runner.backend.probe(BATTLE_DEFEAT,frame)
            result['outcome']='胜' if won and not lost else '负' if lost and not won else '未知'
        if runner.phase=='playing':
            backend=runner.backend
            for side in ('ally','enemy'):
                count=backend.read_follower_count(side,frame=frame)
                if count:
                    stats[side]=count
            if stats.get('enemy'):
                wards=backend.read_ward_indexes(stats['enemy'],frame=frame)
                if wards:
                    stats['ward']=list(wards)
            obs=runner.coach_hand
            if obs and obs.complete and obs.cards:
                # HandObserver's observed_cost is the catalog base. Keep only actual gem OCR.
                gems=result.get('hand',[]) if result.get('layout')=='展开' else []
                merged=[]
                for index,item in enumerate(obs.cards):
                    gem=gems[index] if len(gems)==len(obs.cards) else {}
                    cid=item.card.card_id
                    if gem.get('id') and gem['id']!=cid:
                        cid=None
                    merged.append(dict(id=cid,name=item.name if cid else None,
                        cost=gem.get('cost') if cid else None,score=item.score if cid else 0))
                result.update(layout='展开 · Maa',hand=merged)
                stats['handSize']=len(obs.cards)
        deck=session.tracker
        if deck.total_remaining and not (deck.unknown_count or deck.pending_gain or deck.pending_loss):
            counts=deck.remaining
            if sum(counts.values())==deck.total_remaining==stats.get('deckLeft'):
                result['draw']='、'.join(f"{CARDS[k]['name']} {n/deck.total_remaining:.1%}" for k,n in
                    sorted(counts.items(),key=lambda t:-t[1])[:3] if k in CARDS and n)
        result['public']=[e['card_id'] for e in session.history if e['kind']=='opponent' and e['card_id'] in CARDS]
        self.publish(result)

def review():
    with db() as con:
        rows=con.execute('SELECT t,kind,data FROM log ORDER BY t DESC LIMIT 30').fetchall()
    lines=[]
    for t,kind,data in rows:
        s=json.loads(data)
        lines.append(f"{datetime.fromtimestamp(t/1e9):%m-%d %H:%M:%S}    {kind}\n"+
                     s.get('summary','')+'\n'+s.get('advice',''))
    return '\n\n'.join(lines) or '暂无本地记录'
