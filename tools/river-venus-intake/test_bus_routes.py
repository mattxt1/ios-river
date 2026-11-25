#!/usr/bin/env python3
from pathlib import Path
import argparse,copy,hashlib,json
from bus_routes import resolve,nodes,route,number,macros
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
r=resolve(a.source);cases=0
expected={'mas_venus':['mas_venus','slv_snoc_bimc_2','mas_snoc_bimc_2','slv_ebi'],'mas_crypto':['mas_crypto','pcnoc_int_1','slv_pcnoc_snoc','mas_pcnoc_snoc','slv_snoc_bimc_1','mas_snoc_bimc_1','slv_ebi']}
for k,path in expected.items():assert [n['label'] for n in r[k]]==path;cases+=1
assert r['mas_venus'][0]['id']==63 and r['mas_crypto'][0]['id']==55;cases+=1
assert r['mas_venus'][0]['mas_rpm_id']==9 and r['mas_crypto'][0]['mas_rpm_id']==23;cases+=1
assert r['mas_venus'][-1]['slv_rpm_id']==0 and not r['mas_venus'][-1]['ap_owned'];cases+=1
assert all(n['ap_owned'] for n in r['mas_venus'][:-1]);cases+=1

def bad(fn):
 global cases
 try:fn()
 except (ValueError,KeyError):cases+=1;return
 raise AssertionError('unexpected qualification')
bad(lambda:number('a',{'a':'b','b':'a'}));bad(lambda:number('missing',{}));bad(lambda:nodes('x: x { cell-id=<1>;',{}))
s='a: a { cell-id=<1>; qcom,connections=<&b>; }; b: b {cell-id=<2>;};'
g=nodes(s,{});assert route(g,'a','b')==['a','b'];cases+=1
bad(lambda:route(g,'b','a'));bad(lambda:route(g,'missing','b'))
h=copy.deepcopy(g);h['a']['connections']=['missing'];bad(lambda:route(h,'a','b'))
h=copy.deepcopy(g);h['a']['blacklist']=['b'];bad(lambda:route(h,'a','b'))
h=nodes('a:a{cell-id=<1>;qcom,connections=<&b &c>;};b:b{cell-id=<2>;qcom,connections=<&d>;};c:c{cell-id=<3>;qcom,connections=<&d>;};d:d{cell-id=<4>;};',{});bad(lambda:route(h,'a','d'))
h=nodes('a:a{cell-id=<1>;qcom,connections=<&a>;};b:b{cell-id=<2>;};',{});bad(lambda:route(h,'a','b'))
assert nodes('/* fake:f{cell-id=<3>;}; */'+s,{})==g;cases+=1
src=a.source/'msm-bus';core=(src/'msm_bus_core.h').read_text();arb=(src/'msm_bus_arb_adhoc.c').read_text();fabric=(src/'msm_bus_fabric_adhoc.c').read_text();of=(src/'msm_bus_of.c').read_text();dtsi=(a.source/'msm8953.dtsi').read_text();pil=(a.source/'subsys-pil-tz.c').read_text()
for token in ['#define KBTOB(a) (a * 1000ULL)']:
 assert token in core;cases+=1
for token in ['sum_ab += bus_dev->lnode_list[i].lnode_ab[ctx]','max_ib = max(max_ib, bus_dev->lnode_list[i].lnode_ib[ctx])','if (pdata->active_only)','slp_clk = req_clk','slp_bw = req_bw']:
 assert token in arb;cases+=1
for token in ['if (node_info->ap_owned)','ret = send_rpm_msg(node_info, ctx)','rpm_kvp.length = sizeof(uint64_t)','rpm_kvp.data = (uint8_t *)&ndev->node_bw[ctx].sum_ab']:
 assert token in fabric;cases+=1
assert '<63 512 0 304000>' in dtsi and 'qcom,mas-crypto = <&mas_crypto>' in dtsi;cases+=1
assert '.ib = 492 * 8 * 1000000UL' in pil and '.ab = 492 * 8 *  100000UL' in pil;cases+=1
(a.output/'report.json').write_text(json.dumps({'passed':True,'cases':cases,'native_backend':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [Path(__file__),Path(__file__).with_name('bus_routes.py')]},'routes':expected},indent=2)+'\n');print(f'{cases} graph/source fixtures PASS')
