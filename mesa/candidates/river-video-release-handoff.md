# River 0370 plus NV12 release handoff

The one closed live session produced physically observed moving colored video
using the original bundled H264320x180/24fps clip and normal AVPlayerLayer.
Fourteen advancing layer-ready samples, one completed four-second item and a
partial second loop corroborate it. Original0370 has been positively restored,
the temporary candidate is excluded, staged files removed and reservation released.
This is evidence for this local playback case. Safari, other codecs, resolutions,
streaming, DRM, sustained playback, audio/video sync, hardware decode, power and
sleep behavior have not been qualified by this session.

## Source and binary provenance

The offline package tool takes the local milestone work directory and a new
output directory. It verifies native renderer/rollback/image hashes and signatures,
all 28 preserved River source inputs, the NV12 helper, and exact reverse/forward
application of the NV12 patch with zero fuzz. It packages a 29-file River source
overlay, three ordered patches, license reference, cross file and actual Meson
build options, exact local binary/image copies, runner sources and evidence.
No Apple SDK artifacts are included. Upstream Mesa is the complete local tree at
work/renderer-nv12-v1/mesa, base commit
ddaf85e353442d9d7f192fdcf1823e652e3f2ee3 (Mesa26.2.5). The overlay is not an
independent full Mesa distribution; keep the upstream source/license tree.

Apply river-0339-full.patch, river-0340-profile-report.patch, then
river-video-nv12-v1.patch to that exact upstream commit. The 29-file source overlay
is an alternate byte-verifiable representation of the resulting River changes,
not an additional patch to stack. Candidate eagl/helper hashes are recorded in
manifest.json. Reuse the recorded cross file/build options with the preserved
Meson/Mako/PyYAML/Bison3/Ninja environment and disabled wrap downloads; build with
Ninja. The existing signed candidate is the measured artifact. A rebuild receives
its own hash/UUID/signature and requires fresh artifact qualification; reproducible
signed bytes are not assumed. Host source regressions are
`tools/test-river-nv12-renderer.py` and `tools/test-river-renderer-overhead.py`.

Candidate renderer68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715
adds checked CPU copies of individual linear420v/420f planes and seed refresh.
It preserves packed paths and does not implement a hardware decoder. Original
p0340 renderer e920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc
remains the rollback renderer.

## Runner correction for future sessions

Historical runner and manifests stay unchanged. capture-player-ready-v2.py writes
an exclusive consumed-attempt marker before invoking arm once. Normal completion
requires the exact two-line acknowledgement and exit0. A host timeout can be
accepted only with that exact bounded acknowledgement plus one separately bounded
current-app log read proving the expected fresh PID/token, ordered unique launch,
AVPlayerLayer backend, ready marker, play-start and an advancing layer-ready sample.
Nonzero exit, excess output, missing or stale corroboration remain failures. There
is no second arm or confirmation polling. The future guard must supply the fresh
current app identity from its existing pre-arm checks and a pinned log command.
It must retain the existing exclusive gate, observer lease, runtime/file/service
checks and owned-app cleanup. This runner is host-qualified, not deployed.

The observed timeout occurred after gate acknowledgement and actual video start;
its exact helper/SSH completion cause is unproved. Runner acceptance is not codec,
hardware or full-session success. Keep capture/launch completion and app item-end
checks separate. The package includes actual-child-process fault tests and the
read-only saved River evidence used to qualify confirmation parsing. From the
package root, rerun with `python3 runner/test-capture-player-ready-v2.py NEW_OUTPUT
--saved-log evidence/saved-river-app-log.txt` (one shell command).

## Minimal coordinated rollout

1. Keep original0370 boot image6654635aedfcee57fb0251ff41c03554c0e622d805dd5fc7fba8fae54725d787
   and original renderer available locally with verified hashes. Review the new
   runner integration in a fresh guard/manifest; historical attempts stay consumed.
2. Re-stage the exact candidate with exclusive verified publication, ownership,
   mode and full hash before any boot selecting it. The preserved temporary
   candidate image42460cf432017f35ae92472feeca56073b96c3d4e586159dcd151af87d4c8489
   points into /private/var/tmp, whose candidate was removed at closeout. It is
   therefore not a standalone deployable image. Use one new coordinated diagnostic
   session to qualify the runner and complete three passes with onsite observation.
3. For persistence, prepare a new uniquely versioned /usr/local/lib candidate and
   a new exact boot image selecting that path only for backboardd. Keep p0340
   unchanged. Validate actual image/command-line capacity and use a reviewed
   pre-stage/install path: simply embedding the raw20MB library exceeds the current
   image budget. Existing temporary-path success does not qualify a persistent
   installer, compressed boot payload or replacement of the system renderer.
4. Pin the persistent artifact/path/UUID/image and installer separately. Require
   positive original baseline, exclusive stage/hash/access, then one coordinated
   boot. Verify current boot, loaded candidate path/UUID and baseline exclusion,
   Home/fit/edge taps/services/audio/Wi-Fi before the single watched playback.
5. Stop on uncertainty. Coordinate one exact original0370 return; prove original
   path/UUID loaded and candidate excluded, Home/fit/touch/health and quiescence.
   Remove only exact owned verified staging paths, confirm absence twice, then
   release. Do not flash or make persistence the default before this path passes.

Safari should be a separate later evidence set with a controlled local original
H264 source and explicit browser/current-layer observation. Native AVPlayerLayer
success cannot establish WebKit media-process compatibility or hardware decode.
Any hardware claim needs direct decoder identity/telemetry; no such evidence was
collected here. Persistent deployment remains a proposal, not an authorized action.
