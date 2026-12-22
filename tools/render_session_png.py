import json, sys, html
from pathlib import Path
src, out_png, title = sys.argv[1], sys.argv[2], sys.argv[3]
evs=[json.loads(l) for l in open(src) if l.strip()]
rows=[]
sid=None
for e in evs:
    sid=sid or e.get('sessionID')
    t=e.get('type')
    if t=='tool_use':
        p=e['part']; tool=p.get('tool'); st=p.get('state',{}); inp=st.get('input',{})
        if tool=='skill':
            rows.append(f'<div class="ev skill"><span class="tag">SKILL LOAD</span> <b>skill</b> → <code>{html.escape(str(inp.get("name")))}</code> <span class="ok">status={st.get("status")}</span></div>')
        elif tool=='bash':
            cmd=inp.get('command','')
            o=st.get('output','')[:260]
            rows.append(f'<div class="ev"><span class="tag">BASH</span> <code class="cmd">{html.escape(cmd)}</code><pre>{html.escape(o)}</pre></div>')
    elif t=='text' and e.get('part',{}).get('text'):
        txt=e['part']['text']
        if len(txt)>120:
            rows.append(f'<div class="ev reply"><span class="tag">ASSISTANT</span><div>{html.escape(txt[:700])}</div></div>')
page=f'''<!doctype html><meta charset="utf-8"><style>
body{{font-family:ui-monospace,Menlo,Consolas,monospace;background:#f8fafc;color:#0f172a;padding:22px;width:1400px}}
h1{{font:600 18px system-ui;margin:0 0 4px}} .meta{{color:#475569;font:12px system-ui;margin-bottom:12px}}
.ev{{background:#fff;border:1px solid #e2e8f0;border-radius:8px;padding:9px 12px;margin:7px 0;font-size:12.5px;line-height:1.45}}
.skill{{border-left:5px solid #16a34a;background:#f0fdf4}} .tag{{display:inline-block;background:#e2e8f0;border-radius:4px;padding:1px 6px;font:600 10px system-ui;margin-right:6px;color:#334155}}
.skill .tag{{background:#bbf7d0;color:#166534}} .ok{{color:#166534;font-weight:600}} code.cmd{{background:#eef2ff;padding:2px 5px;border-radius:4px;word-break:break-all}} pre{{margin:6px 0 0;background:#f1f5f9;padding:6px 8px;border-radius:5px;white-space:pre-wrap;font-size:11.5px;max-height:110px;overflow:hidden}}
.reply{{border-left:5px solid #2563eb;background:#eff6ff}}
</style><h1>{html.escape(title)}</h1><div class="meta">OpenScience 2.0.153 · model: moark/Atria-Dawn-Free · session: {sid} · source: {Path(src).name}（由真实事件流转录渲染）</div>{''.join(rows)}'''
tmp=Path(out_png).with_suffix('.html'); tmp.write_text(page)
