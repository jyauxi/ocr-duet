#!/usr/bin/env bash
# The one merge command of this repository: `scripts/merge.sh <branch>...`, or `--release-lanes`.
# Its rules are merge-gate.toml, run by the maintainer's shared merge engine `merge-gate`.
if [ "${1:-}" = --release-lanes ]; then exec merge-gate release-lanes; fi
exec merge-gate run "$@"
