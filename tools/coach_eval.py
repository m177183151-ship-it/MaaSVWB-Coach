"""Independent held-out paired damage drill evaluation. No production promotion."""
from pathlib import Path
import sys
import json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'agent'))
import numpy as np
from coach.arena import play
from coach.store import HOME,read

def load(n):
    return [np.array(v,dtype='f') for v in read(HOME/f'models/{n}.json')['weights']]

def evaluate(n):
    w=load(n)
    results={}
    for name,other in [('random','random'),('greedy','greedy'),('100000',load(100000))]:
        scores=[]
        for seed in range(801801,801821):
            first=play(512,seed,w,other)
            second=-play(512,seed,other,w)
            scores.append(np.stack([first,second]))
        arr=np.hstack(scores)
        pairs=arr.mean(0)/2+.5
        results[name]=dict(wins=int((arr>0).sum()),losses=int((arr<0).sum()),
                           draws=int((arr==0).sum()),score=float(pairs.mean()),
                           paired_margin95=float(1.96*pairs.std(ddof=1)/np.sqrt(len(pairs))))
    return results

if __name__=='__main__':
    print(json.dumps(evaluate(int(sys.argv[1])),indent=2))
