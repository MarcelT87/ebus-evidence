# Parser and validation status

This document records the current public assurance boundary for the
`ebus-evidence` raw-log parser and the independent real-world validation that
supports it.

It is not a protocol-semantics document. A structurally valid transaction can
still contain an unknown value whose meaning is not established.

## Current parser acceptance boundary

Normal input is an ebusd **message-mode** raw log.

Before a record can become a normal `Frame` or contribute to Evidence, the
parser validates the parts that are observable in that representation:

1. request length and request/master CRC;
2. positive/negative command acknowledgement (ACK/NAK);
3. response presence when the target is a slave;
4. response length and response CRC;
5. final response acknowledgement where applicable;
6. direction changes and absence of unexplained transaction tails.

Broadcasts and master-target transactions use their corresponding shorter
transaction shapes.

CRC-invalid, NAK-bearing, truncated or otherwise incompletely proven records are
counted as `non_frames`. They do not create Evidence events.

Retry-shaped records are currently handled fail-closed rather than being
reconstructed into a second transaction.

## ebusd message-mode is a representation

The supported input is not assumed to be a lossless physical-wire capture.
ebusd formats the message-mode log after its own echo handling.

An independent dataset exposed a current upstream edge case: when an
ebusd-initiated request ends on-wire in `00`, a real slave ACK `00` can be
suppressed as an apparent echo by `ProtocolHandler::notifyDeviceData()`.

