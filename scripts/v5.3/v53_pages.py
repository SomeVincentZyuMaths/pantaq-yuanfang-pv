"""Locked semantic plates for V5.3. All references below are one-based lines of the supplied notes."""
from pathlib import Path
import re,subprocess as sp,hashlib,math
from bisect import bisect_right
import numpy as np
from PIL import Image,ImageDraw
from v51_pages import compact,wrap
from v51_lyrics import read_rows
# Each entry is a complete scene or thought. Do not cut quoted dialogue across pages.
SPEC={1:[('序',1,3),('序',5,5),('序',7,7),('序',9,13),('序',15,19),(1,43,45)],2:[(2,49,55)],3:[(3,59,70),(3,71,80)],4:[(4,84,90)],5:[(5,94,98)],6:[(6,102,106),(6,108,114)],7:[(7,118,121)],8:[(8,125,125),(8,127,129)],9:[(9,133,137),(9,139,139),(9,141,141),(9,143,146),(9,148,154),(9,156,163)],10:[(10,167,175)],11:[(11,179,183)],12:[(12,187,191),('信',21,29),('信',31,37)]}

def anchors(file):
    # Onset strength from the actual decoded recording, for snapping candidates *inside* lyric-safe windows.
    raw=sp.check_output(['ffmpeg','-v','error','-nostdin','-i',str(file),'-vn','-ac','1','-ar','8000','-f','f32le','-']);x=np.frombuffer(raw,'<f4');s=np.lib.stride_tricks.sliding_window_view(x,1024)[::400];m=np.log1p(8*abs(np.fft.rfft(s*np.hanning(1024),axis=1)));f=np.r_[0,np.maximum(m[1:]-m[:-1],0).mean(axis=1)];return (np.arange(len(f))*.05+.064,f)
def pickbeat(beats,a,b,aim):
    tm,val=beats;ids=np.where((tm>=a)&(tm<=b))[0]
    if not len(ids):return aim
    q=val[ids];return float(tm[ids[np.argmax(q/(q.max()+1e-7)-.42*np.abs(tm[ids]-aim)/max(.1,b-a))]])
def gaps(cues,dur):
    a=0.;out=[]
    for q in cues:
        b=q['start'];e=q['end'];
        if b>a:out.append((a,b))
        a=max(a,e)
    if a<dur:out.append((a,dur))
    return out

def bounds(par):
    # Reveal one sentence/meaningful clause at a time, not fragments produced by line wrapping.
    fr=re.findall(r'[^。！？；：，、…]+[。！？；：，、…]*[”’」》）]*|.+$',par);acc='';out=[]
    for s in fr:
        if acc and len(acc)+len(s)>60 and len(acc)>=16:out.append(acc);acc=''
        acc+=s
        if len(acc)>=25 and re.search(r'[。！？；…][”’」）》]*$',acc):out.append(acc);acc=''
    if acc:
        if out and len(acc)<10:out[-1]+=acc
        else:out.append(acc)
    assert ''.join(out)==par;return out

def setlines(text,font):
    out=wrap(text,font,843)
    for i in range(len(out)):
        if font.getlength(out[i])>878:
            mo=re.search(r'[^，。！？、：；“”「」《》（）][，。！？、：；”」》）]*$',out[i]);assert mo
            tail=mo.group();out[i]=out[i][:-len(tail)];
            if i+1==len(out):out.append(tail)
            else:out[i+1]=tail+out[i+1]
    if len(out)>1 and 0<len(out[-1])<=3 and len(out[-2])>=8:
        # Leave an actual phrase on the continuation line rather than a lone glyph.
        a=out[-2];m=list(re.finditer('[，。：；！？]',a[:-2]));at=m[-1].end() if m and m[-1].end()>len(a)//2 else len(a)-3
        if all(ord(c)>127 for c in a[at:]):out[-2:]=[a[:at],a[at:]+out[-1]]
    assert compact(''.join(out))==compact(text);return out
def notes(root,faces):
    lines=(root/'music/专辑简介.txt').read_text('utf-8-sig').splitlines();out={};visited=[];F=faces.get
    for n,defs in SPEC.items():
        pages=[]
        for key,a,b in defs:
            records=[(i,lines[i-1].strip()) for i in range(a,b+1) if lines[i-1].strip()];visited.extend(i for i,_ in records);paras=[s for _,s in records];rows=[];units=[];k=0
            for s in paras:
                rows+=setlines(s,F('kai',44))
                for g in bounds(s):k+=len(compact(g));units.append([k,g])
            assert max(F('kai',44).getlength(s) for s in rows)<=881,(n,rows);assert len(rows)<=14,(n,a,b,len(rows));assert compact(''.join(paras))==compact(''.join(rows));pages.append(dict(key=key,source_lines=[a,b],rows=rows,units=units))
        out[n]=pages
    expected=[i for i,l in enumerate(lines,1) if l.strip() and i<193 and i!=39 and not re.match(r'^\d+\.?\s*《',l)];assert sorted(visited)==expected and len(set(visited))==len(visited);return out

