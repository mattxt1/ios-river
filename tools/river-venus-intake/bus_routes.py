#!/usr/bin/env python3
"""Source-only exact board graph resolver. Never emits RPM commands."""
from pathlib import Path
import argparse,hashlib,json,re

def clean(s):return re.sub(r'/\*.*?\*/|//[^\n]*','',s,flags=re.S)
def macros(s):return dict(re.findall(r'^#define\s+(\w+)\s+(\w+)\s*$',clean(s),re.M))
def number(s,defs):
 seen=set()
 while not re.fullmatch(r'0[xX][0-9a-fA-F]+|[0-9]+',s):
  if s in seen or s not in defs:raise ValueError('unresolved/cyclic macro '+s)
  seen.add(s);s=defs[s]
 return int(s,0)
def prop(body,name):
 m=re.search(r'(?<![\w,-])'+re.escape(name)+r'\s*=\s*([^;]+);',body)
 return m[1].strip() if m else None
def refs(v):return re.findall(r'&([\w]+)',v or '')
def nodes(s,defs):
 s=clean(s);out={}
 for m in re.finditer(r'\b(\w+)\s*:\s*[\w,@-]+\s*\{',s):
  depth=1;i=m.end();start=i
  while i<len(s) and depth:
   if s[i]=='{':depth+=1
   if s[i]=='}':depth-=1
   i+=1
  if depth:raise ValueError('unterminated node')
  body=s[start:i-1];cid=prop(body,'cell-id')
  if not cid:continue
  label=m[1]
  if label in out:raise ValueError('duplicate label')
  val=cid.strip('<> \t\n');fabric=refs(prop(body,'qcom,bus-dev'))
  getnum=lambda k: number(prop(body,k).strip('<> \t\n'),defs) if prop(body,k) else None
  out[label]={'id':number(val,defs),'connections':refs(prop(body,'qcom,connections')),'blacklist':refs(prop(body,'qcom,blacklist')),'fabric':fabric[0] if fabric else None,'ap_owned':bool(re.search(r'qcom,ap-owned\s*;',body)),'mas_rpm_id':getnum('qcom,mas-rpm-id'),'slv_rpm_id':getnum('qcom,slv-rpm-id'),'width':getnum('qcom,buswidth'),'ports':getnum('qcom,agg-ports'),'util':getnum('qcom,util-fact'),'qos':prop(body,'qcom,qos-mode'),'clocks':prop(body,'clocks')}
 return out
def route(g,src,dst):
 if src not in g or dst not in g:raise ValueError('missing endpoint')
 frontier=[[src]];black=set();seen={src}
 for _ in range(len(g)):
  done=[p for p in frontier if p[-1]==dst]
  if done:
   if len(done)!=1:raise ValueError('ambiguous shortest route')
   return done[0]
  black.update(x for p in frontier for x in g[p[-1]]['blacklist'])
  nxt=[]
  for path in frontier:
   for edge in g[path[-1]]['connections']:
    if edge not in g:raise ValueError('missing graph edge '+edge)
    if edge in black:continue
    if edge in path:raise ValueError('cyclic graph route')
    if edge not in seen:nxt.append(path+[edge])
  if not nxt:break
  seen.update(p[-1] for p in nxt);frontier=nxt
 raise ValueError('no qualified route')
def resolve(source):
 d=source/'msm-bus';defs=macros((d/'msm-bus-ids.h').read_text());g=nodes((d/'msm8953-bus.dtsi').read_text(),defs)
 result={}
 for src in ['mas_venus','mas_crypto']:
  path=route(g,src,'slv_ebi');result[src]=[{'label':x,**g[x],'fabric_metadata':g.get(g[x]['fabric'])} for x in path]
 return result
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 r=resolve(a.source);files=sorted((a.source/'msm-bus').glob('*'));a.output.write_text(json.dumps({'vendor_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','source_only':True,'native_provider_ready':False,'routes':r,'source_sha256':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in files if f.is_file()}},indent=2)+'\n')
 for k,v in r.items():print(k+': '+' -> '.join(x['label'] for x in v))
