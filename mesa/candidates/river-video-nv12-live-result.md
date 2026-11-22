# Isolated NV12 candidate passed on River 0370

One fresh coordinator-authorized compressed staging and isolated offscreen probe completed successfully on the existing exact 0370 boot. No playback, global renderer replacement, reboot or retry occurred. Reservation released after cleanup and recovery checks.

Exact signed receiver d34e71bd792fbed5ce4123cf339aeae0283080c55f2462b8db0f821aa77a8a7e accepted gzip4370433 bytes and reconstructed20091616 bytes with SHA68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715. Receiver acknowledgment, independent device hash/size and writer quiescence all passed before probe staging. No transfer/native/host deadline failure occurred.

Probe457ec128ab230cc391b0f82d1f1bd6c771c2c8ed331227acbf6398bee4e39edd was invoked once and is consumed. Renderer file hash, loaded UUID1E63A102-BC67-3372-8171-AD3B03F2E508, EAGL/GLI/GL symbol ownership and FD506 identity matched. Direct RGBA and imported BGRA controls passed. Both NV12 planes imported in luminance/luminance-alpha and red/red-green forms. All14 offscreen four-quadrant readbacks exactly matched expected values, zero GL errors/mismatches. Same-texture Y-only update changed only luminance samples; UV-only update changed only chroma samples, in both mappings. Resource cleanup reported zero GL error.

The actual surface retained the observed layout: allocation65536, Y128x256 offset64/bpe1/pitch128, UV64x128 offset32832/bpe2/pitch128, while root pitch196. The candidate handles this actual plane layout and CPU-producer seed refresh. Original p0340 had rejected these NV12 imports with passing RGBA/BGRA controls, so the isolated renderer gap is now demonstrated fixed by the candidate.

Scope remains self-created CPU-updated IOSurfaces and isolated component samples. No new video decode, AVPlayerLayer, compositor scanout, color conversion, decoded GPU-producer synchronization or physical moving-picture proof is established by this run. The system renderer remains p0340. Visible playback is a separate coordinated next step.

Exact six staged files were removed (identity, Home, contract, receiver, private candidate, probe). All final paths plus .rput/.rvz sidecars were absent twice, two seconds apart. Original p0340 SHAe920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc and launchdSHAf2e46cb65913ce39fbfca1d93b780f4212334d49d970a49c150bb98e5b42e0b0 matched after cleanup. Home unlocked, SpringBoard26 and mediaserverd28 stable, audio enabled1/worker1/blocked0/error0, Wi-Fi associated. No owned writer/probe process remained. Reservation released.

Private evidence: work/candidate-plane-0370-20261122T021327861735Z/result.json, probe.txt, recovery-summary.json, final-absence-{0,1}.txt, post-cleanup-installed-hashes.txt and post-cleanup-health.txt. Native12s/32KiB and host20s/64KiB probe limits remained intact. Fresh authorization is required for any further device action; do not replay the consumed probe.
