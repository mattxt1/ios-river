#!/usr/bin/env python3
"""Emit a standalone qualification-only shim delta, not a reservation/PAS build."""
from pathlib import Path
import difflib
f=Path(__file__).resolve().parent;repo=f.parents[1];old=(repo/'shim-river/loader.c').read_text()
new=old.replace('#include "loader.h"','#include "loader.h"\n#include "venus_abl_probe.h"\nstatic uint32_t river_venus_abl_result[RVP_WORDS];')
new=new.replace('uint64_t rd_start, rd_end;','''uint64_t rd_start, rd_end;
	rvp_probe((const uint8_t *)dtb,RVP_LIMIT,river_venus_abl_result);
	con_hex2("VRES", "status=",river_venus_abl_result[3],"geometry=",river_venus_abl_result[14]);
	if (!river_venus_abl_result[13]) return "ABL reservation FDT parse refused";''')
new=new.replace('copy64(adt_pa, rd_start + p->adt_off, p->adt_size);','''copy64(adt_pa, rd_start + p->adt_off, p->adt_size);
	if (!rvp_patch_adt((uint8_t *)adt_pa,(uint32_t)p->adt_size,river_venus_abl_result))
		con_str("VRES", "qualification marker missing; no reservation or PAS");''')
def diff(name,before,after):return 'diff --git a/'+name+' b/'+name+'\n'+''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+name if before else '/dev/null',tofile='b/'+name))
(f/'shim-abl-qualification.patch').write_text(diff('shim-river/loader.c',old,new)+diff('shim-river/venus_abl_probe.h','',(f/'abl_probe.h').read_text()))
print('Qualification-only shim delta emitted; source/kernel untouched')
