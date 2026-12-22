#!/bin/bash
# After the image is built: put it into service, then bring every site up to the new version.
# The containers are restarted under the provisioner's lock, so no site is being made meanwhile.
# The last line is AFTER_EXIT=0 only when the containers came up and every site was migrated
# (see migrate_all.sh); anything else ends AFTER_EXIT=<not 0> and the script fails.
set -o pipefail
cd /opt/primeos || { echo "AFTER_EXIT=1"; exit 1; }
mkdir -p tenants
if ! flock -w 7200 tenants/.lock docker compose -f docker-compose.yml up -d 2>&1 | tail -3; then
  echo "The containers did not come up (or the provisioner held its lock for two hours). No site was migrated."
  echo "AFTER_EXIT=1"
  exit 1
fi
sleep 20
./migrate_all.sh
rc=$?
echo "AFTER_EXIT=$rc"
exit $rc
