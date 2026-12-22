#!/usr/bin/env bash
# The public website (website/ in the repository) goes live from the branch, without a release of
# the app: every few minutes this looks for a new commit, runs the site's own check on it, and
# only then swaps the folder the web server reads. A page that fails the check stays unpublished
# and the last good one stays up. Run by realtyos-site.timer.
set -euo pipefail
REPO="${SITE_REPO:-https://github.com/Baza-web/PrimeERP}"
BRANCH="${SITE_BRANCH:-claude/kind-mendel-ti1j3e}"
SRC="${SITE_SRC:-/opt/realtyos-site/src}"
OUT="${SITE_OUT:-/srv/realtyos}"

mkdir -p "$OUT/releases"
if [ ! -d "$SRC/.git" ]; then
	mkdir -p "$(dirname "$SRC")"
	git clone -q --depth 1 --filter=blob:none --sparse -b "$BRANCH" "$REPO" "$SRC"
	git -C "$SRC" sparse-checkout set website
fi
cd "$SRC"
git fetch -q --depth 1 origin "$BRANCH"
git reset -q --hard FETCH_HEAD
tree="$(git rev-parse HEAD:website | cut -c1-12)"
[ "$(readlink "$OUT/current" 2>/dev/null || true)" = "releases/$tree" ] && exit 0

python3 -I website/check.py || { echo "website $tree was not published"; exit 1; }
rm -rf "$OUT/releases/$tree.new"
cp -r website/public "$OUT/releases/$tree.new"
chmod -R a+rX "$OUT/releases/$tree.new"
rm -rf "${OUT:?}/releases/$tree"
mv "$OUT/releases/$tree.new" "$OUT/releases/$tree"
ln -sfn "releases/$tree" "$OUT/next" && mv -T "$OUT/next" "$OUT/current"
echo "website $tree is live"
# keep the last five, to go back to by hand
cd "$OUT/releases" && ls -1t | tail -n +6 | while read -r old; do rm -rf -- "./$old"; done
