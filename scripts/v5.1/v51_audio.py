import subprocess as sp,json,hashlib
from pathlib import Path
def prepare(root,w):
    album=json.loads((root/'music/album.json').read_text('utf-8-sig'));tracks=sorted(album['tracks'],key=lambda q:q['no']);size=0;manifest=[];meta=[';FFMETADATA1','title=愿终聚向远方 · 月相手记','artist=Panta.Q 郭曲'];pcm=w/'album.pcm';audio=w/'album.m4a'
    with pcm.open('xb') as f:
        for tr in tracks:
            st=size;source=root/'music'/(tr['stem']+'.mp3');sp.run(['ffmpeg','-v','error','-nostdin','-i',str(source),'-map','0:a:0','-vn','-ar','48000','-ac','2','-c:a','pcm_s24le','-f','s24le','pipe:1'],stdout=f,check=True);size=pcm.stat().st_size;assert size%6==0 and st<size;lo=st//6;hi=size//6;assert abs((hi-lo)/48-tr['durationMs'])<300, (tr,hi,lo);manifest.append(dict(no=tr['no'],name=tr['name'],sample_start=lo,sample_end=hi,frame_start=round(lo/800),frame_end=round(hi/800)));meta.extend(['[CHAPTER]','TIMEBASE=1/48000','START='+str(lo),'END='+str(hi),f'title={tr["no"]:02} · {tr["name"]}'])
    (w/'timeline.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),'utf8');(w/'chapters.ffmeta').write_text('\n'.join(meta)+'\n','utf8');sp.run(['ffmpeg','-v','error','-nostdin','-n','-f','s24le','-ar','48000','-ac','2','-i',str(pcm),'-c:a','aac','-b:a','320k','-movie_timescale','48000','-movflags','+faststart',str(audio)],check=True);print('Source samples:',size//6,'duration:',size/(6*48000),flush=True)
if __name__=='__main__':
    import sys;prepare(Path(sys.argv[1]),Path(sys.argv[2]))
