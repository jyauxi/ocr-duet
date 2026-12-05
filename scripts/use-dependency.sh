#!/bin/bash
# use-dependency.sh — point Package.swift at one of the three mlx-swift-lm sources.
#
#   scripts/use-dependency.sh              # show which one is in use
#   scripts/use-dependency.sh fork         # github.com/jyauxi/mlx-swift-lm at PR_REVISION
#   scripts/use-dependency.sh local [path] # a checkout on this machine (default ../mlx-swift-lm)
#   scripts/use-dependency.sh upstream     # github.com/ml-explore/mlx-swift-lm, main
#
# fork is what a reviewer gets and what the gate should normally run against. It pins an
# exact revision, not the branch, so `swift package update` cannot move the port out from
# under the gate while PR 473 is under review; bump PR_REVISION deliberately when the
# branch advances. local and upstream track a branch, because they are for iterating.
# local reads the checkout's COMMITTED state, not its working tree — to iterate on
# an uncommitted fix, use `swift package edit mlx-swift-lm --path ../mlx-swift-lm`
# instead (and `swift package unedit mlx-swift-lm` to undo).
# upstream does not compile until PR 473 merges: main has neither OCR model.
set -u
cd "$(dirname "$0")/.."

PR_BRANCH="feature/deepseek-unlimited-ocr"
# Head of PR_BRANCH on the fork, and what the committed Package.resolved holds.
PR_REVISION="9931c804eb08fd006b13b3e6cd7bc76c85be9800"
FORK_URL="https://github.com/jyauxi/mlx-swift-lm"
UPSTREAM_URL="https://github.com/ml-explore/mlx-swift-lm"

current() {
    /usr/bin/grep -A2 'url: "[^"]*mlx-swift-lm"' Package.swift |
        /usr/bin/grep -E 'url:|branch:|revision:'
}

if [ "$#" -eq 0 ]; then
    echo "[dep] current:"
    current
    exit 0
fi

case "$1" in
    fork)
        url="$FORK_URL"
        pin="revision: \"$PR_REVISION\""
        ;;
    local)
        path="${2:-../mlx-swift-lm}"
        abs=$(cd "$path" 2>/dev/null && pwd) || {
            echo "[dep] no checkout at $path" >&2
            exit 1
        }
        url="file://$abs"
        pin="branch: \"$PR_BRANCH\""
        ;;
    upstream)
        url="$UPSTREAM_URL"
        pin="branch: \"main\""
        echo "[dep] WARNING: upstream main has neither DeepSeek-OCR nor Unlimited-OCR." >&2
        echo "[dep] OCRCore will not compile against it until PR 473 merges." >&2
        ;;
    *)
        echo "usage: $0 [fork | local [path] | upstream]" >&2
        exit 2
        ;;
esac

before=$(current)
# '#' as the s/// delimiter, not '|', so the branch|revision alternation is unambiguous.
sed -i '' -E \
    -e "s#url: \"[^\"]*mlx-swift-lm\",#url: \"$url\",#" \
    -e "s#(branch|revision): \"[^\"]*\"\\),#$pin),#" \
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
