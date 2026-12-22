#!/bin/bash
# Make a new, separate PRIME OS site (its own database) for one business. Usage: tenant_new.sh <site>
# Run again after it was cut off, it clears its own half-made site and makes it again. A site
# that is already there and was not made by this tool (no marker in /opt/primeos/tenants) is
# refused and left exactly as it is; so is an address whose database is already on the server.
#
# The work is done by tenant_provision.py, the same code the Platform console uses: it waits for
# a run in progress, hands the passwords over on standard input (never on a command line), and
# leaves /opt/primeos/tenants/<site>.ready behind to say the site was made whole, by hand.
# The site's Administrator password is in /opt/primeos/tenants/<site>.admin (root only).
set -e
SITE="$1"; [ -n "$SITE" ] || { echo "usage: tenant_new.sh <site>"; exit 2; }
exec python3 /opt/primeos/tenant_provision.py new-site "$SITE"
