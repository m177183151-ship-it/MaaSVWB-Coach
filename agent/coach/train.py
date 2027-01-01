"""Small actor-critic with terminal rewards, deterministic CPU rollouts and restartable batches."""
from concurrent.futures import ProcessPoolExecutor
import os
import sys
import time
import msvcrt
import psutil
import numpy as np
from .store import HOME, save, read
from .arena import play, benchmark, WIDTH
MODELS=HOME/'models'
MODELS.mkdir(exist_ok=True)
CONTROL=HOME/'control.txt'
STATUS=HOME/'training.json'
CHECK=MODELS/'resume.pt'

def export(net):
    return [p.detach().cpu().numpy().copy() for p in list(net.parameters())[:4]]

def current():
    return read(MODELS/'active.json',{})

def select(name):
    if not name.isdigit():
        raise ValueError('需要训练场次编号')
    model=read(MODELS/(name+'.json'))
    if not model or model['games']!=int(name):
        raise ValueError('没有该模型')
    save(MODELS/'active.json',model)

def run(amount,workers):
    if amount<0 or not 0<=workers<=4:
        raise ValueError('局数或并发数超出范围')
    import torch
    from torch import nn
    torch.set_num_threads(1)
    torch.manual_seed(371)
    device='cuda' if torch.cuda.is_available() else 'cpu'
    net=nn.ModuleList([nn.Sequential(nn.Linear(WIDTH,48),nn.Tanh()),
                       nn.Linear(48,7),nn.Linear(48,1)]).to(device)
    opt=torch.optim.Adam(net.parameters(),lr=.004)
    total=updates=draws=0
    history=[]
    if CHECK.exists():
        ck=torch.load(CHECK,map_location=device,weights_only=True)
        net.load_state_dict(ck['net'])
        opt.load_state_dict(ck['opt'])
        total,updates,draws,history=ck['total'],ck['updates'],ck['draws'],ck['loss']
    start=total
    previous=export(net)
    t=time.monotonic()
    paused=0.
    workers=max(1,min(workers or (os.cpu_count() or 2)//4,4))
    status=dict(device=device,workers=workers,goal=amount,initial=start)
    def report(phase):
        rate=(total-start)/max(.01,time.monotonic()-t-paused)
        status.update(phase=phase,total=total,session=total-start,draws=draws,updates=updates,
            rate=round(rate,2),eta=int(max(0,amount-total+start)/rate) if amount and rate else None,
            cpu=psutil.cpu_percent(),memory=psutil.virtual_memory().percent,
            gpu_mb=round(torch.cuda.memory_allocated()/2**20) if device=='cuda' else None,
            loss=history[-64:])
        save(STATUS,status)
    def checkpoint():
        torch.save(dict(net=net.state_dict(),opt=opt.state_dict(),total=total,updates=updates,
                        draws=draws,loss=history[-64:]),MODELS/'saving.tmp')
        os.replace(MODELS/'saving.tmp',CHECK)
        save(MODELS/f'{total}.json',dict(games=total,weights=[v.tolist() for v in export(net)]))
    report('训练中')
    with ProcessPoolExecutor(max_workers=workers) as pool:
        while not amount or total-start<amount:
            cmd=CONTROL.read_text('utf-8-sig').strip() if CONTROL.exists() else ''
            if cmd=='stop':
                break
            if cmd=='pause':
                checkpoint()
                mark=time.monotonic()
                report('已暂停')
                while CONTROL.read_text('utf-8-sig').strip()=='pause':
                    time.sleep(.25)
                paused+=time.monotonic()-mark
                continue
            if cmd=='save':
                checkpoint()
                CONTROL.write_text('','utf8')
            n=min(1024,amount-total+start) if amount else 1024
            weights=export(net)
            size=min(n,workers)
            jobs=[pool.submit(play,n//size+int(i<n%size),50000+8*updates+i,weights) for i in range(size)]
            batches=[job.result() for job in jobs]
            x,legal,actions,reward=[torch.from_numpy(np.concatenate(v)).to(device)
                                    for v in list(zip(*batches))[:4]]
            h=net[0](x)
            logp=net[1](h).masked_fill(~legal,-1e9).log_softmax(1)
            value=net[2](h).flatten().tanh()
            advantage=reward-value
            policy=-(advantage.detach()*logp.gather(1,actions[:,None]).flatten()).mean()
            loss=policy+.5*advantage.square().mean()+.01*(logp.exp()*logp).sum(1).mean()
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(),1.,error_if_nonfinite=True)
            opt.step()
            history.append(round(loss.item(),6))
            total+=n
            draws+=sum(b[-1] for b in batches)
            updates+=1
            if updates%32==0:
                checkpoint()
            report('训练中')
    if total==start:
        report('未新增场次')
        return
    checkpoint()
    report('评估中')
    w=export(net)
    rivals={'random':'random','greedy':'greedy','previous':previous}
    if current():
        rivals['active']=[np.array(p,dtype='f') for p in current()['weights']]
    status['evaluation']={k:benchmark(w,v) for k,v in rivals.items()}
    save(MODELS/f'{total}.eval.json',status['evaluation'])
    report('已停止' if amount!=total-start else '已完成')
    print(total,status['rate'],status['evaluation'],flush=True)

def main():
    if sys.argv[1]=='select':
        return select(sys.argv[2])
    with (HOME/'train.lock').open('a+b') as guard:
        msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        CONTROL.write_text('','utf8')
        try:
            run(int(sys.argv[1]),int(sys.argv[2]) if len(sys.argv)>2 else 0)
        except Exception as e:
            save(STATUS,dict(phase='训练错误',error=str(e)))
            raise

if __name__=='__main__':
    main()
