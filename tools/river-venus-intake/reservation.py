"""Bounded offline FDT reserved-memory discovery and proposed Venus comparison.

Never modifies a FDT/payload, reserves live RAM, maps memory or invokes PAS.
"""
import hashlib,struct
BASE=0x80000000
SIZE=0x800000
WINDOW=(0x80000000,0x90000000)
KNOWN=[(0x81800000,0x91400000),(0xeefa0000,0xef0c0000)]

def fdt_nodes(data):
    if type(data) is not bytes or not 40<=len(data)<=1024*1024:
        raise ValueError('bounded FDT bytes required')
    magic,total,os,ot,orv,version,last,boot,st,ss=struct.unpack_from('>10I',data)
    if magic!=0xd00dfeed or not 17<=version or last>17 or not 40<=total<=len(data):
        raise ValueError('unsupported FDT header')
    if os%4 or ss%4 or orv%8 or os<40 or ot<40 or orv<40 or os+ss>total or ot+st>total:
        raise ValueError('FDT block extent/alignment')
    if max(os,ot)<min(os+ss,ot+st):raise ValueError('overlapping FDT structure/strings')
    def cstr(start,end):
        stop=data.find(b'\0',start,end)
        if stop<0:raise ValueError('unterminated FDT string')
        return data[start:stop].decode('ascii'),stop+1
    reserve=[];pos=orv
    while True:
        if pos+16>total or max(pos,os)<min(pos+16,os+ss) or max(pos,ot)<min(pos+16,ot+st):raise ValueError('bad FDT reserve table')
        addr,size=struct.unpack_from('>QQ',data,pos);pos+=16
        if not addr and not size:break
        if not size or addr+size>1<<64 or len(reserve)>=128:raise ValueError('invalid FDT reserve entry')
        reserve.append({'name':'memreserve','start':addr,'size':size})
    nodes={};stack=[];pos=os;props=0
    while pos<os+ss:
        token=struct.unpack_from('>I',data,pos)[0];pos+=4
        if token==1:
            name,pos=cstr(pos,os+ss);pos=(pos+3)&~3
            if '/' in name or len(stack)>=64 or len(nodes)>=2048:raise ValueError('invalid/deep FDT node')
            path='/'+('/'.join(stack+[name]).strip('/'));stack.append(name)
            if path in nodes:raise ValueError('duplicate FDT node')
            nodes[path]={}
        elif token==2:
            if not stack:raise ValueError('unbalanced FDT node')
            stack.pop()
        elif token==3:
            if not stack or pos+8>os+ss:raise ValueError('invalid FDT property')
            length,nameoff=struct.unpack_from('>II',data,pos);pos+=8
            if nameoff>=st or pos+length>os+ss:raise ValueError('FDT property extent')
            name,_=cstr(ot+nameoff,ot+st);path='/'+('/'.join(stack).strip('/'))
            if name in nodes[path] or props>=32768:raise ValueError('duplicate/excess FDT property '+path+':'+name+' count='+str(props))
            nodes[path][name]=data[pos:pos+length];props+=1;pos=(pos+length+3)&~3
        elif token==4:pass
        elif token==9:
            if stack:raise ValueError('unclosed FDT node')
            break
        else:raise ValueError('unknown FDT token')
    else:raise ValueError('missing FDT end')
    return nodes, reserve


def fdt_regions(data):
    nodes, reserve = fdt_nodes(data)

    def cells(props,key,default):
        b=props.get(key)
        if b is None:return default
        if len(b)!=4:raise ValueError('invalid cell count')
        n=struct.unpack('>I',b)[0]
        if n not in (1,2):raise ValueError('unsupported cell width')
        return n
    root=nodes.get('/')
    if root is None:raise ValueError('missing root')
    ac,sc=cells(root,'#address-cells',2),cells(root,'#size-cells',1)
    def regs(blob,a,s):
        stride=4*(a+s)
        if not blob or len(blob)%stride:raise ValueError('malformed reg cells')
        result=[]
        for off in range(0,len(blob),stride):
            addr=int.from_bytes(blob[off:off+4*a],'big');size=int.from_bytes(blob[off+4*a:off+stride],'big')
            if addr+size>1<<64:raise ValueError('reg overflow')
            result.append((addr,size))
        return result
    memory=[];fixed=list(reserve);dynamic=[]
    reserved=nodes.get('/reserved-memory',{})
    if reserved.get('ranges',b''):raise ValueError('translated reserved-memory unsupported')
    ra,rs=cells(reserved,'#address-cells',ac),cells(reserved,'#size-cells',sc)
    for name,prop in sorted(nodes.items()):
        if prop.get('device_type')==b'memory\0' and 'reg' in prop:
            if name.count('/')!=1:raise ValueError('nonroot memory bus unsupported')
            for addr,size in regs(prop['reg'],ac,sc):memory.append({'name':name,'start':addr,'size':size})
        if name.startswith('/reserved-memory/') and name.count('/')==2:
            if 'reg' in prop:
                for addr,size in regs(prop['reg'],ra,rs):
                    if size:fixed.append({'name':name,'start':addr,'size':size,'no_map':'no-map' in prop,'status_raw':prop.get('status',b'').rstrip(b'\0').decode('ascii')})
            elif 'size' in prop:
                if len(prop['size'])!=rs*4:raise ValueError('dynamic size cells')
                dynamic.append({'name':name,'size':int.from_bytes(prop['size'],'big'),'reg_assigned':False})
    return {'memory':memory,'fixed_reserved':fixed,'dynamic_reserved':dynamic}