The upstream behaviour is tracked as
[john30/ebusd#1800](https://github.com/john30/ebusd/issues/1800).

The parser's compatibility handling is deliberately narrow. It is used only
when:

- the transaction was initiated by ebusd;
- the target is a slave and therefore expects a response;
- the outgoing request really ends on-wire in `00`;
- the incoming segment can be parsed from byte 0 as one complete CRC-valid
  response;
- ebusd's final outgoing response ACK is present and valid;
- no extra tail/direction segments remain.

This covers both a logical request CRC of `00` and a logical CRC of `a9`,
which is byte-stuffed on wire as `a9 00`. A logical CRC of `aa` is
byte-stuffed as `a9 01` and does not qualify.

The parser does not invent an omitted ACK for passive traffic and does not
reconstruct missing response bytes. If the remaining log representation is not
sufficient to validate one complete transaction, the record stays a non-frame.

## Independent full-dataset validation

Issue #22 provided an independent Vaillant aroTHERM plus HW5103 dataset
containing **4,818,571 message-mode raw-log lines**. The same static dataset was
re-imported repeatedly while the transport parser was hardened.

### CRC-only hardening (#25)

After request/response CRC validation:

```text
Frames observed ...... 4,767,302
Evidence events ......   209,980
Non-frames ...........    51,225
Skipped ..............         0
```

531 formerly accepted records became explicit non-frames. Two one-off B512
`/0613` values (`2` and `9`) disappeared and were confirmed from their raw
windows to have invalid request CRCs.

Established B512 states `0`, `3`, `5` and `6` remained.

### ACK/NAK and complete transaction framing (#26)

With full transaction framing enabled:

```text
Frames observed ...... 4,660,064
Evidence events ......   209,957
Non-frames ...........   158,463
Skipped ..............         0
```

Most newly excluded records were incomplete transactions. In particular,
100,841 of 103,091 `missing_command_ack` records were unanswered `07 04`
identification probes to unused addresses. Those remain non-frames because no
complete transaction exists.

The actual Evidence families remained stable.

### ebusd omitted-ACK compatibility (#28)

The identical dataset was imported again after the narrow logger compatibility
fix:

```text
Frames observed ...... 4,663,276
Evidence events ......   209,957
Non-frames ...........   155,251
Skipped ..............         0
invalid_command_ack ..        17
```

Compared with the #26 run:

- exactly **3,212** transactions moved from non-frame back to valid Frame;
- all 3,212 were ebusd-initiated transactions matching the logger artefact;
- `invalid_command_ack` fell from 3,229 to 17;
- all 17 remaining cases are passive traffic from other masters;
- all other non-frame reason counts were unchanged;
- the Evidence `checks` state was identical.

This is important: the compatibility path recovered exactly the affected
ebusd-initiated representation without changing the established Evidence.

The final independent Evidence checks included:

- B512 `/0613`: states `0=44097`, `3=31`, `5=6456`, `6=157985`;
- B512 response `0200ff=208569`, with no new variants;
- `/a80e`: 463 observations, all `0.0`;
- `/ba08`: 462 observations, all `0`;
- `/3538`: 463 observations with response
  `0aff020000000000030001`;
- export: `VALID`, `clean`, public submission `PASS`.

## Cross-hardware real-world check

Issue #38 added an independent Vaillant flexoTHERM exclusive installation with
a different hardware generation:

```text
08  HMU00  SW0308 / HW0403
15  VRC 700 (70000)  SW0614 / HW6903
76  VWZ00  SW0308 / HW0403
```

A static import over about 6 h 50 min produced:

```text
Frames observed ...... 15,987
Passive frames ....... 14,122
ebusd initiated ....... 1,865
Non-frames ........... 4,366
Skipped .............. 0
```

The normal `hw5103-open-evidence` v2 profile produced zero matches for its
four current HW5103 research discriminators. That is useful negative
cross-hardware evidence and supports keeping the bundled v2 profile scoped to
its current HW5103 research path.

A separate, unmerged experimental profile was then run against the identical
source window. It reproduced three structural families on the older hardware:

```text
B507 /0209XX ........ 387
B505 /025c00 ........ 396
B510 /020601 ........ 79
```

while B508 `/0209` and the tested B531/B510 LPC path had zero matches in that
window. These results are research discriminators, not new public protocol
semantics, and the experimental profile is not part of the rc2 release.

The returned experimental bundle verified as `VALID`, deterministic and
public-submission `PASS`, with the privacy-minimized system identity included.

## Additional HW5103 community captures (#42)

[Issue #42](https://github.com/MarcelT87/ebus-evidence/issues/42) contains two
independent submissions from the same contributor, using release candidate
0.1.0rc2 and the bundled v2 profile. Both original ZIPs passed an independent
strict check of the public bundle and submission contract. This is not a
claim that the public CLI was separately executed on both original archives;
the later submission also includes the contributor's own CLI PASS receipt.

| Observation | October 24 initial capture | December 1 follow-up |
| --- | ---: | ---: |
| Accepted frames | 78,540 | 303,424 |
| Evidence events | 4,420 | 16,657 |
| Non-frames | 20,553 | 52,764 |
| Skipped records | 27 | 43 |
| Privacy-minimized system identity | absent | included |

The follow-up is attached to [this comment](https://github.com/MarcelT87/ebus-evidence/issues/42#issuecomment-7308565824).
The two archives are separate submissions, not independent installations.
Their SHA-256 digests are respectively:

```text
8083122bf91e537233d8d73d64b1444a46079e1336c524b0855928350008854c
7b9c3e9851be168b1c69e9fec31c623f644b3c04a1313830d20e816d6bd818c0
```

| V2 check | Initial matches | Follow-up matches | Observed value/response |
| --- | ---: | ---: | --- |
| HMU B509 `/a80e` | 252 | 1,002 | `0.0` |
| HMU B509 `/ba08` | 105 | 379 | `0` |
| VWZIO B51A `/3538` | 10 | 34 | `0aff020000000000030001` |
| VWZIO B512 `/0613` | 4,053 | 15,242 | state `0`, response `0200ff` |

The observed sets are consistent with corresponding observations in #22.
The absence of states 3, 5 and 6 in these windows does not contradict their
presence in the earlier dataset or establish their physical meanings. The
follow-up supplies a collector summary with skip reasons, mainly incomplete
or invalid escape sequences. These are not accepted evidence frames; the
original capture's 27 skipped records remain unexplained. System identity
and producer metadata are not authentication of the physical installation.
No raw log or submitted ZIP is committed. These v2 observations are not an
independent validation of the expanded v3 profile.

## Real-world v3 community submissions (#48 and #49)

On December 3, 2026, the original ZIP attachments from
[#48](https://github.com/MarcelT87/ebus-evidence/issues/48) and
[#49](https://github.com/MarcelT87/ebus-evidence/issues/49) passed independent
strict bundle verification, including the public submission policy, exact
profile bytes, member checksums and deterministic archive layout. Both were
produced with 0.1.0rc3 and the bundled `hw5103-open-evidence` v3 profile.

| Observation | #48 | #49 |
| --- | ---: | ---: |
| Accepted frames | 303,424 | 11,501,541 |
| Evidence events | 129,760 | 5,754,864 |
| Non-frames | 52,764 | 372,286 |
| Skipped records | 43 | 0 |
| Historical profile epochs | 0 | 0 |
| System identity | included | absent |
| Raw context | absent | absent |
| Strict verification | VALID / PASS | VALID / PASS |

Original archive SHA-256 digests:

```text
8bbc95c608922261617b77a3aa93dbee747431a690c358d3723938e29402c897
fbe9de2f3058de58f4216cdd79d8d7aeecd62145f48b6b72a61e2b087d421fbd
```

Both report runtime SHA-256
`7cf275cf6a319e8d00e392eaa65c126831ec5851f761e6583208975cbf5b621c`
and profile SHA-256
`aa2549e652759d0f72d5a84c81374dd3ad85060eb327706d714ecf667df9631f`.
#49 reports the exact clean rc3 release commit
`068d76d0fa1f958da9871e51861e3f3eba027f0b`; #48 reports commit
`6eab9b0b9ee23bcefb0d3ecc83006ef756892c0b` with a dirty working tree.
The latter is accepted as a valid bundle, not as independently reviewed
exact-release producer provenance.

All 18 check entries and aggregate counters reconcile in both bundles.
The v3 profile's bounded distributions explicitly report overflow: #49
contains 401,466 response-variant overflow events among 409,482 B512
`/030f` matches, and 7,307 full-request value overflow events among
512,358 B512 `/0613` matches. The retained distributions must not be
treated as exhaustive. #48 has no reported variant overflow.

These are two contributor submissions, not two newly established independent
installations: #49 reprocesses and extends the installation previously
submitted in #22, and #48 comes from the contributor of #42 with the same
accepted-frame count as the December 1 follow-up. Corpus overlap must
therefore be considered; accepted-frame counts must not be summed as unique
wire observations. Evidence events can overlap across checks. Non-frame
counts are not a physical bus error rate.

This verification establishes real-world v3 bundle interchange and aggregate
accounting for these submissions, not an independent replay of their original
raw logs, authentication of physical hardware, or validation of register
semantics. No raw logs or submitted ZIPs are committed.

## Bundle/verifier robustness

Separate from transport parsing, bundle verification is hardened against
pathological structured input.

Current structure protections include:

- maximum nesting depth: 64;
- maximum traversed structure size: 1,000,000 nodes;
- rejection of repeated/cyclic container references;
- controlled conversion of JSON/YAML recursion failures into bundle validation
  errors;
- iterative traversal for forbidden local resume fields.

These protections complement the existing ZIP/member/uncompressed-size and
submission-policy limits. See [Bundle format](BUNDLE_FORMAT.md).

## What this validation does not prove

The validation above does **not** prove:

- semantic meaning of every request/response field;
- that every possible eBUS device family uses the same traffic patterns;
- that ebusd message-mode logging can represent every physical-wire event
  losslessly;
- that a contributor's physical installation identity is authenticated by a
  bundle.

It does show that the current parser's CRC/framing decisions have been exercised
against one large independent real-world dataset and that the established
Evidence remained stable through the hardening sequence.

## Release-readiness implication

The transport-parser hardening from #25, #26 and #28 is considered independently
cross-validated for the current Vaillant/HW5103 research path.

Further parser changes should be evidence-driven rather than speculative.
Upstream changes to ebusd issue #1800 should be reviewed before removing or
broadening the current narrow compatibility path.
