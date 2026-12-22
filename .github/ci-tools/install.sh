#!/usr/bin/env bash
# Install one locked set of Node tools and its Chromium for a workflow job (#284, P5).
#
#   bash .github/ci-tools/install.sh render   # renders the reader PDFs
#   bash .github/ci-tools/install.sh visual   # screenshots and their comparison
#
# The sets pin different Playwright versions on purpose: each release bundles
# its own Chromium, and the committed baselines were drawn by the visual one.
# `npm ci` installs exactly what the set's package-lock.json names, with
# checksums. Later steps find the tools through NODE_PATH. Nothing is written at
# the repository root, where Jekyll would publish a stray package.json.
set -euo pipefail

tools="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/${1:?usage: install.sh render|visual}"
npm ci --prefix "$tools" --no-audit --no-fund
"$tools/node_modules/.bin/playwright" install --with-deps chromium
if [ -n "${GITHUB_ENV:-}" ]; then
  echo "NODE_PATH=$tools/node_modules" >> "$GITHUB_ENV"
fi
