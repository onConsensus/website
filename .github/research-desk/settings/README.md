# Settings baseline for the research desk

`scripts/audit_release_settings.sh` prints, as one JSON document, the
repository settings that the release and publication plans (#125, #127)
rely on. It makes HTTP GET calls only and changes nothing. Every later
settings decision cites its output (#123, owner decision 3).

## Run it (administrator)

Needs `gh`, signed in as a repository administrator, and `jq`.

```bash
scripts/audit_release_settings.sh onConsensus/website > audit.json
```

It takes a few seconds. Read the output before posting it: it holds logins
and settings, no secret values. Post it on #127 before any setting changes,
and again after each change.

## What it reports

| Field | Endpoint (GET) |
|---|---|
| `environments` with protection rules, reviewers, `can_admins_bypass` and `branch_policies` | `repos/{repo}/environments`, `…/environments/{name}/deployment-branch-policies` |
| `pages`: `build_type`, source, custom domain | `repos/{repo}/pages` |
| `branch_protection_main` | `repos/{repo}/branches/main/protection` |
| `rules_in_force_on_main` | `repos/{repo}/rules/branches/main` |
| `rulesets`, branch and tag targets, with bypass actors | `repos/{repo}/rulesets`, `…/rulesets/{id}` |
| `immutable_releases` | `repos/{repo}/immutable-releases` |
| `actions_permissions` | `repos/{repo}/actions/permissions` |
| `workflow_permissions`: default token access, whether Actions may approve pull requests | `repos/{repo}/actions/permissions/workflow` |
| `artifact_and_log_retention` | `repos/{repo}/actions/permissions/artifact-and-log-retention` |
| `write_or_higher_collaborators` (admin, maintain, write) | `repos/{repo}/collaborators` |

A missing Pages site or an unprotected `main` is recorded as
`{"absent": "..."}`, which is an answer. The retention endpoint has not
yet been confirmed against a live administrator run; if it is wrong, the
section reads `unavailable` and the path is corrected here.

## Incomplete audits fail

A section the token cannot read prints `{"unavailable": "<message>",
"path": "..."}`, `complete` is `false`, `unavailable_sections` names it, and
the script exits 1. A run with a token that is not an administrator's
therefore cannot pass as a complete baseline.

## Done when

#127 holds a complete baseline (`"complete": true`) dated before any
setting changes.
