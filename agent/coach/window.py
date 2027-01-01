"""Desktop-only read-only source for non-16:9 clients. No task or input dispatch."""
import time
from .store import HOME, ROOT, save
from .service import Live
from .vision import scan

def run(token,limit=0):
    from routine import Platform
    from runtime.session import prepare_platform
    from runtime.windows_hd import game_windows,check_window,connect_windows,valid_frame
    if not token.isalnum():
        raise ValueError('无效的监听标识')
    prepare_platform(ROOT,Platform.WINDOWS,for_input=False)
    marker=HOME/'window.listen'
    dest=HOME/'window.json'
    def active():
        try:
            return limit>0 or (time.time()-marker.stat().st_mtime<8 and marker.read_text('utf-8-sig')==token)
        except OSError:
            return False
    def report(msg):
        save(dest,dict(summary=msg,advice='等待对局画面，不执行游戏操作。'))
    count=0
    live=Live(dest)
    win=ctrl=None
    while active():
        started=time.monotonic()
        try:
            if ctrl is None:
                candidates=[w for p in (Platform.WINDOWS,Platform.STEAM,Platform.EPIC)
                            for w in game_windows(platform=p)]
                if len(candidates)!=1:
                    raise RuntimeError('等待一个可识别的高清版、Steam 或 Epic 游戏窗口。')
                win=candidates[0]
                ctrl=connect_windows(win)
                ctrl.set_screenshot_target_short_side(1200)
            check_window(win)
            job=ctrl.post_screencap().wait()
            img=job.get() if job.succeeded else None
            if not valid_frame(img):
                raise RuntimeError('暂时无法取得画面')
            label=f'{win.platform.label}    {img.shape[1]} × {img.shape[0]}'
            data=scan(img)
            if not active():
                break
            if not data or data.get('phase')=='home':
                live=Live(dest)
                report(label+('    已识别主界面' if data else '    暂未确认战场'))
            else:
                live.publish(data)
            count+=1
            if limit:
                print('Frame',count,label,data.get('phase'),round(time.monotonic()-started,3),flush=True)
                if count>=limit:
                    break
        except RuntimeError as error:
            if limit:
                raise
            ctrl=win=None
            live=Live(dest)
            report(str(error))
            time.sleep(1)
        time.sleep(max(.03,.65-(time.monotonic()-started)))
