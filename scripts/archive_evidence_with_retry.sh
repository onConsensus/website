#!/usr/bin/env bash
# Archive a verified run on the tip of a branch and push it, archiving again
# from scratch if the branch moved.
#
# The archive job used to archive once, commit, and on a rejected push run
# `git pull --rebase` and push again. The archiver links a study to a package
# in the index only when the study's inputs in the working tree match the
# receipt. A rebase replays the finished commit onto the new tip without
# repeating that check: a study file and the index are different files, so the
# rebase is clean, and the index could name a package whose inputs differ from
# the files now on the branch.
#
# Nothing is rebased or merged here. Each attempt checks out the latest tip,
# runs the archiver on that tree and pushes one new commit. When the tip no
# longer matches the receipt, the package is still preserved and the index
# keeps its earlier link.
#
# Each attempt refuses to commit when
#   - the working tree is not exactly the fetched tip before archiving;
#   - the archiver fails (for example a package for this commit already
#     exists with different scientific content): no retry;
#   - anything outside methodology/evidence/ and _data/experiment_evidence.json
#     changed;
#   - an existing file under methodology/evidence/ was modified or deleted:
#     packages are add-only.
#
# The results directory must be outside the checkout or ignored by it, so the
# checkout of a new tip leaves it alone.
#
# Usage: bash scripts/archive_evidence_with_retry.sh <results-dir> [branch]
#   branch defaults to main. Set PUSH_ATTEMPTS to override the default of 4
#   attempts, and PUSH_BACKOFF to override the 5-second back-off unit.
set -euo pipefail

# The whole body is one function, called on the last line: bash has then read
# all of this file before the first checkout can replace it.
main() {
  local results="${1:?usage: archive_evidence_with_retry.sh <results-dir> [branch]}"
  local branch="${2:-main}"
  local attempts="${PUSH_ATTEMPTS:-4}"
  local backoff="${PUSH_BACKOFF:-5}"
  local attempt entry path

  case "$attempts" in
    '' | *[!0-9]* | 0)
      echo "::error::archive_evidence_with_retry: PUSH_ATTEMPTS must be a positive integer" >&2
      return 1
      ;;
  esac
  results="$(cd "$results" && pwd)"

  for attempt in $(seq 1 "$attempts"); do
    git fetch --quiet origin "refs/heads/$branch"
    git checkout --quiet --detach FETCH_HEAD
    git clean -fdq -- methodology/evidence _data/experiment_evidence.json
    if [ -n "$(git status --porcelain)" ]; then
      echo "::error::archive_evidence_with_retry: the working tree differs from origin/$branch before archiving" >&2
      git status --short >&2
      return 1
    fi

    # Every check runs again on this tree: the cited input digests, the
    # immutable-package comparison, the deduplication and the index link.
    python3 -B scripts/archive_experiment_evidence.py --skip-identical "$results"

    git add methodology/evidence/ _data/experiment_evidence.json
    while IFS= read -r -d '' entry; do
      path="${entry:3}"
      case "$path" in
        methodology/evidence/* | _data/experiment_evidence.json) ;;
        *)
          echo "::error::archive_evidence_with_retry: the archiver changed a path it may not write" >&2
          git status --short >&2
          return 1
          ;;
      esac
    done < <(git status --porcelain --no-renames -z)
    if [ -n "$(git diff --cached --name-only --no-renames --diff-filter=a -- methodology/evidence/)" ]; then
      echo "::error::archive_evidence_with_retry: an existing evidence package would change; packages are add-only" >&2
      git diff --cached --name-status --no-renames --diff-filter=a -- methodology/evidence/ >&2
      return 1
    fi
    if git diff --cached --quiet; then
      echo "[archive_evidence_with_retry] nothing to archive on $branch"
      return 0
    fi

    git commit --quiet -m 'research: archive verified experiment evidence'
    if git push origin "HEAD:refs/heads/$branch"; then
      return 0
    fi
    if [ "$attempt" -eq "$attempts" ]; then
      break
    fi
    echo "[archive_evidence_with_retry] push to $branch rejected (attempt $attempt/$attempts); archiving again on the new tip"
    sleep $((attempt * backoff))
  done

  echo "::error::archive_evidence_with_retry: could not push to $branch after $attempts attempts" >&2
  return 1
}

main "$@"; exit $?
