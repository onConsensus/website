# Lifting an embargo (15 December 2026, 14:00Z)

The post `coordination-disclosure-window` is sealed until `2026-12-15T14:00:00Z`. A build whose clock is at or
after that time renders its body. **Nothing lifts it on time unless a person starts that build.** The `deploy`
cron (`:07` and `:37`) is a fallback only: GitHub runs scheduled workflows on a best-effort basis, and in late
2026 this one fired 3 to 8 times a day, and not at all from 28 October to 6 December.

The owner runs the lift. An agent never dispatches a publishing deploy.

## Before the day

- The latest `deploy` run on `main` is green: `decide`, `build`, `verify`, `publish` and `postverify`.
- The Pages source is GitHub Actions. `deploy.yml` is then the only publisher.
- The sealed source was edited on 6 December by #47, so its digest no longer matches the seal. At the lift the
  "Embargo lifted" line will read **"⚠ seal broken"**. The correction entry explains the edit. That is the
  intended disclosure unless the editors decide otherwise before the day.

## On the day

1. **12:00Z to 15:00Z: nothing merges to `main`.** Bot commits included. A deploy started by a push before
   14:00Z can finish after the lift run and put the seal back until the next run.
2. **By 13:45Z:** check that the latest `deploy` run on `main` is green and nothing is queued:

   ```bash
   gh api "repos/onConsensus/website/actions/workflows/deploy.yml/runs?branch=main&per_page=5" --jq '.workflow_runs[] | [.id, .event, .status, .conclusion, .created_at] | @tsv'
   ```

3. **At 14:00Z or later (never before):** dispatch `deploy` on `main` with `publish` true, `fixture` empty
   and `rollback_run_id` empty. Use Actions → `deploy` → Run workflow, or:

   ```bash
   gh workflow run deploy.yml --ref main -f publish=true
   ```

4. **In the run:**
   - `build` logs `Building <sha> at 2026-12-15T14:..Z`;
   - `assert_embargo` and `verify` are ok;
   - `publish` succeeds;
   - `postverify` reports that the served manifest matches the artifact.
5. **Check the served page.** Hard-refresh `/feed/coordination-disclosure-window` to get past the CDN cache.
   The body and the "Embargo lifted" line must be shown. From a shell:

   ```bash
   curl -fsSL -H 'Cache-Control: no-cache' "https://onconsensus.com/feed/coordination-disclosure-window?lift=$(date +%s)" | grep -c 'class="article__body"'
   ```

   The command must print `1` or more. `0` means the page is still sealed.
6. **Check the other surfaces.**
   - The post is listed in `search.json`.
   - Its correction appears on `/corrections/` and in `/corrections/feed.xml`. Both hold correction notes
     until the lift.
7. **Record the run** on #127: link, attempt, and the output of steps 5 and 6.

## If something fails

- **A failed `build` or `verify`** publishes nothing. The sealed page stays up and nothing leaks. Read the
  log, fix or decide, and dispatch again (step 3).
- **A late lift** is the only consequence of a missed run. Do not try to speed it up by merging: dispatch
  again.
- **A run cancelled** by a newer deploy in the `pages-deploy` group is replaced by that newer run, which also
  builds at the current clock. Check that run instead.
