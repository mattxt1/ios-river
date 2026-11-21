#!/usr/bin/env python3
"""Run actual haptics functions from a patched sweet_keys.c under ASan/UBSan.
Usage: python3 tools/test-river-haptics.py PATH/TO/patched/bsd/dev/sweet_keys.c
No phone access. Exercises the buses and reset used by the AW8691.
Run test-river-hardware.py for the current actuator endpoint and pulse worker.
"""
import pathlib, subprocess, sys, tempfile
source = pathlib.Path(sys.argv[1]).read_text()
def function(name):
    pos = source.index('\n' + name + '(')
    start = source.rfind('\n', 0, pos - 1) + 1
    brace = source.index('{', pos)
    depth = 1
    end = brace + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end] + '\n'
preamble=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <errno.h>
#include <stddef.h>
typedef uintptr_t vm_offset_t;
static vm_offset_t ri_qup2=2;
static unsigned busy_reads, late_nack;
static unsigned op, status, spmi_status, loops, command, status_writes, clk, value;
static unsigned spmi_acquires, spmi_releases;
static bool spmi_timed_out;
static bool ri_spmi_acquire(void) {spmi_acquires++;return true;}
static void ri_spmi_release(bool timed_out) {spmi_releases++;spmi_timed_out=timed_out;}
static bool readback=true;
static uint32_t ri_rd(vm_offset_t base,unsigned off) {
 if(base==3) return spmi_status;
 if(off==0x18) return op;
 if(off==0x404) {
  if (busy_reads) {busy_reads--;return 0x100;}
  return status | (late_nack ? 8 : 0);
 }
 if(off==0x218) return 0x00910187; /* tag, count, chip ID */
 return 0;
}
static void ri_wr(vm_offset_t base,unsigned off,uint32_t v) {
 if(base==3 && off==0) command=v;
 if(base==3 && off==8) status_writes++;
 if(off==0x400) clk=v;
}
static void delay(unsigned n) {(void)n;loops++;}
static bool ri_qup_state(vm_offset_t q,unsigned st) {(void)q;(void)st;return true;}
static bool ri_spmi_read(vm_offset_t obs,unsigned off,unsigned count,uint32_t *v) {
 (void)obs;(void)off;(void)count;*v=value;return readback;
}
'''
main=r'''
int main(void) {
 uint8_t tx=0,rx=0;
 op=0x100; loops=0; /* service needed is NOT write completion */
 assert(!ri_qup_xfer_locked(2,0x5b,&tx,1,NULL,0)); assert(loops==2000);
 op=0x400; assert(ri_qup_xfer_locked(2,0x5b,&tx,1,NULL,0)); assert(clk==0x35d);
 assert(ri_qup_xfer_locked(1,1,&tx,1,NULL,0)); assert(clk==((62u<<16)|124u));
 status=0x100;loops=0;assert(!ri_qup_xfer_locked(2,0x5b,&tx,1,NULL,0));assert(loops==2000);
 status=0;busy_reads=3;assert(ri_qup_xfer_locked(2,0x5b,&tx,1,NULL,0));assert(busy_reads==0);
 busy_reads=3;late_nack=1;assert(!ri_qup_xfer_locked(2,0x5b,&tx,1,NULL,0));late_nack=0;
 status=8; assert(!ri_qup_xfer_locked(2,0x5b,&tx,1,NULL,0));status=0;
 op=0x820; assert(ri_qup_xfer_locked(2,0x5b,&tx,1,&rx,1));assert(rx==0x91);
 assert(!ri_qup_xfer_locked(2,0x5b,&tx,17,NULL,0));
 spmi_status=1;assert(ri_spmi_write(3,0x45,3));assert(command==0x450);
 spmi_status=5;assert(!ri_spmi_write(3,0x45,3)); /* DONE + DENIED */
 spmi_status=3;assert(!ri_spmi_write(3,0x45,3)); /* DONE + FAILURE */
 spmi_status=9;assert(!ri_spmi_write(3,0x45,3)); /* DONE + DROPPED */
 spmi_status=0;loops=0;assert(!ri_spmi_write(3,0x45,3));assert(loops==2000);
 assert(spmi_acquires==5 && spmi_releases==5 && spmi_timed_out);
 assert(status_writes==0); /* arbiter STATUS is not W1C */
 spmi_status=1;value=3;assert(ri_reset_wr(3,4,0x45,3));
 value=0x30;assert(!ri_reset_wr(3,4,0x45,3));
 value=3;readback=false;assert(!ri_reset_wr(3,4,0x45,3));readback=true;
 puts("PASS: QUP completion/NACK/read framing and SPMI opcode/errors/timeout/reset readback");
}
'''
code=preamble+''.join(function(n) for n in ['ri_qup_xfer_locked','ri_spmi_write','ri_reset_wr'])+main
with tempfile.TemporaryDirectory(prefix='river-haptics-test-') as temp:
    c=pathlib.Path(temp)/'test.c';c.write_text(code)
    exe=pathlib.Path(temp)/'test'
    subprocess.run(['clang','-std=c11','-O1','-g','-fsanitize=address,undefined',str(c),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
