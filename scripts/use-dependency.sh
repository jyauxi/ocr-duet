#!/bin/bash
# use-dependency.sh — point Package.swift at one of the three mlx-swift-lm sources.
#
#   scripts/use-dependency.sh              # show which one is in use
#   scripts/use-dependency.sh fork         # github.com/jyauxi/mlx-swift-lm, PR-473 branch
#   scripts/use-dependency.sh local [path] # a checkout on this machine (default ../mlx-swift-lm)
#   scripts/use-dependency.sh upstream     # github.com/ml-explore/mlx-swift-lm, main
#
# fork is what a reviewer gets and what the gate should normally run against.
# local reads the checkout's COMMITTED state, not its working tree — to iterate on
# an uncommitted fix, use `swift package edit mlx-swift-lm --path ../mlx-swift-lm`
# instead (and `swift package unedit mlx-swift-lm` to undo).
# upstream does not compile until PR 473 merges: main has neither OCR model.
set -u
cd "$(dirname "$0")/.."

PR_BRANCH="feature/deepseek-unlimited-ocr"
FORK_URL="https://github.com/jyauxi/mlx-swift-lm"
UPSTREAM_URL="https://github.com/ml-explore/mlx-swift-lm"

current() {
    /usr/bin/grep -A2 'url: "[^"]*mlx-swift-lm"' Package.swift | /usr/bin/grep -E 'url:|branch:'
}

if [ "$#" -eq 0 ]; then
    echo "[dep] current:"
    current
    exit 0
fi

case "$1" in
    fork)
        url="$FORK_URL"
        branch="$PR_BRANCH"
        ;;
    local)
        path="${2:-../mlx-swift-lm}"
        abs=$(cd "$path" 2>/dev/null && pwd) || {
            echo "[dep] no checkout at $path" >&2
            exit 1
        }
        url="file://$abs"
        branch="$PR_BRANCH"
        ;;
    upstream)
        url="$UPSTREAM_URL"
        branch="main"
        echo "[dep] WARNING: upstream main has neither DeepSeek-OCR nor Unlimited-OCR." >&2
        echo "[dep] OCRCore will not compile against it until PR 473 merges." >&2
        ;;
    *)
        echo "usage: $0 [fork | local [path] | upstream]" >&2
        exit 2
        ;;
esac

before=$(current)
sed -i '' -E \
    -e "s|url: \"[^\"]*mlx-swift-lm\",|url: \"$url\",|" \
    -e "s|branch: \"[^\"]*\"\\),|branch: \"$branch\"),|" \
    Package.swift

if ! swift package dump-package > /dev/null; then
    echo "[dep] Package.swift no longer parses — restoring" >&2
    git checkout -- Package.swift
    exit 1
fi

echo "[dep] was:"
echo "$before"
echo "[dep] now:"
current

echo "[dep] resolving…"
if swift package update mlx-swift-lm; then
    /usr/bin/grep -A6 '"identity" : "mlx-swift-lm"' Package.resolved
    echo "[dep] run ./scripts/gate.sh before trusting this." >&2
else
    echo "[dep] resolve FAILED — Package.swift is switched, the graph is not." >&2
    exit 1
fi
