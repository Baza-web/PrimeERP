# PRIME OS frontend

Vue 3 + [frappe-ui](https://github.com/frappe/frappe-ui) SPA, served at `/prime-os` on the
`primeos.localhost` site alongside the existing Frappe Desk (`/app`) — a separate, custom UI,
not (yet) a replacement for Desk. See `docs/ARCHITECTURE.md` for how this fits the overall app.

## Local dev

One-time setup — this app's dev server needs `primeos.localhost` to resolve to loopback for
*every* process, not just the browser (Chrome resolves `*.localhost` specially on its own; Node
does not, by default, in every environment):

```
echo "127.0.0.1 primeos.localhost" | sudo tee -a /etc/hosts
```

Then, with the bench already running (`docker compose -f infra/docker/docker-compose.dev.yml up`,
site reachable at `http://primeos.localhost:8000`):

```
npm install
npm run dev
```

Open `http://primeos.localhost:8080/prime-os` (not `localhost:8080` — the dev proxy picks the
backend site to talk to from the browser's own Host header, same as a real multi-site bench).

## Why this lives at `apps/primeos/frontend`, not `frontend/web`

`ARCHITECTURE.md`'s original repository layout put the frontend at the repo root
(`frontend/web`). Once actually scaffolding it, `apps/<app>/frontend` turned out to be the right
call instead: it's the layout frappe-ui's own Vite plugin (`frappe-ui/vite`) assumes by
default — dev-server bench/site auto-detection, build output paths, and auto-generated DocType
TypeScript interfaces all key off walking *up* from the frontend folder to find a bench
(`apps/<something>/sites` as ancestors). Repo-root placement would need every one of those paths
hand-overridden for no real benefit. Flagging the deviation here rather than leaving the two docs
quietly disagreeing.

## `FRAPPE_BENCH_PATH`

This repo's bench lives in a sibling folder on the host (`development/frappe-bench`), not an
ancestor of this frontend folder the way a bench normally contains its apps — `apps/primeos` is
symlinked in instead (see `infra/docker/docker-compose.dev.yml`). frappe-ui's tooling supports
exactly this case via `FRAPPE_BENCH_PATH`, already wired into the `dev`/`build` npm scripts as a
relative path (`../../../development/frappe-bench`), so it resolves correctly regardless of the
repo's absolute location on disk.

## `resourceFetcher`

`createResource`/`createListResource` (frappe-ui's "v1 resources" API) default to a bare `fetch`
with no `/api/method/` prefixing, no CSRF header and no cookie credentials — they need
`setConfig('resourceFetcher', frappeRequest)` to actually talk to Frappe correctly. Already set up
in `src/main.ts`; mentioning it here because the failure mode without it (a request to
`/frappe.client.get_list` instead of `/api/method/frappe.client.get_list`, silently 404ing to
Vite's HTML fallback) doesn't look like an auth or CORS problem and is easy to lose time to.

## Auth

Cookie-based, same as Frappe Desk: `POST /api/method/login`, then the `sid` session cookie plus
the plain (JS-readable) `user_id`/`full_name` cookies Frappe also sets. `src/session.ts` reads
those cookies rather than calling an API for "who am I" — `frappe.auth.get_logged_user` is not
whitelisted for this kind of call in this Frappe version, confirmed by testing against the real
site, not assumed.