def compare(data,kind='base_before_ABL'):
    if kind not in ('base_before_ABL','saved_ABL_live_claim'):raise ValueError('explicit FDT provenance kind required')
    regions=fdt_regions(data);end=BASE+SIZE
    collisions=[r for r in regions['fixed_reserved'] if r['start']<end and BASE<r['start']+r['size']]
    ram=any(r['start']<=BASE and end<=r['start']+r['size'] for r in regions['memory'])
    return {'schema':1,'FDT_sha256':hashlib.sha256(data).hexdigest(),'FDT_kind_claim':kind,
            'proposal':{'base':BASE,'size':SIZE,'end':end,'alignment':0x400000},
            'within_stock_window':WINDOW[0]<=BASE and end<=WINDOW[1],
            'known_hole_overlap':any(a<end and BASE<b for a,b in KNOWN),
            'declared_RAM_covers_proposal':ram,'fixed_reservation_collisions':collisions,
            'base_or_live_provenance_independently_verified':False,
            'live_ABL_overlay_still_required':kind=='base_before_ABL',
            'explicit_XNU_and_shim_exclusion_required':True,
            'reservation_established':False,'PAS_allowed':False,'regions':regions}

def payload_geometry(blob):
    if type(blob) is not bytes or len(blob)>38*1024*1024:raise ValueError('bounded payload/boot image required')
    whole_hash=hashlib.sha256(blob).hexdigest()
    if blob[:8]==b'ANDROID!':
        if len(blob)<48:raise ValueError('short boot image')
        kernel=struct.unpack_from('<I',blob,8)[0];ramdisk=struct.unpack_from('<I',blob,16)[0];page=struct.unpack_from('<I',blob,36)[0];version=struct.unpack_from('<I',blob,40)[0]
        if version>2 or not 2048<=page<=65536 or page&(page-1):raise ValueError('unsupported boot format')
        off=page+((kernel+page-1)&~(page-1))
        if off>len(blob) or ramdisk>len(blob)-off:raise ValueError('boot ramdisk bounds')
        blob=blob[off:off+ramdisk]
    if len(blob)<0x2a8:raise ValueError('short SWEETXNU payload')
    magic,version,n=struct.unpack_from('<8sII',blob)
    virt,entry,ao,asz,kend,phys,mem=struct.unpack_from('<7Q',blob,0x10)
    if magic!=b'SWEETXNU' or version!=1 or not 1<=n<=64 or 0x2a8+32*n>len(blob):raise ValueError('payload header/table')
    if phys!=0x18000000 or mem>0x100000000-phys or ao&7 or ao>len(blob) or (asz+7)&~7>len(blob)-ao:raise ValueError('payload bounds')
    intervals=[]
    for i in range(n):
        va,sz,fo,fs=struct.unpack_from('<4Q',blob,0x2a8+32*i)
        if va<virt or va&7 or sz&7 or fo&7 or fs>sz or fo>len(blob) or ((fs+7)&~7)>len(blob)-fo:raise ValueError('segment shape/source bounds')
        dest=phys+va-virt
        if not sz or dest>=0x100000000 or sz>0x100000000-dest:raise ValueError('segment destination bounds')
        intervals.append({'name':'segment'+str(i),'start':dest,'size':sz})
    if kend<virt or entry<virt:raise ValueError('bad kernel/entry base')
    adt=phys+kend-virt;ba=(adt+asz+0x3fff)&~0x3fff;top=ba+0x4000;ep=phys+entry-virt
    if any(x['start']+x['size']>adt for x in intervals) or top>0x100000000 or ep>=0x100000000:raise ValueError('kernel end/ADT/entry bounds')
    intervals.append({'name':'ADT_and_boot_args','start':adt,'size':top-adt});intervals.append({'name':'entry','start':ep,'size':4})
    forbidden=[(BASE,BASE+SIZE)]+KNOWN
    collisions=[r for r in intervals if any(a<r['start']+r['size'] and r['start']<b for a,b in forbidden)]
    return {'input_sha256':whole_hash,'payload_sha256':hashlib.sha256(blob).hexdigest(),'destinations':intervals,'top_of_kernel_data':top,'reservation_or_known_hole_collisions':collisions,'source_geometry_clear':not collisions,'reservation_present_in_kernel_not_verified':True}

if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('dtb',type=Path);p.add_argument('--kind',default='base_before_ABL');p.add_argument('--payload',type=Path);a=p.parse_args()
    with a.dtb.open('rb') as f:data=f.read(1024*1024+1)
    result=compare(data,a.kind)
    if a.payload:
        with a.payload.open('rb') as f:blob=f.read(38*1024*1024+1)
        result['payload_comparison']=payload_geometry(blob)
    print(json.dumps(result,sort_keys=True,indent=2))
