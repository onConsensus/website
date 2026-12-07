#!/usr/bin/env bash
# Push the bot commit at HEAD, rebasing and retrying if the branch moved.
#
# Several workflows commit generated files straight to `main`: broadsheet,
# audio, list-bundles, timestamps and experiments. A plain `git push` fails
# with "rejected (fetch first)" whenever another of them, or a person, pushed
# while this run was building. broadsheet #5 lost its December PDF that way
# to an evidence-bot commit 30 seconds into the run.
#
# Each bot commits only its own generated paths, so rebasing onto whatever
# landed meanwhile is safe. A genuine conflict, where two writers touched the
# same file, stops the rebase and fails the step. That is deliberate: it
# needs a person, not an automatic resolution.
#
# Usage: bash scripts/push_with_retry.sh [branch]
#   branch defaults to the checked-out branch. Set PUSH_ATTEMPTS to override
#   the default of 4 pushes.
set -euo pipefail

branch="${1:-$(git rev-parse --abbrev-ref HEAD)}"
if [ "$branch" = "HEAD" ]; then
  echo "::error::push_with_retry: detached HEAD; pass the target branch explicitly" >&2
  exit 1
fi
attempts="${PUSH_ATTEMPTS:-4}"

for attempt in $(seq 1 "$attempts"); do
  if git push origin "HEAD:refs/heads/$branch"; then
    exit 0
  fi
  if [ "$attempt" -eq "$attempts" ]; then
    break
  fi
  echo "[push_with_retry] push to $branch rejected (attempt $attempt/$attempts); rebasing onto origin/$branch"
  sleep $((attempt * 5))
  git pull --rebase origin "$branch"
done

echo "::error::push_with_retry: could not push to $branch after $attempts attempts" >&2
exit 1
