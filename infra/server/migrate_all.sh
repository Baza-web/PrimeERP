#!/bin/bash
# After a release: bring every site (the platform's and each business's) up to the new version.
# It takes the provisioner's lock, so no site is being made or changed while it runs, and it
# leaves alone a site that was left half made (the provisioner clears that away itself).
# The last line is MIGRATE_ALL_DONE FAILED=0 only when every site it found was migrated; where
# the list of sites could not be read, or is empty, it says so and fails.
cd /opt/primeos || { echo "MIGRATE_ALL_FAILED: /opt/primeos is not there"; exit 1; }
mkdir -p tenants
exec 9>tenants/.lock
flock -w 7200 9 || { echo "MIGRATE_ALL_FAILED: the provisioner did not finish in two hours"; exit 1; }
DC="docker compose -f docker-compose.yml"
# the backend takes a moment to answer after `up -d`: ask a few times before giving up
SITES=""
for TRY in 1 2 3 4 5 6; do
  if LIST=$($DC exec -T backend bash -c 'ls sites/*/site_config.json'); then
    SITES=$(echo "$LIST" | cut -d/ -f2)
    break
  fi
  sleep 10
done
if [ -z "$SITES" ]; then
  echo "MIGRATE_ALL_FAILED: could not read the list of sites (is the backend running?). Nothing was migrated."
  exit 1
fi
FAILED=0
DONE=0
for SITE in $SITES; do
  if [ -e "tenants/$SITE.making" ]; then
    echo "== $SITE: half made, left alone"
    continue
  fi
  echo "== $SITE"
  if $DC exec -T backend bench --site "$SITE" migrate; then DONE=$((DONE + 1)); else FAILED=1; fi
done
if [ "$DONE" -eq 0 ]; then
  echo "MIGRATE_ALL_FAILED: no site was migrated."
  exit 1
fi
echo "MIGRATE_ALL_DONE FAILED=$FAILED MIGRATED=$DONE"
exit $FAILED
