"""Four short in-context preflight cuts, rendered with the actual P2 program and its existing AAC source."""
import subprocess as sp

def pick(n,spans,dur):
    return {2:lambda:spans[0]['start']-2,5:lambda:spans[1]['start']-2,9:lambda:next(s['start'] for s in spans if s['page']==2)-2,12:lambda:dur-7}[n]()
def clip(p,root,work,n):
    if n not in (2,5,9,12):return
    start=pick(n,p.spans,p.dur);base=round((start-p.offset)*60);audio=next((root/'output/v5.1').glob('P2*.mp4'));at=(base+p.tl['frame_start'])/60;out=work/f'pilot-{n:02}.mp4';cmd=['ffmpeg','-v','error','-nostdin','-y','-f','rawvideo','-pix_fmt','nv12','-s','1080x1920','-r','60','-i','pipe:0','-ss',str(at),'-t','7','-i',str(audio),'-map','0:v','-map','1:a:0','-map_chapters','-1','-map_metadata','-1','-vf','scale=540:960','-t','7','-c:v','h264_nvenc','-cq','19','-b:v','3M','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:a','aac',str(out)];proc=sp.Popen(cmd,stdin=sp.PIPE);last=None
    try:
        for j in range(420):
            raw=p.draw(base+j,force=j==0);last=raw if raw is not None else last;proc.stdin.write(last)
        proc.stdin.close();assert proc.wait()==0
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
