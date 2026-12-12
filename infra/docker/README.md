# PRIME OS — local Frappe/ERPNext development stack

Brings up MariaDB, Redis (cache + queue) and a `frappe/bench` dev container, following the official pattern from [`frappe/frappe_docker`](https://github.com/frappe/frappe_docker) `docs/05-development`, adapted so the bench lives under this repo's (gitignored) `development/` directory and the custom `primeos` app lives under the repo's tracked `apps/primeos`.

## Start the stack

```sh
cd infra/docker
docker compose -f docker-compose.dev.yml up -d
```

This starts `mariadb`, `redis-cache`, `redis-queue`, and `frappe` (the bench container, idling on `sleep infinity`, repo root mounted at `/workspace`).

## One-time bench setup (already done once; kept here for reference / rebuilding)

Run inside the `frappe` container (`docker exec -it docker-frappe-1 bash`, cwd `/workspace/development`):

```sh
# TLS: this sandbox's network policy intercepts HTTPS with its own CA.
# Install it into the container's trust store once per fresh container:
docker cp /root/.ccr/ca-bundle.crt docker-frappe-1:/tmp/ccr-ca-bundle.crt
docker exec docker-frappe-1 sudo cp /tmp/ccr-ca-bundle.crt /usr/local/share/ca-certificates/ccr-proxy.crt
docker exec docker-frappe-1 sudo update-ca-certificates

export SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
export REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt
export NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt
export UV_NATIVE_TLS=1

PYENV_VERSION=3.12.16 bench init --skip-redis-config-generation --frappe-branch version-15 frappe-bench
cd frappe-bench

bench set-config -g db_host mariadb
bench set-config -g redis_cache redis://redis-cache:6379
bench set-config -g redis_queue redis://redis-queue:6379
bench set-config -g redis_socketio redis://redis-queue:6379

bench get-app --branch version-15 --resolve-deps erpnext
bench new-site --db-root-password 123 --admin-password admin --mariadb-user-host-login-scope='%' primeos.localhost
bench --site primeos.localhost install-app erpnext
bench --site primeos.localhost set-config developer_mode 1
```

The custom app was created once with `bench new-app primeos`, then its generated source was copied to this repo's `apps/primeos` (with the app's own nested `.git` removed) and `frappe-bench/apps/primeos` replaced with a symlink to `/workspace/apps/primeos`, so edits to the app are made directly in the tracked repo:

```sh
rm -rf frappe-bench/apps/primeos
ln -s /workspace/apps/primeos frappe-bench/apps/primeos
bench --site primeos.localhost install-app primeos
```

## Day-to-day

```sh
docker exec -it docker-frappe-1 bash
cd /workspace/development/frappe-bench
bench start   # http://primeos.localhost:8000 — login Administrator / admin
```

## Credentials (development only — never use these values anywhere else)

- MariaDB root password: `123`
- Site Administrator password: `admin`

## Why MariaDB, why this image

See `docs/ARCHITECTURE.md` §0 and `docs/BRD.md` items 10–12 for why this pivoted from the original Next.js/NestJS/PostgreSQL plan to Frappe/ERPNext on MariaDB, and why the primary frontend will be a custom Vue 3 + frappe-ui app rather than stock Frappe Desk.
