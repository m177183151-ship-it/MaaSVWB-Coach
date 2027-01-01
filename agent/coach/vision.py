"""Read only visible pixels. Normalized RGB sample features match MuMu-Coach 2.2."""
from functools import lru_cache
import re
import cv2
import numpy as np
from .store import ROOT, SAMPLE, read, CARDS

BOXES=dict(me=(1134,836,54,46),them=(1103,70,55,45),grave=(248,938,41,37),
    theirGrave=(1826,53,42,34),deckLeft=(176,1007,49,35),theirDeck=(1732,52,47,36),
    theirHand=(1641,52,34,37),handSize=(89,1007,34,37),cap=(1824,637,38,34))
SPLIT=dict(theirGrave=(1801,111,42,34),theirHand=(1734,52,34,37),theirDeck=(1821,52,47,36))

@lru_cache(1)
def ocr():
    import onnxruntime as ort
    folder=ROOT/'assets/resource/model/ocr'
    opt=ort.SessionOptions()
    opt.intra_op_num_threads=2
    return (ort.InferenceSession(str(folder/'rec.onnx'),opt,providers=['CPUExecutionProvider']),
            ['']+(folder/'keys.txt').read_text('utf8').splitlines()+[' '])

def recognize(images):
    if not images:
        return []
    session,keys=ocr()
    widths=[max(16,round(48*a.shape[1]/a.shape[0])) for a in images]
    batch=np.zeros((len(images),3,48,max(96,max(widths))),np.float32)
    for i,(a,w) in enumerate(zip(images,widths)):
        batch[i,:,:,:w]=cv2.resize(a,(w,48)).transpose(2,0,1)/127.5-1
    rows=session.run(None,{session.get_inputs()[0].name:batch})[0]
    result=[]
    for row in rows:
        ids=row.argmax(1)
        keep=(ids!=0)&(ids!=np.r_[-1,ids[:-1]])
        result.append((''.join(keys[j] for j in ids[keep]),
            round(float(row.max(1)[keep].mean()),3) if keep.any() else 0))
    return result

def normalize(frame):
    bright=frame.max(2)>16
    y=np.flatnonzero(bright.mean(1)>.07)
    x=np.flatnonzero(bright.mean(0)>.07)
    if not x.size or not y.size:
        return None
    a=frame[y[0]:y[-1]+1,x[0]:x[-1]+1,:3]
    h=round(1920*a.shape[0]/a.shape[1])
    if not 1020<=h<=1260:
        return None
    return cv2.resize(a,(1920,h),interpolation=cv2.INTER_AREA)

def crop(a,rect):
    x,y,w,h=rect
    if y>=600:
        y+=a.shape[0]-1080
    return a[y:y+h,x:x+w]

def feature(a,rect,n=8,m=10):
    patch=crop(a,rect)
    h,w=patch.shape[:2]
    if min(h,w)<min(n,m):
        return np.full(n*m*3,-255.)
    integral=cv2.integral(patch[:,:,::-1],sdepth=cv2.CV_64F)
    y=np.arange(m+1)*h//m
    x=np.arange(n+1)*w//n
    sums=integral[y[:,None],x]
    return np.rint(np.diff(np.diff(sums,axis=0),axis=1)/
        (np.diff(y)[:,None]*np.diff(x))[...,None]).ravel()

def delta(v,t):
    return float(np.abs(v-t).mean())

def positions(a,fan):
    # MuMu compact and expanded cost gems. Reject low colour coverage.
    b,g,r=cv2.split(a.astype(np.int16))
    green=(g>80)&(g-b>37)&(g-r>9)
    d=a.shape[0]-1080
    if not fan:
        y=946+d
        xs=np.arange(1100,1730)
        q=sum(green[y+j,xs+i].astype(int) for j in range(-12,13,3)
              for i in range(-12,13,3) if i*i+j*j<=160)
        opts=[(int(q[i]),int(xs[i]),946) for i in np.flatnonzero(q>=23)]
    else:
        rim=(r>175)&(g>155)&(b>95)
        ys,xs=np.mgrid[784+d:920+d:2,76:1844:2]
        score=np.zeros_like(xs)
        for angle in np.arange(32)*np.pi/16:
            def ray(mat,rad):
                return mat[ys+round(rad*np.sin(angle)),xs+round(rad*np.cos(angle))]
            for radius in (10,19,23):
                score+=ray(green,radius)
            score+=2*(ray(rim,28)|ray(rim,29)|ray(rim,30))
            score-=ray(green,34)
        opts=[(int(score[i,j]),int(xs[i,j]),int(ys[i,j]-d)) for i,j in zip(*np.where(score>=114))]
    pts=[]
    for q,x,y in sorted(opts,reverse=True):
        if all(abs(x-t[0])>(74 if fan else 48) for t in pts):
            pts.append((x,y))
    return sorted(pts) if len(pts)<=9 else []

def identify(title):
    title=re.sub(r'[\W_]','',title)
    for length in range(len(title),3,-1):
        matches={i for i,c in CARDS.items() if i[0]=='1' and
                 re.sub(r'[\W_]','',c['name'] or '').startswith(title[:length])}
        if len(matches)==1:
            return matches.pop()
    return None

