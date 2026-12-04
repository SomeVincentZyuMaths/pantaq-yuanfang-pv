"""Reading edition: preserve the supplied prose, skip headings/separator/source URL only."""
import re,math,hashlib
from pathlib import Path
from functools import lru_cache
from PIL import Image,ImageDraw
CLOSE='，。；：！？、）》】”’….,;:!?）'; OPEN='（《【“‘';W,H=1080,1920
PAPER='#e8dfcc';INK='#28271f';DARK='#1d1e1e';LIGHT='#f2e8d6';MUT='#beb5a5';LINE='#59574e'
def compact(s):return re.sub(r'\s+','',s)
def wrap(s,font,width):
    tokens=re.findall(r"[A-Za-z0-9]+(?:[-.][A-Za-z0-9]+)*|\s+|.",s);rows=[];row=[];length=0
    @lru_cache(None)
    def adv(t):return font.getlength(t)
    for tok in tokens:
        if row and length+adv(tok)>width and tok not in CLOSE:
            tail=[]
            while len(row)>1 and row[-1] in OPEN:tail.insert(0,row.pop())
            rows.append(''.join(row).strip());row=tail;length=sum(adv(x) for x in row)
        if row or not tok.isspace():row.append(tok);length+=adv(tok)
    if row:rows.append(''.join(row).strip())
    assert compact(''.join(rows))==compact(s);return rows

def notes(root,faces):
    lines=(root/'music/专辑简介.txt').read_text('utf-8-sig').splitlines();heads=[i for i,l in enumerate(lines) if re.match(r'^\d+\.?\s*《',l)];assert len(heads)==12 and heads[0]==40 and lines[20].startswith('另附');last=next(i for i,l in enumerate(lines) if l.startswith('_ 网易云'));breaks=heads+[last];parts={'序':lines[:19],'信':lines[20:37]};parts.update({n+1:lines[off+1:breaks[n+1]] for n,off in enumerate(heads)})
    f=faces.get('kai',44);out={}
    for k,ls in parts.items():
        source=[l.strip() for l in ls if l.strip()];pages=[];rows=[]
        for par in source:
            pp=wrap(par,f,827)
            # At most eight lines per plate; keep small paragraphs together and avoid an orphan line.
            if rows and len(pp)<=4 and len(pp)>8-len(rows):pages.append(rows);rows=[]
            while pp:
                take=min(len(pp),8-len(rows));
                if len(pp)-take==1 and take>=3:take-=1
                rows+=pp[:take];pp=pp[take:]
                if len(rows)==8 or pp:pages.append(rows);rows=[]
        if rows:pages.append(rows)
        assert compact(''.join(source))==compact(''.join(''.join(q) for q in pages));assert all(0<len(q)<=8 for q in pages)
        assert all(f.getlength(l)<=880 for q in pages for l in q);out[k]=pages
    return out

def schedule(n,duration,parts):
    spans=[]
    def section(k,begin,end):
        pp=parts[k];weights=[sum(len(compact(l)) for l in p)+25 for p in pp];cursor=begin
        for j,(rows,weight) in enumerate(zip(pp,weights)):
            nxt=cursor+(end-begin)*weight/sum(weights);spans.append(dict(key=k,page=j+1,total=len(pp),start=cursor,end=nxt,rows=rows));cursor=nxt
    if n==1:section('序',2,120);section(1,120,duration-4)
    elif n==12:section(12,16,68);section('信',duration-103,duration-2)
    else:
        a=16 if n==9 else min(28,max(17,duration*.085));pp=parts[n];d=max(22,sum(sum(map(len,p)) for p in pp)/5.8+5*len(pp));section(n,a,min(duration-14,a+d))
    return spans

def print_title(draw,F,name,pos,maxwidth,size,fill=LIGHT):
    stem=''.join(c for c in name if ord(c)<0x1f000);extra=name[len(stem):];kind='roman' if stem.isascii() else 'song'
    while size>26 and F(kind,size,630).getlength(stem)+(size if extra else 0)>maxwidth:size-=2
    f=F(kind,size,630);draw.text(pos,stem,font=f,fill=fill,anchor='ls');
    if extra:draw.text((pos[0]+round(f.getlength(stem))+5,pos[1]-2),extra,font=F('emoji',round(.8*size)),anchor='ls',fill=fill)

def layouts(bg,n,tr,cut,faces,pic):
    F=faces.get;tone=tuple(round(.68*c+.32*t) for c,t in zip(cut['color'],(241,222,190)));x=82; common=bg.copy();d=ImageDraw.Draw(common)
    def txt(pos,s,k,z,color=LIGHT,anc='ls'):d.text(pos,s,font=F(k,z),fill=color,anchor=anc)
    txt((82,108),'愿终聚向远方','song',41);txt((998,105),'   ×   '.join(tr['artists']),'small',28,MUT,'rs');d.line((82,139,998,139),fill=LINE,width=2)
    for j in range(12):d.line((82+77*j,1721,147+77*j,1721),fill=tone if j==n-1 else LINE,width=5 if j==n-1 else 2)
    txt((82,1788),'月相手记','kai',31,MUT);txt((998,1788),'LINER NOTES    /    '+f'{n:02} OF 12','mono',22,MUT,'rs');d.line((82,1321,149,1321),fill=tone,width=3)
    if n in (1,7,12):
        label,en={1:('序曲','OVERTURE'),7:('间奏','INTERLUDE'),12:('尾声','CODA')}[n];txt((80,1500),label,'kai',77);txt((83,1571),en,'italic',36,tone)
    large=common.copy();d=ImageDraw.Draw(large);txt((82,1156),f'PLATE   {n:02}   /   12','mono',25,tone);print_title(d,F,tr['name'],(80,1268),915,78);d=ImageDraw.Draw(common)
    txt((454,292),f'PLATE    {n:02}  /  12','mono',26,tone);print_title(d,F,tr['name'],(450,378),540,62);txt((454,456),'曲中手记   /   LINER NOTES','small',26,MUT)
    still=large.copy();still.paste(pic.resize((916,916),Image.Resampling.LANCZOS),(82,166));return large,common,still,tone

def card(span,n,tr,faces,tone):
    # RGB paper panel fits between the docked cover and the lyric safe area.
    a=Image.new('RGB',(916,679),PAPER);d=ImageDraw.Draw(a);F=faces.get;k=span['key'];j=span['page'];total=span['total'];title={'序':'开卷 · 专辑与传记','信':'卷末 · 给听友的一封信'}.get(k,'创作手记 · '+tr['name'].replace('🥶',''))
    d.rectangle((0,0,9,678),fill=tone);d.text((40,73),title,font=F('kai',37),fill=INK,anchor='ls');d.text((875,70),f'{j:02} / {total:02}',font=F('mono',23),fill='#675c4a',anchor='rs');d.line((40,94,875,94),fill='#a79b83',width=2)
    for i,line in enumerate(span['rows']):d.text((39,162+61*i),line,font=F('kai',44),fill=INK,anchor='ls')
    label={'序':'ALBUM PREFACE','信':'LETTER TO THE LISTENER'}.get(k,'TRACK NOTES');d.text((40,642),'郭曲  /  专辑自述',font=F('kai',24),fill='#655948',anchor='ls');d.text((875,641),label,font=F('mono',19),fill='#655948',anchor='rs');return a
