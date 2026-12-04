"""V5.2: same page geometry and typography as V5.1, charcoal reading surface instead of light paper."""
from PIL import Image,ImageDraw
BG='#27292a';FG='#d7d2c8';SECOND='#b0ada5';RULE='#505252'
def card(span,n,tr,faces,tone):
    page=Image.new('RGB',(916,679),BG);d=ImageDraw.Draw(page);F=faces.get;k=span['key'];title={'序':'开卷 · 专辑与传记','信':'卷末 · 给听友的一封信'}.get(k,'创作手记 · '+tr['name'].replace('🥶',''))
    accent=tuple(round(.55*c+.45*b) for c,b in zip(tone,(39,41,42)));d.rectangle((0,0,5,678),fill=accent);d.text((40,73),title,font=F('kai',37),fill='#dfd8cc',anchor='ls');d.text((875,70),f"{span['page']:02} / {span['total']:02}",font=F('mono',23),fill=SECOND,anchor='rs');d.line((40,94,875,94),fill=RULE,width=2)
    for i,line in enumerate(span['rows']):d.text((39,162+61*i),line,font=F('kai',44),fill=FG,anchor='ls')
    label={'序':'ALBUM PREFACE','信':'LETTER TO THE LISTENER'}.get(k,'TRACK NOTES');d.text((40,642),'郭曲  /  专辑自述',font=F('kai',24),fill=SECOND,anchor='ls');d.text((875,641),label,font=F('mono',19),fill=SECOND,anchor='rs');return page
