# Coordinator-only temporary wake-readiness test

The image adds only the fixed read-only wake sysctl to verified0377. It retains
exact dark-idle/reset sources and607-byte bootargs, firmware/RiverFiles/shim/ADT.
Use the candidate-manifest identity, not a filename or the old0377 kernel UUID.
No suspend, IRQ routing, mask, touch mode, PMIC control or reset change is included.

This file is a procedure, not live authorization. Coordinator owns reservation,
one temporary boot, camera/OBS, all physical cues and recovery decisions.

1. Hash-check image/helper against candidate-manifest, require live River fastboot
   serialZY226HM8QB/productriver before separately authorized temporary boot.
   Check the new exact kernel UUID, one rdi1/rfast1 token and expected boot time.
   Confirm responsive Home/brightness/fit/edge taps, stable services/audio/Wi-Fi,
   trusted USB and reset helper readiness. Do not run snapshot on an old kernel.
2. Exclusively stage the signed helper at a unique owned root0700 temporary path;
   verify its exact SHA256/bytes before invoking. Refuse pre-existing paths.
   Take one awake snapshot with stdinDEVNULL, host5s/native3s/output4KiB cap.
   Require exit0 and four full lines; save raw stdout as awake.txt. Helper exits.
3. Film one ordinary physical Power-button off, approximately60s dark, then one
   physical Power-button wake, with fixed cable/radios/brightness/audio and no
   probes during dark. Stop on unexpected wake, no Lock Screen within10s or any
   unsafe condition; no automatic repeat. Record unobscured contact/first-light
   timestamps if comparing wake latency. Unlock once and verify Home/edge touch.
4. Take one post-wake endpoint using the same helper and caps, save after.txt.
   One USB success plus expected hostECM/route/address/identity is required for
   USB-restoration pass. Preserve first failure; only separately coordinated Wi-Fi
   recovery may supply missing evidence, and it cannot turn USB failure into pass.
   Verify unchanged boot/kernel and normal Home/services/audio/Wi-Fi.
5. Offline run: python3 analyze.py awake.txt after.txt. Require same boot/timebase,
   ordered nonoverlapping clocks and full protocol1 endpoints. Report raw GPIO65
   config/IRQenable/status, modulo32 PONpoll delta, scheduler tick deltas and clock
   gap bounds. Counter wraps are modular; do not extrapolate over multi-wrap spans.
   irq_enable0 is a blocker to using thatGPIO wake route. irq_enable1 or a latched
   event is NOT proof of GIC delivery, CPU residency or suspend wake. Increasing
   PON counters show the running poller. CPU idle ticks are scheduler accounting.
6. After quiescence, remove only the exact unique staged helper after hash check,
   confirm absence and Home/health. Coordinator separately arranges rollback to
   the unchanged device-verified0377 image using the retained proven reset path
   when fresh readiness permits, or physical recovery on uncertainty. Recheck
   rollback UUID/bootargs/Home/fit/services/USB and release only with exact cleanup.

Any helper version/identity mismatch, missing mappings (ENXIO), permission error,
short read, timeout, changed boot or malformed evidence is indeterminate. Do not
retry a snapshot, poll rapidly, acknowledge GPIO IRQs, alter GIC state, force CPU
idle, suspend or reset USB as part of this test. Same-boot endpoint clocks cannot
identify a hardware wake source or establish real power collapse by themselves.

Rollback is exact unchanged0377 imageSHA
7d1d76f1abc47a8e2cdab7aafaa956a84a44fc7f3b4cbf7c751211af4a31da65,
UUID F297B3D3-620F-3681-8E5F-29A5F5A1BAA7. Ultimate baseline0372 imageSHA
3f635c85bafdf1a5f25f30c65ed5003683fa2578d9f25fa09f52e42c9ba9f1a4
also remains available; no rollback image is generated or rewritten here.
