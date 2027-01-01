from pathlib import Path
import sys
import json

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'agent'))

def main():
    from coach import store
    cmd=sys.argv[1]
    if cmd=='watch':
        from coach.window import run
        return run(sys.argv[2],int(sys.argv[3]) if len(sys.argv)>3 else 0)
    if cmd=='train':
        from coach.train import main as train
        sys.argv.pop(1)
        train()
        return
    if cmd=='sync':
        if len(sys.argv)>2:
            print(store.import_coach(sys.argv[2]))
        return store.sync()
    from coach.service import plan, present, review, card_id
    if cmd=='photo':
        import numpy as np
        import cv2
        from coach.vision import scan
        raw=cv2.imdecode(np.fromfile(sys.argv[2],np.uint8),1)
        if raw is None:
            raise ValueError('图片解码失败')
        print(json.dumps(present(scan(raw),'单张截图'),ensure_ascii=False))
    elif cmd=='plan':
        data=json.loads(sys.argv[2])
        answer=plan(data)
        store.record('手动核对',dict(summary='    '.join(f'{k}={v}' for k,v in data.items()),advice=answer))
        print(answer)
    elif cmd=='review':
        print(review())
    elif cmd=='lookup':
        key=sys.argv[2].strip()
        if not key:
            raise ValueError('请输入卡名或 ID')
        with store.db() as con:
            rows=con.execute('SELECT id,name,cost,kind,support,effects,version FROM cards WHERE instr(name,?) OR id=? ORDER BY version DESC LIMIT 30',(key,key))
            print('\n\n'.join(f'{name}    {cid}    {cost} PP    {kind}    {status}\n{v}  {effect}'
                               for cid,name,cost,kind,status,effect,v in rows) or '没有对应的记录')
    elif cmd=='opponent':
        ids=[card_id(k.strip()) for k in sys.argv[2].replace('，',',').split(',')]
        print('仅按已公开的牌筛选，未读取隐藏信息。牌组库版本',store.LIB['version'])
        print('\n'.join(store.tips(ids)) or '本地牌组库没有匹配项')
    else:
        raise ValueError('未知命令')

if __name__=='__main__':
    main()
