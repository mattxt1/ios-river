# Fresh retained-stage video continuation

Qualified offline on 2026-11-22. No device action is implied by this document.
The main chat coordinates every next phase. Keep the River video reservation.

Ready manifest: `/Users/matttyson/Developer/Codex/2026-11-20/river-video-milestone/work/renderer-nv12-v1/onscreen-v2/continuation-v1/ready-manifest.json`

SHA256: `8bd66482cc0b0fa48941dfda35e682ee719ba6299cd285bb20203eef092a0f1c`

Attempt nonce: `02a1bb20c1563b38ce2cffa1341a9766`

Playback nonce: `fd342290c92d9df8d06759b9ddb7e569`

The prior v2 candidate boot was consumed and its live proof became stale after
return to fastboot. This continuation creates independent state and new proof
bindings without changing the parent records. It reuses the nine retained files;
only the new read-only access helper is uploaded after the authorized boot.
The candidate compositor image and original-0370 return image remain unchanged.

Run `python3 tools/river-video/video-continuation.py` from this repository for
offline verification only. Execution additionally requires `--execute`, an exact
`--phase`, `--continuation-nonce`, `--manifest-sha256`, a new
`--authorization-token`, and a fresh `--operator-record` supplied through main
coordination. Boot phases require `--bootloader-confirmed`. Playback also requires
a fresh truthful `--panel-record`. Templates in the continuation folder have false
readiness values and cannot authorize execution. Never reset consumed markers.

The six phases are boot-candidate, verify-candidate, playback, boot-rollback,
verify-rollback, and restore-cleanup. Each requires separate coordination. No
extra boot or retry is authorized. The return baseline is original-0370, not the
historical original-0367.

Verification freshly hashes retained helpers before execution, checks runtime,
Home, services, original files, contract, and the loaded renderer path/UUID with
the qualified 640-image helper. The candidate full hash uses a signed read-only
single-fd helper, native 25 seconds and host 35 seconds, with output capped at
1024 bytes. The previous native five-second deadline timed out; raising the host
limit alone could not address that failure. This larger native bound is qualified
on host tests, not a guarantee of device performance.

A successful full hash creates a boot/session/manifest/service-bound 300-second
receipt. Subsequent metadata identity checks use native five/host eight seconds;
changed inode, size, ownership, mode, timestamps, processes, expired lease, or
return attempts block playback. Before arm, current identity/processes and fresh
operator/panel timing are checked again. Physical fit, touch, edges and playback
still require main-coordinated observation. A host model is not visible playback
proof. Cleanup requires strict original renderer proof and exact owned-file
verification before removal and reservation release.

Validation passed: 21 actual C policy/deadline cases with ASan/UBSan; 32 protocol
rejection cases; a modeled complete six-phase flow and seven fault flows covering
loaded identity, access failure, lease expiry, rollback identity, retained hashes,
file mutation, and pre-arm expiry. Full flow uses actual retained 20 MB hash and
metadata checks; SSH, boot, services, dyld, app and panel are modeled. Reports and
transcripts are retained locally under the continuation folder. The production
ready manifest pins the source, signed helpers, original artifacts and reports.
