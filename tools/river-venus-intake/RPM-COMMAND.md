# Bounded RPM commands, correlated replies and local sleep votes

Current native integration is documented in `NATIVE-RPM.md`. Subsequent audit
found existing0377 patches0294/0298 and retained exact-ACK evidence; the earlier
general missing-envelope/channel conclusion below is superseded for that adapter.
The generic standalone component remains unwired and its tests stay synthetic.

`rpm_command.h` is an isolated one-KVP command engine with mocked callbacks.
`rpm_clock_plan.h` plans shared clock requests and applies active/local-sleep
state explicitly. Neither has a native SMD/GLINK/MMIO adapter or a registered
River caller. No device observer, native build or active control was run here.
Exact inputs are `msm-bus/rpm-smd.c`, `rpm-smd.h` and `clock-rpm.c` from Motorola
18d8f30408af1e77a1c5bb15e422c97a2b54d0c1. Their SHA256s are in host reports.

## What the stock implementation actually confirms

`msm_rpm_send_data` writes request headers and KVPs, registers a message ID and
sends through the selected SMD/GLINK backend. Format0 has a28-byte header;
format1 has16 bytes, including12-bit resource ID and packed context/data length.
Request lengths exclude the outer8-byte v0 or4-byte v1 header. The new encoder
writes little-endian bytes explicitly, validates field ranges and supports one
4-byte clock or8-byte bandwidth KVP, never silently truncating data or IDs.

The encoder is compared byte-for-byte against extracted exact stock setter
functions for100000 combinations spanning both formats, both contexts and both
KVP widths. This qualifies encoding arithmetic, not the target channel state,
resource ownership or response envelope.

ACTIVE `msm_rpm_send_message` ultimately calls `wait_for_completion` without a
bounded wait. A return0 is not always a received ACK: ID1 is a sentinel for
unchanged/unsent data, standalone mode returns without RPM, and the stock
wait function also returns0 when it cannot find its pending list entry.
None of those paths supplies a correlated positive reply to the new engine.

SLEEP/DUAL data is normally copied into a local resource/context buffer by
`msm_rpm_smd_buffer_request`. It then returns ID1 without transmitting the
request. Actual sleep flush allocates another message ID and sends the buffered
packet later. Therefore a successful sleep-set API call must be represented as
`BUFFERED_LOCAL`, not ACKed/applied at the RPM. Actual system-sleep preparation
still needs a shared flush/ACK owner. This worker does not trigger a flush.

## One-attempt bounded transaction

A caller must independently qualify the channel incarnation and exclusive ID
broker, format/reply ABI and bounded transport callbacks. The same shared
broker must include existing XNU RPM users; a new private counter cannot avoid
collisions or stale replies. IDs0 and1 are forbidden. This broker refuses ID
wrap and never reuses an issued ID. It does not purge the RX FIFO or consume
other clients' ACKs: the native shared demultiplexer must dispatch those packets.

`vrpm_execute` validates the request and then consumes the transaction before
calling send once. A typed `NOT_SENT` means the transport independently proved
that nothing was published; a partial write, generic error, lost result or
uncertain enqueue must be `SEND_UNKNOWN`. The engine never automatically
retransmits a command. It accepts only a correctly framed ACK matching the
issued message ID. A different ID cannot confirm the command.

There are at most64 receive polls and1ms delays. Packet size is bounded128
bytes. A transport callback must itself be bounded; operation counts alone
cannot guarantee a physical bus deadline. A timeout, malformed frame, channel
error or unknown send poisons the broker and returns `UNCERTAIN`. A matched
negative reply is reported separately as `REMOTE_NACK` and also poisons the
broker; it does not prove the command had no hardware effect. No compensating
vote, retry, reset or release follows either result. The consumed transaction
retains its first result, message ID, poll count and optional v1 remote error.

The v0 decoder requires a separately qualified service and message-ID KVP key,
with canonical20-byte successful reply, outer length12, value size4 and matching
ID. The exact source provides offsets and uses lengths to recognize success but
does not validate/prove the literal outer service and key. Synthetic tests use
explicit artificial values; they are not River ABI evidence. No guessed msg-key
constant is registered. The v1 candidate checks version/type/length and accepts
the enum-defined ACK3 or NACK4 shapes only after an externally qualified reply
ABI. The stock error-parser conditional itself is inconsistent about the format
for the numeric ACK-service shortcut, so these strict shapes must not be claimed
as independently live-qualified by that code alone. No format is admitted solely
because the encoder knows how to write it.

The River source RPM node names `rpm_requests`, channel type15 and no version
register. The driver defaults to v0 when it has no version mapping; a nondefault
format must be separately established, not guessed from v1 availability.

## Clock plans and inherited votes

`clock-rpm.c` includes `<soc/qcom/clock-rpm.h>`; the guessed neighboring
`drivers/clk/msm/clock-rpm.h` path is not the header. Exact resource type/ID/key
constants must come from that real header and board definitions before any
native plan is registered. The current planner accepts externally qualified
metadata rather than inventing those constants.

The pure planner requires all peer/client enable/rate metadata and inherited
active/sleep votes to be known. It converts Hz to ceiling kHz, matches the exact
stock `to_active_sleep_khz` conversion, and aggregates with max: enabled dual
clients vote both contexts; enabled active-only clients contribute only ACTIVE.
It preserves the independently known inherited baseline in both contexts. It
rejects missing metadata and values exceeding32-bit wire kHz. No raw CBCR/CFG
sample is treated as an RPM vote readback or an inherited-rate discovery.

Applying a plan validates local queue admission before the active side effect.
It sends ACTIVE once through the bounded engine, and only after a correlated
success publishes the sleep command into the local slot. The return value is
`ACTIVE_ACK_DUAL_BUFFERED`, explicitly weaker than all-context hardware-applied.
The active transaction is consumed. A local slot stores the latest unsent value
only for its fixed resource/type/key/width; no callback or message ID allocation
occurs when buffering. Explicit flush uses a separate consumed transaction;
unknown flush completion quarantines that slot. No automatic retry/flush runs.

The earlier `bus_provider.h` callback contract deliberately required all relevant
contexts to be committed and ACKed. The stock sleep API's return0 cannot satisfy
that contract. This new split result must not be translated into `VBP_APPLIED`
unless a future backend distinguishes local dual registration from actual RPM
application and documents the intended admission condition. A global sleep
owner is required before actual suspend; this is separate from ACTIVE HFI work.

## Validation and remaining adapter boundary

100348 ASan/UBSan command/ACK cases pass, including100000 comparisons against
actual extracted request setters, truncation/fuzz fixtures, stale IDs, negative
replies, send uncertainty, packet overflow, ID exhaustion, immutable replay
refusal, local sleep buffering and explicit uncertain flush.100009 clock cases
pass, including100000 comparisons to actual stock conversion/peer calculations,
unknown/overflow refusal, slot validation before sending, one active attempt and
separate dual buffering. All transport calls are mocks.

The actual0377 native envelope/shared lock/ID mechanism is now pinned by
0294/0298 and retained evidence. `river_venus_rpm_native.h` reuses it and sends
set1 physically, like existing0299; see `NATIVE-RPM.md`. The real clock header
and fixed resource constants are also resolved. These developments supersede
the prior missing-transport conclusion. Complete route/QoS/clock/inherited-vote
ownership, GDSC/SMMU/cache/secure lifecycle and coordinated active testing remain
separate gates. No generic model result grants those qualifications.
