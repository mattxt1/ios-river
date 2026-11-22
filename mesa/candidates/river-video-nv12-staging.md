# NV12 staging recovery and next isolated slot

The 55-second USB staging attempt timed out before the probe was staged or invoked. The original guard incorrectly treated absent final path as cleanup proof while rput could still finish its sidecar and rename it. A later read-only recovery found the exact complete candidate. Authorized recovery verified its SHA-256/size, confirmed no writer twice, removed it, verified candidate and sidecar absence twice, and checked original renderer, Home, audio and Wi-Fi. No kill, retry or reboot was needed. Reservation was released after recovery. The native candidate remains untested.

Candidate remains 68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715, 20091616 bytes. Probe remains 457ec128ab230cc391b0f82d1f1bd6c771c2c8ed331227acbf6398bee4e39edd. Neither artifact changed.

## Concrete next transfer plan

A fresh exclusive coordinator slot and unique --slot-token are required. No reboot or playback is included. The runner defaults to existing trusted Wi-Fi with unchanged SSH host-key verification. The renderer upload has a 150-second host cap; small helpers have 30 seconds. The longer cap is a bounded allowance, not a measured guarantee or a diagnosis of the earlier timeout. The local runner can yield while SSH runs. No transport fallback or retry occurs automatically.

Before any upload, refuse both preexisting final and .rput paths including symlinks and require no existing rput process. Record the slot as attempted before staging. After each successful SSH receiver completion, verify exact remote digest and byte count, sidecar absence and writer absence. Verify boot identity/Home/contract/original renderer before candidate staging. The system renderer is never replaced. Invoke the unchanged isolated probe at most once with its existing native and host caps.

Any timeout, nonzero transfer result or uncertain writer leaves transfer_uncertain set. Every exit independently attempts original renderer/launchd hashes, service/audio/Wi-Fi health, Home and process checks. A failed check cannot suppress the remaining read-only checks. With uncertain transfer, do not unlink files, kill generic rput, retry or release ownership. Report exact destination/sidecar and require coordinated recovery; a process snapshot alone does not clear transfer uncertainty. The current rput has no remote deadline, so receiver lifetime is not guaranteed by the host cap. A remote receiver supervisor would be a separate artifact and review; this plan makes no such guarantee.

Only a fully completed transfer plus successful recovery checks permits exact owned-file removal. Verify final and sidecar absence twice, separated by two seconds; repeat original hashes and health after cleanup. Retain reservation on any failure. Original renderer and launchd checks occur even after preflight/staging/probe failures. No broad-log readback is introduced.

## Offline verification

Actual finalization function passed eight injected paths: success, uncertain transfer, hash mismatch, health timeout, locked Home, active writer, removal failure and failed absence. All independently attempted original hashes and health checks. Every failure retained ownership; uncertain writer and pre-cleanup failures skipped deletion. Default offline execution reverified signed candidate/probe/rollback and pinned source/image hashes. No device command ran during hardening. The guard is ready for coordinator review and a fresh exclusive slot; the transfer strategy is not yet device-qualified.
