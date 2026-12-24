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
3. `/opt/primeos/tenant_new.sh <name>.baza-boutique.com` makes the site with ERPNext, HR and PRIME OS (about 10 minutes). It runs `tenant_provision.py new-site`, the same code the Platform console uses. Its Administrator password is generated into `/opt/primeos/tenants/<site>.admin` (root-only), and `/opt/primeos/tenants/<site>.ready` records that the site was made by hand.
4. Company and owners: copy `apps/primeos/primeos/tenant_setup.py` into the backend container and run it with the tenant's details on standard input, from a root-only file that is deleted afterwards:
   `docker compose -f docker-compose.yml exec -T -w /home/frappe/frappe-bench/sites backend ../env/bin/python /tmp/tenant_setup.py <site> < tenant.json`
   with `{"company": "...", "abbr": "...", "owners": [{"email": "...", "first_name": "...", "password": "..."}]}`. Never put passwords in this repository or on a command line.
5. A release (`migrate`) must be run for every site: `bench --site <site> migrate`.
6. The site's name on its sign-in page is the company's, kept by step 4. To give a site with several companies its name, or to list companies on the sign-in page: `bench --site <site> execute primeos.prime_os.branding.set_business_name --kwargs "{'name': '...', 'login_companies': ['...']}"`.

### Platform console

The platform site (`platform.baza-boutique.com`) lists the businesses and takes requests for new ones. Its `site_config.json` has `primeos_platform: 1`, `primeos_tenant_domain` and `primeos_server_ip`.

The work is done by `infra/server/tenant_provision.py`, copied to `/opt/primeos/` with `tenant_new.sh` and `migrate_all.sh`, and run once a minute by `primeos-tenants.timer` (units in `infra/server/`, installed in `/etc/systemd/system/`). Its settings are in `/opt/primeos/platform.json`. It logs to the journal, which keeps its own size in check: `journalctl -u primeos-tenants` (add `-f` to follow, `--since "1 hour ago"` to narrow).

Installing it, as root: `mkdir -p /opt/primeos/tenants && chmod 700 /opt/primeos/tenants`; copy the three scripts to `/opt/primeos/` and the two units to `/etc/systemd/system/`; write `platform.json`; `systemctl daemon-reload && systemctl enable --now primeos-tenants.timer`. The folder holds the markers and each new site's Administrator password, so only root may read it.

- How the platform's site was made (2026-12-22): `tenant_new.sh platform.baza-boutique.com` before `platform.json` existed (the provisioner refuses to make its own platform's address), then `bench --site platform.baza-boutique.com set-config` for `primeos_platform 1`, `primeos_tenant_domain baza-boutique.com` and `primeos_server_ip`, its own entry in the Caddyfile (not tagged: it is not a business), `add_platform_admin`, then `platform.json` and `adopt` for each site that already ran.
- A person's password is set with `echo "<password>" | /opt/primeos/set_password.sh <site> <email>`: it is read from standard input, never a command line.
- The bench names its own web server's port (`webserver_port` in `common_site_config.json`, needed for PDFs), and Frappe adds that port to every address it builds (`…:8000/…`), which nobody outside can open. `restart_systemd_on_update: 1` in the same file stops that: `frappe.utils.get_url` then gives the public address as it is (QR codes, the picture of a shared link, Frappe's own emails). Set on the live server on 23 December 2026 with `bench set-config -g -p restart_systemd_on_update 1`; a new server needs it too. After a change to it, restart `backend`, `queue-long`, `queue-short` and `scheduler`.
- A build makes the server slow for a few minutes: it has 8 GB, and before it had swap the asset build pushed the load past 80 (2026-12-22: the sites did not answer for about five minutes, then recovered by themselves). 4 GB of swap was added that evening (`/swapfile`, in `/etc/fstab`, swappiness 10 in `/etc/sysctl.d/99-swap.conf`). Still release at a quiet hour where there is a choice.
- A new business still needs its DNS record (an A record to the server). The console waits for it and then goes live by itself.
- After a release run `/opt/primeos/migrate_all.sh`: it migrates the platform site and every business's site. Its last line is `MIGRATE_ALL_DONE FAILED=0 MIGRATED=<n>` only when every site it found was migrated; where the list of sites could not be read (the backend not up yet: it asks for a minute first) or no site was migrated, the last line is `MIGRATE_ALL_FAILED: …` and it exits 1. A release is not done until the first of those is seen. It waits for the provisioner's lock (`/opt/primeos/tenants/.lock`), so no site is being made while it runs. Restart the containers under the same lock: `flock /opt/primeos/tenants/.lock docker compose -f docker-compose.yml up -d`.
- The provisioner asks a site through `primeos.saas_platform.run_job` inside the backend container, with its payload on standard input. Nothing secret is on a command line or in `logs/bench.log`. By hand, from `/opt/primeos`:
  `echo '{"email": "..."}' | docker compose -f docker-compose.yml exec -T backend bash -c 'cd sites && ../env/bin/python -m primeos.saas_platform.run_job add_platform_admin <platform site>'`
  gives someone the console (it also makes the `Platform Admin` role, which exists only on the platform site); then set their password. `adopt` notes down a site that already runs: `{"site": "...", "business_name": "...", "company_name": "...", "abbr": "...", "owners": ["..."]}`.
