#!/bin/bash
# No network or credentials required.
set -eu
tool=$(cd "$(dirname "$0")/../.." && pwd)/scripts/design_transfer.rb
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
git init -qb main source
cd source
git config user.email test@example.invalid
git config user.name Test
echo initial > title
touch old
git add .
git commit -qm base
base=$(git rev-parse HEAD)
git switch -qc design
echo 'Édition' > title
printf '\000\001\377' > specimen
chmod +x title
git rm -q old
git add .
git commit -qm 'private metadata'
original=$(git rev-parse 'HEAD^{tree}')
tx() { ruby "$tool" "$@"; }
bad() { if tx "$@" >/dev/null 2>&1; then echo "Unexpected success $*"; exit 1; fi; }
file=$tmp/edition.txt
tx export "$base" "$file"
bad export "$base" "$file"
git clone -q --no-local --single-branch --branch main . ../destination
cd ../destination
git config user.email test@example.invalid
git config user.name Test
tx inspect "$file" > "$tmp/inspect"
grep -q 'Édition' "$tmp/inspect"
if grep -q 'private metadata' "$tmp/inspect"; then exit 1; fi
bad apply "$file"
git switch -qc delivery
head -n 5 "$file" > "$tmp/short"
bad apply "$tmp/short"
sed "3s/.*/$base/" "$file" > "$tmp/mismatch"
bad apply "$tmp/mismatch"
touch local
bad apply "$file"
rm local
test -z "$(git status --porcelain)"
tx apply "$file"
test "$(git write-tree)" = "$original"
git commit -qm imported
git switch -qc newer "$base"
touch new
git add new
git commit -qm newer
tx apply "$file"
test -f new && test ! -f old && test -x title && cmp specimen ../source/specimen
git commit -qm integrated
git switch -qc conflicting "$base"
echo other > title
git commit -qam conflict
bad apply "$file"
test -z "$(git status --porcelain)"
echo 'Transfer checks passed.'
