"""Usage: python v52_prepare.py PROJECT EMPTY_WORK_DIRECTORY"""
from pathlib import Path
import sys,json
r,w=(Path(i).resolve() for i in sys.argv[1:]);w.mkdir(parents=True,exist_ok=True);assert not (w/'timeline.json').exists();t=json.loads((r/'output/v5.1/审片参考/阅读时间表.json').read_text('utf-8-sig'));(w/'timeline.json').write_text(json.dumps([{k:v[k] for k in ('no','sample_start','sample_end','frame_start','frame_end')} for v in t],ensure_ascii=False),'utf8');m=[';FFMETADATA1','title=愿终聚向远方 · 月相手记','artist=Panta.Q 郭曲'];
for q in t:m+=['[CHAPTER]','TIMEBASE=1/48000','START='+str(q['sample_start']),'END='+str(q['sample_end']),f"title={q['no']:02} · {q['title']}"]
(w/'chapters.ffmeta').write_text('\n'.join(m)+'\n','utf8')
