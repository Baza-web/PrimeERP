# PRIME OS — Deployment runbook

Live site: **https://primeos.baza-boutique.com** (the app is at `/prime-os`).

## Where it runs

- **Server:** the group's Hostinger VPS (KVM 2, Ubuntu 22.04). The server also runs other sites (the trading app and others). PRIME OS does not touch them.
- **DNS:** an `A` record `primeos` → the VPS address, in the `baza-boutique.com` zone at Hostinger.
- **Web front:** Caddy, which is already the server's web front, holds this block in `/etc/caddy/Caddyfile`. Caddy obtains and renews the HTTPS certificate itself.

  ```
  primeos.baza-boutique.com {
      reverse_proxy 127.0.0.1:8070
  }
  ```

- **Application:** Docker Compose project `primeos` in `/opt/primeos`, using the official `frappe_docker` layout:
  - containers: backend, frontend (nginx), websocket, two queue workers, scheduler, MariaDB 10.6, two Redis;
  - the frontend listens on `127.0.0.1:8070` only;
  - data lives in Docker volumes (`primeos_sites`, `primeos_db-data`, `primeos_redis-queue-data`).
- **Image:** `primeos/app:latest`, built on the server from `frappe_docker/images/layered/Containerfile`. It contains Frappe 15, ERPNext 15, HRMS 15 and PRIME OS.
- **Secrets:** the database password is in `/opt/primeos/primeos.env` and the generated `docker-compose.yml`. Both are root-only and are not in this repository.

## Files on the server (`/opt/primeos`)

| Path | What |
|---|---|
| `PrimeERP/` | Shallow clone of this repository (branch `claude/kind-mendel-ti1j3e`). |
| `frontend.tar.gz` | The built PRIME OS frontend (`primeos/public/frontend`, `primeos/www/prime-os.html`). These files are build output, not kept in git. |
| `release.sh` | Puts the code from `PrimeERP/` plus `frontend.tar.gz` into the local git repository that the image build reads. |
| `gitsrv/primeos` | That local repository, served to the build by `git daemon` on 127.0.0.1 (systemd unit `primeos-gitd`). |
| `apps.json` | Apps for the image: ERPNext and HRMS (`version-15`), and PRIME OS from the local repository. |
| `build.sh` | Builds `primeos/app:latest`. The log is `build.log` and its last line is `EXIT=<code>`. |
| `docker-compose.yml` | The frozen Compose file. |

## Releasing a new version

1. Push the code to the branch. Build the frontend locally (`npx vite build` in `apps/primeos/frontend`). Pack `primeos/public/frontend` and `primeos/www/prime-os.html` into `frontend.tar.gz`, then copy it to `/opt/primeos/`.
2. Run `/opt/primeos/release.sh`. If `primeos-gitd` is not running, start it with `systemd-run --unit=primeos-gitd /usr/bin/git daemon --reuseaddr --listen=127.0.0.1 --port=9418 --base-path=/opt/primeos/gitsrv --export-all /opt/primeos/gitsrv`.
3. Run `systemd-run --unit=primeos-build /opt/primeos/build.sh`. The build takes about 15 minutes; wait for `EXIT=0` at the end of `build.log`.
4. Run `cd /opt/primeos && docker compose -f docker-compose.yml up -d`, then `docker compose -f docker-compose.yml exec backend bench --site primeos.baza-boutique.com migrate`. Run `migrate` for each tenant site as well (see Tenants).

## Tenants (one site per business)

Each business has its own site on the same server and image: its own database, files and logins. The frontend container routes by the address asked for (`FRAPPE_SITE_NAME_HEADER: $$host` in `docker-compose.yml`; the single-site file is kept as `docker-compose.yml.bak-singlesite`).

To add a tenant `<name>`:

1. DNS: an A record `<name>.baza-boutique.com` to the server.
2. Caddy: a block for `<name>.baza-boutique.com` in `/etc/caddy/Caddyfile`, the same as the `primeos` block, then `systemctl reload caddy`.
3. `/opt/primeos/tenant_new.sh <name>.baza-boutique.com` makes the site with ERPNext, HR and PRIME OS (about 10 minutes). Its Administrator password is generated into `/opt/primeos/tenants/<site>.admin` (root-only).
4. Company and owners: copy `apps/primeos/primeos/tenant_setup.py` into the backend container and run it with the tenant's details on standard input, from a root-only file that is deleted afterwards:
   `docker compose -f docker-compose.yml exec -T -w /home/frappe/frappe-bench/sites backend ../env/bin/python /tmp/tenant_setup.py <site> < tenant.json`
   with `{"company": "...", "abbr": "...", "owners": [{"email": "...", "first_name": "...", "password": "..."}]}`. Never put passwords in this repository or on a command line.
5. A release (`migrate`) must be run for every site: `bench --site <site> migrate`.

Tenants today: `primeos.baza-boutique.com` (the demonstration site) and `primeholdings.baza-boutique.com` (Prime Holdings, 2026-12-22).

## Backups and restore

- To take a backup: `docker compose -f docker-compose.yml exec backend bench --site primeos.baza-boutique.com backup --with-files`. The files are written to `sites/primeos.baza-boutique.com/private/backups/` inside the `primeos_sites` volume.
- To restore: copy the backup files into the backend container, then run `bench --site primeos.baza-boutique.com restore <database.sql.gz> --with-public-files <files.tar> --with-private-files <private-files.tar>` and `bench --site primeos.baza-boutique.com migrate`.
- The daily development backup to Google Drive is separate. It covers the development site and the code.

## First deployment (2026-12-22)

The site was restored from a copy of the development site so the screens match. It was moved through the user's Google Drive and checked by SHA-256. After the restore:

- the Administrator password was replaced;
- the screenshot test account was disabled;
- the scheduler was switched on;
- the site was migrated on the server.

See `DECISIONS.md` D1–D4.
