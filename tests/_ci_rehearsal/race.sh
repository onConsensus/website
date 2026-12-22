#!/usr/bin/env bash
# Git hook for the archive rehearsal (#280): land one competing commit on the scratch branch, once.
# As post-commit the push is behind the tip; as pre-push the tip moves while the push is being sent.
set -euo pipefail
done_file="$RUNNER_TEMP/raced"
[ -e "$done_file" ] && exit 0
touch "$done_file"
tip=$(git ls-remote origin "refs/heads/$TARGET" | cut -f1)
export GIT_INDEX_FILE="$RUNNER_TEMP/race.index"
git read-tree "$tip"
blob=$( { git show "$tip:$COMPETING"; printf '\n%s\n' "$APPEND"; } | git hash-object -w --stdin)
git update-index --cacheinfo "100644,$blob,$COMPETING"
commit=$(git commit-tree -p "$tip" -m "rehearsal: competing edit of $COMPETING" "$(git write-tree)")
git push --quiet --no-verify origin "$commit:refs/heads/$TARGET"
echo "[race] $COMPETING changed on $TARGET at $commit"
