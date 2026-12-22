import json,sys
src,dst=sys.argv[1],sys.argv[2]
lines=[json.loads(l) for l in open(src) if l.strip()]
out=['# OpenScience 会话记录（事件流转录）','']
sid=None; t0=None; t1=None
for e in lines:
    sid=sid or e.get('sessionID')
    t=e.get('timestamp'); t0=t0 or t; t1=t or t1
    ty=e.get('type'); p=e.get('part',{})
    if ty=='user':
        txt=''.join(x.get('text','') for x in e.get('parts',[]) if x.get('type')=='text')
        out.append('## 用户提示词\n\n```text\n'+txt+'\n```\n')
    elif ty=='tool_use':
        tool=p.get('tool'); st=p.get('state',{}); inp=st.get('input',{})
        out.append(f'### 工具调用 `{tool}`（{st.get("status")}）')
        if tool=='skill':
            out.append(f'- 加载技能：`{inp.get("name")}`')
            o=st.get('output','')
            out.append('- 工具返回前 300 字：\n```text\n'+o[:300].replace('\n',' ')+'\n```')
        elif tool=='bash':
            out.append('命令：\n```bash\n'+str(inp.get('command',''))+'\n```')
            o=st.get('output','')
            out.append('输出（截取前 1500 字）：\n```text\n'+o[:1500]+'\n```')
        else:
            out.append('- 输入：`'+json.dumps(inp,ensure_ascii=False)[:300]+'`')
        out.append('')
    elif ty=='text':
        out.append('### 助手回复\n\n'+p.get('text','')+'\n')
    elif ty=='done':
        out.append(f'### 会话结束\n\n状态：`{e.get("status")}`；exitCode：`{e.get("exitCode")}`\n')
out.insert(2,f'- 会话 ID：`{sid}`\n- 模型：`moark/Atria-Dawn-Free`（推理强度 high）\n- 起止时间（毫秒时间戳）：`{t0}` → `{t1}`\n')
open(dst,'w').write('\n'.join(out))
print(dst, len(lines))
