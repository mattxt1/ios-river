#!/usr/bin/env python3
"""Opt-in OFFLINE evidence verifier. No device/MMIO/control APIs."""
from pathlib import Path
import argparse,hashlib,json,re

def block(source,marker):
 start=source.index(marker);opening=source.index('{',start);depth=0
 for i in range(opening,len(source)):
  if source[i]=='{':depth+=1
  elif source[i]=='}':
   depth-=1
   if depth==0:return source[start:i+1]
 raise ValueError('Unclosed evidence node')

def resolve(texts):
 stock=texts['stock_soc'];touch=texts['stock_overlay']
 assert re.search(r'interrupt-parent\s*=\s*<&tlmm>\s*;\s*novatek,irq-gpio\s*=\s*<&tlmm\s+65\s+0x2001>',touch)
 gic=block(stock,'intc: interrupt-controller@b000000');assert '"qcom,msm-qgic2"' in gic and '0x0b000000 0x1000' in gic and '0x0b002000 0x1000' in gic
 spmi=block(stock,'spmi_bus: qcom,spmi@200f000');match=re.search(r'interrupts\s*=\s*<GIC_SPI\s+(\d+)\s+IRQ_TYPE_NONE>',spmi);assert match;spi=int(match[1]);assert spi==190
 mpm=block(stock,'wakegic: wake-gic@601d4');assert '<GIC_SPI 171 IRQ_TYPE_EDGE_RISING>' in mpm and 'interrupt-parent = <&intc>' in mpm
 tlmm=block(texts['stock_pinctrl'],'tlmm: pinctrl@1000000')
 assert 'interrupts-extended = <&wakegic GIC_SPI 208 IRQ_TYPE_NONE>' in tlmm and 'interrupt-parent = <&wakegpio>' in tlmm
 assert '<0 208 0>' in tlmm and '0x1000000 0x300000' in tlmm
 def mapping(name):
  body=block(texts['stock_mpm'],name)
  rows=[(int(a),int(b)) for a,b in re.findall(r'\{\s*(\d+)\s*,\s*(\d+)\s*\}',body)]
  assert len(rows)==len(set(a for a,b in rows)), 'Duplicate MPM source'
  return rows
 gpio_map=mapping('mpm_msm8953_gpio_chip_data[]');gic_map=mapping('mpm_msm8953_gic_chip_data[]')
 assert [a for a,b in gpio_map if b==65]==[27] and [a for a,b in gic_map if b==222]==[88]
 pon=block(texts['pmic_reference'],'qcom,power-on@800');assert '<0x0 0x8 0x0 IRQ_TYPE_NONE>' in pon and '"kpdpwr", "resin"' in pon
 fiq=texts['fiq'];dispatch=texts['sleh'];assert '#define RIVER_IRQ_MAX\t288' in fiq and 'river_irq_fn[intid] == NULL' in fiq and 'river_irq_fn[intid](river_irq_arg[intid])' in fiq
 river=dispatch[dispatch.index('#if defined(RIVER)\n\tuint32_t iar'):dispatch.index('#elif defined(SWEET)',dispatch.index('#if defined(RIVER)\n\tuint32_t iar'))]
 assert 'GICC_V2_IAR' in river and 'iar & 0x3ff' in river and 'river_irq_dispatch(intid)' in river and 'river_gic_mask_intid(intid)' in river and 'GICC_V2_EOIR' in river
 # Exact available registration call sites are pinned separately by full source inventory.
 assert '#define GPU_INTID\t\t(32 + 33)' in texts['gpu'] and 'river_irq_register(GPU_INTID, false, rgpu_irq, NULL)' in texts['gpu']
 assert '#define SDHC1_HC_IRQ\t\t(32 + 0x7b)' in texts['emmc'] and 'river_irq_register(SDHC1_HC_IRQ, false, river_emmc_irq, NULL)' in texts['emmc']
 keys=texts['keys'];assert 'ri_pon(&pon)' in keys and 'ri_wait(10)' in keys and 'ri_wr(ri_touch, 0x100c, 0)' in keys
 intid=32+spi
 # GICv2 distributor reads only; never include CPU-interface IAR/EOIR.
 plan={'group':0x80+4*(intid//32),'enable':0x100+4*(intid//32),'pending':0x200+4*(intid//32),'active':0x300+4*(intid//32),'target_word':0x800+(intid//4)*4,'config':0xc00+4*(intid//16)}
 assert all(0<=v<=0xffc and v%4==0 for v in plan.values())
 return {'touch':{'gpio':65,'immediate_parent':'tlmm','parent_gic_intid':240,'stock_parent_spi':208,'mpm_gpio_pin':27,'active_runtime_route_verified':False,'route_enable_observed':0,'observation_source':'coordinator relayed live irq_cfg0xe2','blocker':'Stock TLMM summary INTID240 and MPM27 topology resolved; active enable/MPM config/registered TLMM demultiplexer unproved.'},'pon':{'pmic_tuple_reference':[0,8,0],'pmic_node_reference':'same-release pm8953 power-on@800','mpm_gic_pin':88,'parent':'SPMI arbiter periph_irq through stock wakegic','stock_spi':spi,'stock_parent_gic_intid_candidate':intid,'active_runtime_route_verified':False,'blocker':'Stock MPM88 mapping resolved; PON mask/APID/EE ownership, active MPM configuration, parent enable and registered demultiplexer unproved.'},'gic':{'type':'GICv2','stock_distributor_phys':0x0b000000,'stock_cpu_interface_phys':0x0b002000,'mpm_parent_spi':171,'mpm_parent_intid_candidate':203,'source_registration_calls':[{'intid':65,'owner':'rgpu_irq'},{'intid':155,'owner':'river_emmc_irq'}],'runtime_owners_verified':False,'owner_snapshot_serialized':False,'owner_snapshot_blocker':'river_irq_register writes ordinary arg and fn without a lock or generation shared with observer; barriers are not read-side exclusion; no immutable ownership lifecycle is established.','unhandled_path':'fallback cdp handler if present, otherwise mask INTID; then EOI','pon_candidate_read_plan':{'intid':intid,'distributor_offsets':plan,'bit_mask':1<<(intid%32),'config_shift':2*(intid%16),'target_shift':8*(intid%4),'collection_authorized':False}},'suspend_ready':False,'hardware_access':False}

def read_plan(intid):
 assert type(intid) is int and intid in [203,222,240]
 return {'intid':intid,'distributor_offsets':{'group':0x80+4*(intid//32),'enable':0x100+4*(intid//32),'pending':0x200+4*(intid//32),'active':0x300+4*(intid//32),'target_word':0x800+(intid//4)*4,'config':0xc00+4*(intid//16)},'bit_mask':1<<(intid%32),'config_shift':2*(intid%16),'target_shift':8*(intid%4),'collection_authorized':False}

def validate_readback(report,obs):
 plan=read_plan(obs['intid']);assert set(obs)=={'intid','same_boot_verified','registers','owner'} and obs['intid']==plan['intid'] and obs['same_boot_verified'] is True
 assert set(obs['registers'])==set(plan['distributor_offsets'])
 r=obs['registers'];assert all(type(v) is int and 0<=v<=0xffffffff for v in r.values());mask=plan['bit_mask'];owner=obs['owner'];assert owner in ['unregistered','spmi_demultiplexer_verified','unknown']
 return {'enabled':bool(r['enable']&mask),'pending':bool(r['pending']&mask),'active':bool(r['active']&mask),'group_bit':bool(r['group']&mask),'trigger_bits':(r['config']>>plan['config_shift'])&3,'target_byte':(r['target_word']>>plan['target_shift'])&255,'owner':owner,'suspend_ready':False,'irq_delivery_proven':False,'interpretation':'Read-only register snapshot cannot prove IRQ delivery, peripheral routing, secure visibility or a suspend wake source.'}

def main():
 p=argparse.ArgumentParser();p.add_argument('--inputs',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--readback',type=Path);a=p.parse_args();manifest=json.loads(a.inputs.read_text());texts={}
 for key,item in manifest['files'].items():
  path=Path(item['path']);data=path.read_bytes();assert hashlib.sha256(data).hexdigest()==item['sha256'],key;texts[key]=data.decode()
 result=resolve(texts);result['gic']['stock_parent_read_plans']=[read_plan(i) for i in [203,222,240]];result['input_manifest_sha256']=hashlib.sha256(a.inputs.read_bytes()).hexdigest()
 if a.readback:result['optional_readback']=validate_readback(result,json.loads(a.readback.read_text()))
 assert not a.output.exists();a.output.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
