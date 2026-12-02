# River hardware milestone handoff

Checkpoint prepared December 1, 2026. The last device evidence is from
November 25. River returned to Motorola fastboot after the Venus preflight
and has since been disconnected. Check the actual connection and board
identity when work resumes. All three hardware milestones remain open.

| Milestone | Verified on River | Remaining hardware check |
| --- | --- | --- |
| Bluetooth | The internal controller completed genuine LE scan commands. The stock Classic capability query returned true on a fresh boot after one stale MobileGestalt cache entry was invalidated. The original cache was backed up and the exact single-byte change was verified. | The native manager still reported unavailable before a Settings action. Confirm the Settings row, discovery, pairing, and reconnect with a real peripheral. |
| Venus video | River excluded the 8 MiB firmware window from the kernel allocator. Both Venus power domains and clock branches passed qualification. The private port changed from 0 to 2 and back with the shared register unchanged. The latest preflight verified the retail input bundle and a running SCM crypto path across 46 reads with all AP crypto votes present. | Run the first reviewed PAS9 authentication and shutdown test. Then establish the owned HFI queue mapping, receive a real firmware reply, decode a clip on Venus, and display the resulting frames in an iOS app. The previously visible H.264 clip used software decoding. |
| Charging | The supervised test issued an enable command and verified stop and restoration. No positive pack current was observed. The two latest write-free preflights measured 4.031 V and 4.049 V, above the 4.025 V entry ceiling of that test. | Obtain an admitted, supervised telemetry run and measure real pack current. Verify independent thermal cutoff before enabling routine charging. |

## Source branches

| Branch | Checkpoint |
| --- | --- |
| [Native Bluetooth](https://github.com/mattxt1/ios-river/tree/codex/river-stock-bluetooth-hands-free) | `2bacd6a` |
| [Bluetooth bring-up and firmware comparison](https://github.com/mattxt1/ios-river/tree/codex/river-bluetooth) | `29e6faa` |
| [Native Venus](https://github.com/mattxt1/ios-river/tree/codex/river-venus-reservation-qualification) | Built and device-tested through `22e4009` |
| [Venus userspace and NV12](https://github.com/mattxt1/ios-river/tree/codex/river-venus-nv12-frames) | `61182df` |
| [Video playback and hardware research](https://github.com/mattxt1/ios-river/tree/codex/river-video-playback) | `dd9efb5` |
| [Charging telemetry](https://github.com/mattxt1/ios-river/tree/codex/river-adc-context-diagnostic) | `f0d2adf` |
| [Charging input snapshot](https://github.com/mattxt1/ios-river/tree/codex/river-charge-input-diagnostic) | `13a7098` |
| [Cached charging diagnostics](https://github.com/mattxt1/ios-river/tree/codex/river-charge-cached-diagnostic) | `e25051f` |
| [Original charging diagnostics](https://github.com/mattxt1/ios-river/tree/codex/river-charge-diagnostic) | `ba6b28c` |
| [Power and dark idle](https://github.com/mattxt1/ios-river/tree/codex/river-dark-idle-0377) | `fbbcf80` |
| [Performance and usability](https://github.com/mattxt1/ios-river/tree/codex/river-performance-milestone) | `f08eaea` |

The [checkpoint tools](tools/river-checkpoint/README.md) preserve the
Bluetooth cache diagnosis and exact stock Venus input preparation.
The [PAS trial draft](xnu/candidates/river-venus-pas-trial-draft.patch)
is outside the numbered patch series. It applies to the retained
`22e4009` source. It has no native build or device result. Its proposed
test starts and stops signed firmware without publishing HFI queues and
retains the firmware reservation until reset. Before attempting it, review
the composed resource and shutdown path, build it separately, and keep the
`22e4009` preflight image as a reference.

## Device test sequence

1. Check for a fresh device reservation and verify the board in fastboot.
   Use a temporary boot with the matching kernel and signed helper contract.
2. Use the repaired early-identity Bluetooth boot when the AirPods Max are
   available. Check the UI and real peripheral behavior before spending
   more time on the now-verified Classic capability gate.
3. For video, verify the actual PAS responses first. Once the firmware
   starts, the first real HFI response needs a nonsecure IOMMU context
   and owned queue backing. A response from a host fixture proves neither.
4. Run the charging test only after fresh source and pack admission and
   with someone at the USB cable. Preserve the calibrated pack-temperature
   path, current limit, and independent stop verification.

Keep raw captures, measured controller addresses, paired cache backups,
proprietary inputs, boot images, and credentials in restricted local
storage. Source branches are separate checkpoint refs. Cross-milestone
integration has not been tested.