- Markers in `/opt/primeos/tenants/`: `<site>.making` while a site is being made and `<site>.ready` once it is whole, each holding the request it was made for. The provisioner only ever clears away a site whose `.making` marker is its own request's, and only if the database's root says the site's own database has no company and no person in it; if that cannot be told, nothing is removed and the request stays failed with the reason. The folder is moved to `archived/sites`, not deleted. A site with no marker (made before the console) is never touched: note it down with `adopt`. `<site>.routed` says the web server has loaded the site's entry.
- Before a site is made, the address must be free: no folder, no database of the name Frappe gives a site at that path, no other site naming that database. An address refused with "a database for it is already on this server" was used by a site that was moved or removed without its database: deal with that database by hand (back it up, then drop it) before the address is asked for again.
- The web server: an entry the provisioner adds is tagged `# primeos <site>` on the line above it. An address the Caddyfile already serves without that tag belongs to something else on the server and is refused; do not ask for a name another application on this server uses. If Caddy will not load a new entry, the Caddyfile is put back as it was (backups are `Caddyfile.bak-<time>` beside it) and the business waits with the reason on its card.
- A Platform Admin can let anyone into any listed business (DECISIONS D11). Keep the platform site to platform admins only, give its admins long passwords, and read the console's History from time to time. Do not turn on two-factor sign-in (System Settings) until the app's sign-in page has a step for the code: until then nobody could sign in through it.
- A business is never deleted from the console. To remove one (done once, for the trial business): hold the provisioner's lock (`flock /opt/primeos/tenants/.lock`), take a backup, then `bench drop-site <site>` on the server (it asks for the database's root password on standard input; `--no-backup --force` only for a site with nothing in it), take its tagged entry out of the Caddyfile and reload Caddy, remove its DNS record, delete `/opt/primeos/tenants/<site>.ready` and `.making`, and withdraw or delete its `Tenant` record. The same steps free an address whose request was withdrawn after its site was made.
- **The owner's list of clients (Baza ERP, Platform Admin → Clients).** Off until the platform site's `site_config.json` has both `primeos_access_url` (`https://operation.baza-boutique.com`) and `primeos_access_key` (made in the ERP under Clients → Prime OS, shown once). The key belongs only on the platform's site. To put it there without it showing on a command line, open `sites/platform.baza-boutique.com/site_config.json` in the backend container with an editor. Release and migrate first (`Tenant` has a new field, `list_off`). Then every five minutes the platform asks about each business by its web address; one switched off there is suspended as if from the console, and comes back when it is switched on again (DECISIONS D35). **Before ticking "only clients on the list" in the ERP, put every business on the list there, Prime included: one that is not on it would be suspended.** To stop following the list, take either setting out; a business it had suspended is then brought back from the console.
- `platform.json` may also name `default_site` (the bench's default site, set again after a new site is made).

The platform's own site is `platform.baza-boutique.com` (made 2026-12-22, see Platform console). Tenants today: `primeos.baza-boutique.com` (Prime, the first tenant: the system as built, with its data and Prime's five owners; DECISIONS D6a), `bazarealty.baza-boutique.com` (Baza Realty Group, the second tenant, made 2026-12-22, empty; D6b) and `primeholdings.baza-boutique.com` (an empty site made 2026-12-22, no longer needed, kept until the owner says to remove it). After a release `after_build.sh` (in `infra/server/`) restarts the containers under the provisioner's lock and runs `migrate_all.sh` for every site, the platform's included; `full_release.sh` runs the build and then it, and the release is done when `after_build.log` ends `AFTER_EXIT=0`.

### Sample data and system checks

- Sample data for a business's site (DECISIONS D19), from `/opt/primeos`. Take a backup first; the site must have been migrated. Loading takes under a minute.
  `docker compose -f docker-compose.yml exec backend bench --site <site> execute primeos.demo.load --kwargs "{'confirm': '<site>'}"`
  Take it away again with `primeos.demo.remove` and the same `--kwargs`; see what is there with `primeos.demo.status`. If a person has changed a sample record, `remove` stops and names it: add `'discard_edits': 1` to drop those too.
- System checks (DECISIONS D20) are run by `tenant_provision.py`: copy the new one to `/opt/primeos/` with a release that has them. By hand, printing the result and keeping nothing:
  `echo '{}' | docker compose -f docker-compose.yml exec -T backend bash -c 'cd sites && ../env/bin/python -m primeos.saas_platform.run_job system_check <site>'`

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

## Accounts department

Switch it on for one site: `bench --site <site> set-config primeos_accounts 1`, then `bench --site <site>
clear-cache`. Off again: set it to 0. Then the owner gives people access in Admin Panel > Access > Accounts
department.