def schedule(n,dur,pages,root,tr):
    cues=read_rows(root/'lyric'/(tr['stem']+'.yrc'));gs=gaps(cues,dur);beats=anchors(root/'music'/(tr['stem']+'.mp3'))
    if not cues:begin=pickbeat(beats,7.,9.,8.);window=(0,dur)
    else:
        # Long lead-in counts, a fraction-of-a-second pickup does not. No overlapping lyrics/credits counted as vocals.
        window=next((a,b) for a,b in gs if b-max(a,4.)>=1.48);a,b=window;lo=max(4.5 if a==0 else a+.22,a+.20);hi=min(b-.76,lo+(3 if a==0 else .55));begin=pickbeat(beats,lo,hi,(lo+hi)/2);assert a<=begin<=b-.6,(n,window,begin)
    defs=[]
    for i,p in enumerate(pages):
        units=p['units'];collected=[];end=0;group=''
        for stop,text in units:
            if group and (len(group)+len(text)>50 or (len(group)>=17 and len(text)>=12)):
                collected.append((end,group));group=''
            group+=text;end=stop
        if group:collected.append((end,group))
        if n in (7,12) and len(collected)==1 and len(units)>1:collected=[(x,t) for x,t in units]
        for j,(stop,g) in enumerate(collected):defs.append(dict(key=p['key'],page=i+1,total=len(pages),rows=p['rows'],shown=stop,added=g,source_lines=p['source_lines'],complete=j==len(collected)-1))
    total=sum(len(compact(x['added'])) for x in defs);weights=[max(14,len(compact(x['added'])))+(12 if x['complete'] else 0) for x in defs];span=max(24,sum(weights)*.48);span=min(dur-begin-13.8,span) if n not in (1,9,12) else dur-begin-14.5
    weightsum=sum(weights[:-1]) or 1;cum=0;prev=begin-5
    for i,e in enumerate(defs):
        aim=begin+span*cum/weightsum if len(defs)>1 else begin;cum+=weights[i];t=aim
        if 0<i<len(defs)-1:
            radius=min(4.2,span/weightsum*min(weights[i-1],weights[i])*.27);opts=[]
            for a,b in gs:
                lo=max(aim-radius,a+.14,prev+1.6);hi=min(aim+radius,b-.32)
                if hi>=lo:opts.append(pickbeat(beats,lo,hi,min(hi,max(lo,aim))))
            if opts:t=min(opts,key=lambda z:abs(z-aim))
            else:
                cad=[q['end'] for q in cues if abs(q['end']-aim)<=radius and q['end']>=prev+1.6];t=min(cad,key=lambda z:abs(z-aim)) if cad else pickbeat(beats,aim-.25,aim+.25,aim)
        e['start']=round(t,3);e['first_gap']=[round(x,3) for x in window] if i==0 else None;assert e['start']>prev+1, (n,i,t,prev);prev=t
    for i,e in enumerate(defs):e['end']=defs[i+1]['start'] if i+1<len(defs) else dur
    assert defs[-1]['start']+.55<=dur-12;return defs

def card(e,n,tr,faces,tone):
    a=Image.new('RGB',(916,765),'#27292a');d=ImageDraw.Draw(a);F=faces.get;k=e['key'];title={'序':'开卷 · 专辑与传记','信':'卷末 · 给听友的一封信'}.get(k,'创作手记 · '+tr['name'].replace('🥶',''));t=tuple(round(.55*x+.45*y) for x,y in zip(tone,(39,41,42)));d.rectangle((0,0,5,764),fill=t);d.text((35,60),title,font=F('kai',37),anchor='ls',fill='#dfd8cc');d.text((878,58),f"{e['page']:02} / {e['total']:02}",font=F('mono',24),anchor='rs',fill='#b0ada5');d.line((35,82,878,82),fill='#505252',width=2)
    remain=e['shown'];rows=e['rows'];lead=min(61,math.floor(615/max(1,len(rows)-1)));f=F('kai',44)
    for j,line in enumerate(rows):
        prefix=''
        for c in line:
            if not c.isspace():
                if remain<=0:break
                remain-=1
            prefix+=c
        if prefix:d.text((35,136+j*lead),prefix,font=f,anchor='ls',fill='#d7d2c8')
    assert remain==0;return a