def scan(frame,phase=None):
    import unicodedata
    a=normalize(frame)
    if a is None:
        return {}
    if phase is None:
        tabs=recognize([a[-83:-26,x-81:x+81] for x in (772,960,1148)])
        if sum(k==text and score>.85 for (text,score),k in zip(tabs,['竞技场','主界面','卡牌']))>=2:
            return dict(phase='home')
    data=read(SAMPLE,{})
    ref=data.get('ref',{})
    fan=data.get('fanDB',{})
    opening=phase=='mulligan' or (phase is None and 'm' in ref and
        delta(feature(a,(763,74,199,47)),ref['m'])<21)
    pts=[] if opening else positions(a,True)
    layout='换牌' if opening else ('展开' if pts else '收起')
    if opening:
        pts=[(x,646) for x in [300,608,915,1222]]
    elif not pts:
        pts=positions(a,False)
    boxes=dict(BOXES)
    boxes.pop('cap')
    if layout=='展开':
        boxes['me']=(1142,773,55,46)
    if 'split' in fan and delta(feature(a,(1616,109,104,41)),fan['split'])<22:
        boxes.update(SPLIT)
    stats={}
    quality={}
    samples=data.get('hudRef',{}).get('samples',[])+fan.get('samples',[])
    for k,rect in boxes.items():
        v=feature(a,rect,14,13)
        scores=sorted((delta(v,vals),num) for key,num,vals in samples if key==k)
        if scores and scores[0][0]<9 and all(s-scores[0][0]>1.5 or num==scores[0][1] for s,num in scores[1:]):
            stats[k]=scores[0][1]
            quality[k]=round(1-scores[0][0]/90,3)
    center=a.shape[0]//2
    crops={k:crop(a,v) for k,v in boxes.items()}
    crops.update(pp=a[center+82:center+132,1752:1862],theirPP=a[center-253:center-205,1752:1862],
                 phase=a[center-135:center-41,1615:1842])
    result=dict(zip(crops,recognize(list(crops.values()))))
    for k,(text,score) in result.items():
        if k=='phase':
            if not phase and '对手' in text and score>.8:
                phase='opponent'
            elif not phase and ('结束' in text or '結束' in text) and score>.85:
                phase='playing'
            continue
        if k in ('pp','theirPP'):
            match=re.fullmatch(r'(\d{1,2})\s*/\s*(\d{1,2})',text)
            if match and score>.82:
                now,cap=map(int,match.groups())
                if 0<=now<=cap<=10:
                    stats[k]=now
                    stats['cap' if k=='pp' else 'theirCap']=cap
                    quality[k]=score
        elif score>=.88 and re.fullmatch(r'\d{1,2}',text):
            value=int(text)
            if k in stats and value!=stats[k]:
                stats.pop(k)
                quality.pop(k)
            elif value<=(9 if k in ('theirHand','handSize') else 99):
                stats[k]=value
                quality[k]=score
    if layout=='收起' and 'pp' not in stats and 'b' in ref and delta(feature(a,(52,922,178,62)),ref['b'])<27:
        lamps=[]
        for i in range(10):
            x=round(1624+i*25.95)
            b,g,r=a[center+147:center+157,x:x+10].mean((0,1))
            lamps.append(g>128 and g>b+25 and g>r+14)
        if lamps[0] and lamps==sorted(lamps,reverse=True):
            stats['pp']=sum(lamps)
            quality['pp']=.7
    if not opening and not any(k in stats for k in ['me','them','deckLeft','handSize']):
        return {}
    small=layout=='收起'
    titles=recognize([crop(a,(x+22,y-6,95,21) if small else (x+32,y-14,155,29)) for x,y in pts])
    costs=recognize([crop(a,(x-16,y-16,32,32) if small else (x-28,y-28,56,56)) for x,y in pts])
    hand=[]
    for (x,y),(title,score),(cost,cs) in zip(pts,titles,costs):
        cid=identify(title) if score>.8 else None
        pool=fan.get('cards',[]) if layout=='展开' else [c for c in ref.get('cards',[]) if c['start']==opening]
        rect=(x+11,969,49,106) if small else ((x+14,681,78,171) if opening else (x+16,y+51,78,118))
        scores={}
        for shift in (0,-3,3):
            v=feature(a,(rect[0]+shift,*rect[1:]))
            for t in pool:
                key=data['ids'][t['id']]
                scores[key]=min(scores.get(key,999),delta(v,t['v']))
        ranks=sorted((v,k) for k,v in scores.items())
        if ranks and ranks[0][0]<21 and (len(ranks)==1 or ranks[1][0]-ranks[0][0]>2):
            err,art=ranks[0]
            if cid and cid!=art:
                cid=None
            elif not cid:
                cid,score=art,1-err/60
        cost=unicodedata.normalize('NFKC',cost)
        price=int(cost) if re.fullmatch('[0-9]|1[0-9]',cost) and cs>=.8 else None
        hand.append(dict(id=cid,cost=price,name=CARDS[cid]['name'] if cid else None,
                         score=round(score,3) if cid else 0))
    return dict(layout=layout,phase=phase,stats=stats,quality=quality,hand=hand)
