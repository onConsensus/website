#!/usr/bin/env bash
# Read-only settings audit for the research desk (B6, #127).
#
# Prints one JSON document describing the repository settings that the
# release and publication plans depend on. Every call is an HTTP GET; the
# script never changes a setting. Run it as a repository administrator:
#
#   scripts/audit_release_settings.sh [owner/repo] > audit.json
#
# A section the token cannot read is printed as {"unavailable": "..."} and
# the script exits 1, so a partial audit cannot pass as a complete one.
# The output holds logins and settings, never secret values; read it before
# posting it on #127.
set -euo pipefail

repo="${1:-${GITHUB_REPOSITORY:-onConsensus/website}}"
if ! [[ "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]; then
  echo "usage: $0 [owner/repo]" >&2
  exit 2
fi
command -v gh >/dev/null || { echo "audit_release_settings: gh is required" >&2; exit 2; }
command -v jq >/dev/null || { echo "audit_release_settings: jq is required" >&2; exit 2; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
unavailable=()

# get NAME PATH [ABSENT_MESSAGE]
# Writes the response to $work/NAME.json. A 404 whose message equals
# ABSENT_MESSAGE means the setting does not exist, which is an answer.
get() {
  local name="$1" path="$2" absent="${3:-}" body status
  if body="$(gh api -X GET -H 'X-GitHub-Api-Version: 2022-11-28' "$path" 2>"$work/$name.err")"; then
    printf '%s' "$body" >"$work/$name.json"
    return 0
  fi
  status="$(jq -r '.message // empty' <<<"$body" 2>/dev/null || true)"
  if [[ -n "$absent" && "$status" == "$absent" ]]; then
    jq -n --arg m "$status" '{absent: $m}' >"$work/$name.json"
    return 0
  fi
  [[ -n "$status" ]] || status="$(head -n 1 "$work/$name.err")"
  jq -n --arg m "${status:-request failed}" --arg p "$path" '{unavailable: $m, path: $p}' >"$work/$name.json"
  unavailable+=("$name")
  return 1
}

# get_pages NAME PATH: concatenate pages of a list endpoint into one array.
get_pages() {
  local name="$1" path="$2" page=1 separator='?'
  [[ "$path" == *\?* ]] && separator='&'
  echo '[]' >"$work/$name.json"
  while :; do
    get "$name.page" "${path}${separator}per_page=100&page=${page}" || { cp "$work/$name.page.json" "$work/$name.json"; unavailable+=("$name"); return 1; }
    [[ "$(jq 'length' "$work/$name.page.json")" -gt 0 ]] || return 0
    jq -s '.[0] + .[1]' "$work/$name.json" "$work/$name.page.json" >"$work/$name.next" && mv "$work/$name.next" "$work/$name.json"
    page=$((page + 1))
  done
}

r="repos/$repo"

# Environments, their protection rules, reviewers and admin bypass, and the
# deployment branch policies of each.
if get environments "$r/environments"; then
  jq '[.environments[] | {name, can_admins_bypass, deployment_branch_policy,
       protection_rules: [.protection_rules[] | {type, wait_timer, prevent_self_review,
         reviewers: [(.reviewers // [])[] | {type, login: (.reviewer.login // .reviewer.slug)}]}]}]' \
    "$work/environments.json" >"$work/environments.out"
  index=0
  while IFS= read -r encoded; do
    index=$((index + 1))
    # A blocked policy read makes the whole environments section incomplete.
    get "policy-$index" "$r/environments/$encoded/deployment-branch-policies" || unavailable+=(environments)
    jq --argjson i "$((index - 1))" --slurpfile p "$work/policy-$index.json" \
      '.[$i] += {branch_policies: ($p[0].branch_policies // $p[0])}' \
      "$work/environments.out" >"$work/environments.next" && mv "$work/environments.next" "$work/environments.out"
  done < <(jq -r '.environments[].name | @uri' "$work/environments.json")
  mv "$work/environments.out" "$work/environments.json"
fi

# Pages: build type, source and custom domain.
if get pages "$r/pages" "Not Found"; then
  jq 'if .absent then . else {build_type, source, cname, https_enforced, status, html_url} end' \
    "$work/pages.json" >"$work/pages.next" && mv "$work/pages.next" "$work/pages.json"
fi

# Branch protection, rules in force and rulesets (branch and tag targets).
get branch_protection "$r/branches/main/protection" "Branch not protected" || true
get rules_main "$r/rules/branches/main" || true
if get_pages rulesets "$r/rulesets?includes_parents=true"; then
  ids=$(jq -r '.[].id' "$work/rulesets.json")
  echo '[]' >"$work/rulesets.detail"
  for id in $ids; do
    if get "ruleset-$id" "$r/rulesets/$id"; then
      jq -s '.[0] + [.[1] | {id, name, target, enforcement, source_type, source, conditions, rules, bypass_actors, current_user_can_bypass}]' \
        "$work/rulesets.detail" "$work/ruleset-$id.json" >"$work/rulesets.next" && mv "$work/rulesets.next" "$work/rulesets.detail"
    else
      jq -s '.[0] + [.[1]]' "$work/rulesets.detail" "$work/ruleset-$id.json" >"$work/rulesets.next" && mv "$work/rulesets.next" "$work/rulesets.detail"
    fi
  done
  mv "$work/rulesets.detail" "$work/rulesets.json"
fi

# Releases: whether immutable releases are enabled, and by whom.
get immutable_releases "$r/immutable-releases" || true

# Actions: allowed actions, default token permissions, whether Actions may
# approve pull requests, and artifact and log retention.
get actions_permissions "$r/actions/permissions" || true
get workflow_permissions "$r/actions/permissions/workflow" || true
get retention "$r/actions/permissions/artifact-and-log-retention" || true

# People with admin, maintain or write access.
if get_pages collaborators "$r/collaborators?affiliation=all"; then
  jq '[.[] | select(.role_name == "admin" or .role_name == "maintain" or .role_name == "write")
       | {login, role_name, type}] | sort_by(.role_name, .login)' \
    "$work/collaborators.json" >"$work/collaborators.next" && mv "$work/collaborators.next" "$work/collaborators.json"
fi

sections=(environments pages branch_protection rules_main rulesets immutable_releases actions_permissions workflow_permissions retention collaborators)
mapfile -t missing < <(printf '%s\n' "${unavailable[@]+"${unavailable[@]}"}" | grep -E "^($(IFS='|'; echo "${sections[*]}"))$" | sort -u || true)
args=()
for section in "${sections[@]}"; do
  args+=(--slurpfile "$section" "$work/$section.json")
done
jq -n "${args[@]}" \
  --arg repo "$repo" --arg at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --arg viewer "$(gh api -X GET user --jq .login 2>/dev/null || echo unknown)" \
  --argjson missing "$(printf '%s\n' "${missing[@]+"${missing[@]}"}" | jq -R . | jq -s 'map(select(length > 0))')" \
  '{schema_version: 1, repository: $repo, audited_at: $at, audited_by: $viewer,
    complete: ($missing | length == 0), unavailable_sections: $missing,
    environments: $environments[0], pages: $pages[0],
    branch_protection_main: $branch_protection[0], rules_in_force_on_main: $rules_main[0],
    rulesets: $rulesets[0], immutable_releases: $immutable_releases[0],
    actions_permissions: $actions_permissions[0], workflow_permissions: $workflow_permissions[0],
    artifact_and_log_retention: $retention[0], write_or_higher_collaborators: $collaborators[0]}'

if ((${#missing[@]})); then
  echo "audit_release_settings: incomplete; unavailable: ${missing[*]}" >&2
  exit 1
fi
