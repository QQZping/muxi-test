import json, urllib.request
BASE="https://open-ecosystem-gpu.metax-tech.com/ai4s/v1"
out={}
for name,path in [("RFDiffusion3","/biology/ipd/rfdiffusion/health/ready"),("ProteinMPNN","/biology/ipd/proteinmpnn/health/ready"),("Boltz-2","/biology/mit/boltz2/health/ready")]:
    with urllib.request.urlopen(BASE+path, timeout=20) as r:
        body=r.read().decode().strip(); out[name]={"http":r.status,"body":body,"ok":body.lower()=="true"}
print(json.dumps(out, ensure_ascii=False, indent=2))
