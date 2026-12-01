# ebus-evidence 0.1.0rc3

Release candidate for passive, file-based evidence collection. The normal
install, doctor, collect/import, export and voluntary sharing workflow is
unchanged.

## Changes

- The default HW5103 profile expands from four to 18 passive checks.
- Selected request and response observations use explicit payload lengths.
- Raw byte pairs are collected within a bounded preceding observation window,
  without physical or semantic interpretation.
- V3 distributions retain bounded variants and disclose omitted-event counts.
- Selected response summaries retain headers rather than changing counter
  payloads.
- V2 profiles remain bundled and accepted by the submission verifier.
- Profile upgrades preserve historical observations and the raw-log checkpoint.
- Trusted submission profiles are loaded from installed package resources,
  not same-named local files.
- Added regression coverage for abrupt process exit, recovery and rotation.

## Upgrade

Stop the collector cleanly and keep a private backup of local state and
contexts. Update the checkout to the release tag and rerun `bash install.sh`.
Use the usual `./evidence status`, `./evidence collect` and
`./evidence export` commands. Do not delete the prior state to upgrade.
See [installation](INSTALL.md) and [bundle format](BUNDLE_FORMAT.md).

## Scope and limitations

No active bus access, telegram injection, automatic upload or semantic
decoding is introduced. V3 still needs independent contributor validation.
Bounded distributions may be incomplete, and temporal pairing does not
establish causality. Normal submission excludes raw context but retains
protocol observations and absolute timestamps. Review bundles before sharing.

This is a release candidate, not a claim of support for every installation.
