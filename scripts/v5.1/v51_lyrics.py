import re,math,statistics
from bisect import bisect_right
from PIL import Image,ImageDraw
import numpy as np
from v51_pages import wrap,compact
LWIDTH,LHEIGHT=916,263
CRED=re.compile(r'^(?:作词|作曲|编曲|制作人?|混音|母带|录音|钢琴|吉他|圆号|长号|制作统筹|贝斯|鼓|和声|弦乐|小提琴|人声编辑)\s*[:：]')
def read_rows(file):
    if not file.exists():return []
    cues=[]
    for line in file.read_text('utf-8-sig').splitlines():
        h=re.match(r'^\[(\d+),(\d+)\]',line)
        if not h:continue
        tokens=re.findall(r'\((\d+),(\d+),\d+\)([^()]*)',line);text=''.join(q[-1] for q in tokens).strip();
        if not text or CRED.match(text):continue
        chars=[]
        for start,dur,words in tokens:
            for j,c in enumerate(words):
                if not c.isspace():chars.append((c,(int(start)+int(dur)*j/len(words))/1000,(int(start)+int(dur)*(j+1)/len(words))/1000))
        if not chars:continue
        # Some supplied YRC rows evenly apportion an entire instrumental break to a handful of characters. Display the line without manufacturing a moving sung highlight.
        dts=[e-s for _,s,e in chars];flat=(int(h[2])>=19000 and max(dts)>2.1 and max(dts)-min(dts)<.05)
        cues.append(dict(text=text,chars=chars,start=chars[0][1],end=chars[-1][2],flat=flat,onsets=[q[1] for q in chars]))
    cues.sort(key=lambda q:q['start']);return cues

def texture(ctx,cue,faces):
    s=cue['text']; F=faces.get
    for size in (80,76,72,68,64,60,56,52):
        font=F('song',size,590);lines=wrap(s,font,843)
        if len(lines)<=2 and all(font.getlength(l)+len(l)*1.3<910 for l in lines):break
    assert len(lines)<=2 and compact(''.join(lines))==compact(s);n=len(cue['chars']);g=np.zeros((LHEIGHT,LWIDTH),dtype='u1');mask=Image.new('L',(LWIDTH,LHEIGHT));d=ImageDraw.Draw(mask);idx=0
    for row,l in enumerate(lines):
        x=2;baseline=(110 if len(lines)==1 else 94+118*row)
        for c in l:
            step=font.getlength(c)+1.2
            if not c.isspace():
                d.text((round(x),baseline),c,font=font,fill=255,anchor='ls');lo=max(0,int(x)-2);hi=min(LWIDTH,math.ceil(x+step)+2);g[row*122:(row+1)*122+1,lo:hi]=np.rint((idx+np.clip((np.arange(lo,hi)-x)/max(step,1),0,1))*255/n).astype('u1');idx+=1
            x+=step
        assert x<=916,(s,x)
    assert idx==n;samp=np.dstack((np.asarray(mask),g));return ctx.texture((LWIDTH,LHEIGHT),2,samp.tobytes(),alignment=1)
