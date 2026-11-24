#!/usr/bin/env python3
"""Emit inactive reservation source deltas; never edit shim/XNU/build trees."""
from pathlib import Path
import difflib
f=Path(__file__).resolve().parent;repo=f.parents[1]
old=(repo/'shim-river/loader.c').read_text();new=old.replace('#include "loader.h"','#include "loader.h"\n#include "venus_reservation.h"')
new=new.replace('const struct payload *p = (const struct payload *)rd_start;', '''if (rd_end<=rd_start || rd_end-rd_start<sizeof(struct payload)) return "short payload";
	const struct payload *p = (const struct payload *)rd_start;''')
new=new.replace('uint64_t len = rd_end - rd_start;', '''uint64_t len = rd_end - rd_start;
	if (p->nsegs>(len-sizeof(struct payload))/sizeof(struct payload_seg)) return "short segment table";
	if (p->adt_off>len || p->adt_size>UINT64_MAX-7 || ((p->adt_size+7)&~UINT64_C(7))>len-p->adt_off) return "short ADT copy";
	for (uint32_t i=0;i<p->nsegs;i++) {
		const struct payload_seg *s=&p->segs[i];
		if (s->vmaddr<p->virt_base || s->vmaddr-p->virt_base>RIVER_RAM_HI-p->phys_base ||
		    (s->vmaddr&7) || (s->vmsize&7) || (s->file_off&7) || s->file_size>UINT64_MAX-7 ||
		    s->file_off>len || ((s->file_size+7)&~UINT64_C(7))>len-s->file_off ||
		    !rv_payload_range(p->phys_base+(s->vmaddr-p->virt_base),s->vmsize)) return "reserved payload destination";
	}
	if (p->kernel_end<p->virt_base || p->kernel_end-p->virt_base>RIVER_RAM_HI-p->phys_base ||
	    p->entry_va<p->virt_base || p->entry_va-p->virt_base>RIVER_RAM_HI-p->phys_base) return "bad reserved address";''')
new=new.replace('if (!in_window(adt_pa, top - adt_pa) || !in_window(entry_pa, 4))','if (!in_window(adt_pa, top - adt_pa) || !in_window(entry_pa, 4) ||\n\t    top<adt_pa || !rv_payload_range(adt_pa,top-adt_pa) || !rv_payload_range(entry_pa,4))')
# Exact0205-created header, no native source/build tree access.
patch=(repo/'xnu/patches/0205-river-ram-around-carveouts.patch').read_text();part=patch.split('+++ b/osfmk/arm64/river_phys.h\n',1)[1].split('diff --git',1)[0]
kold=''.join(line[1:] for line in part.splitlines(True) if line.startswith('+'))
assert '#define RIVER_PHYS_HOLES 2' in kold
knew=kold.replace('#define RIVER_PHYS_HOLES 2','#define RIVER_PHYS_HOLES 3').replace('\t{ 0x81800000ULL, 0x91400000ULL },','\t/* Explicit Venus diagnostic reservation; never borrowed firmware RAM. */\n\t{ 0x80000000ULL, 0x80800000ULL },\n\t{ 0x81800000ULL, 0x91400000ULL },')
def delta(name,before,after):return 'diff --git a/'+name+' b/'+name+'\n'+''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+name if before else '/dev/null',tofile='b/'+name))
(f/'shim-reservation.patch').write_text(delta('shim-river/loader.c',old,new)+delta('shim-river/venus_reservation.h','',(f/'reservation.h').read_text()))
(repo/'xnu/candidates').mkdir(exist_ok=True)
(repo/'xnu/candidates/river-venus-explicit-ram-reservation.patch').write_text(delta('osfmk/arm64/river_phys.h',kold,knew))
print('Inactive shim/kernel reservation deltas emitted; no native source modified')
