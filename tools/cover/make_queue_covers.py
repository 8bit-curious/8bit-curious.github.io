"""Make covers/epNNN.jpg for every queued, not-yet-posted reel (run from repo root).
Titles come from the episode scripts in /mnt/project-files/8bit-money/code.
Per-episode tweaks (frame time t, title_mid, shift, zoom, kr, en) go in overrides.json.
python3 tools/cover/make_queue_covers.py [no ...]"""
import json,re,os,glob,sys,subprocess
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); import cover
q=json.load(open('queue.json')); p=json.load(open('posted.json'))
code='/mnt/project-files/8bit-money/code'
over=json.load(open(os.path.join(HERE,'overrides.json'))) if os.path.exists(os.path.join(HERE,'overrides.json')) else {}
only=set(sys.argv[1:])
rows=[]
for it in q:
    no=str(it['no'])
    if no in p: continue
    if only and no not in only: continue
    vb=os.path.basename(it['video_url']); slug=re.sub(r'_v\d+\.mp4$|\.mp4$','',vb)
    t=None
    for c in reversed(sorted(glob.glob(f'{code}/{slug}*.py'))):
        s=open(c).read()
        m=re.search(r'title_kr\s*=\s*"([^"]+)".*?title_en\s*=\s*"([^"]+)"',s,re.S) or re.search(r'["\']title["\']\s*:\s*["\']([^"\']+)["\'].*?["\'](?:en|title_en|sub)["\']\s*:\s*["\']([^"\']+)',s,re.S)
        if m: t=m.groups();break
    o=dict(t=8,text_bottom=600,stage_bottom=1700,zoom=1.0,shift=80,title_mid=760); o.update(over.get(no,{}))
    out=f'covers/ep{int(no):03d}.jpg'
    cover.make('videos/'+vb,o['t'],o.get('kr',t[0]),o.get('en',t[1]),out,0,o['text_bottom'],960,o['stage_bottom'],o['zoom'],o['shift'],o['title_mid'])
    rows.append((no,t[0],t[1]))
for r in rows: print(*r,sep=' | ')
