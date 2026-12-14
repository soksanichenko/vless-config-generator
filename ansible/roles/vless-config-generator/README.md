# vless-config-generator

Browser-based sing-box routing-rule editor for VLESS clients on zelgray.work

## What it does

1. Builds the Vite/React frontend locally on the Ansible controller
   (`npm run build` in `frontend/`)
2. Creates `{{ nginx_html_path }}/static/vless-config-generator/` (inside
   nginx's own volume, so nginx can serve it directly) and syncs
   `frontend/dist/` into it
3. Builds the `vless-config-generator-api` Docker image in place from
   `sources/` (rsynced to the controller-local data dir) and deploys it as a
   container on the shared Docker network — a FastAPI backend that:
   - serves `/api/clients` (every credential belonging to the logged-in
     account — one email can hold several, never another account's data)
     and `/api/ruleset-categories` (geosite/geoip category autocomplete,
     Redis-cached) to the frontend, plus `/api/saved-configs` (list/save/
     download/delete, capped at 5 per account, also scoped to the
     logged-in account) for the "Saved configs" card
   - serves `/login` + `/logout` (site login form, email + VLESS UUID; the
     SPA no longer links to it — a Discord identity linked to a client gets
     its `site_session` from `GET /api/whoami`) and
     `/auth`, the nginx `auth_request` target that gates `/api/` (client
     autofill, live rule-set category list) against the resulting session
     cookie
   - serves `/admin/`, a small server-rendered page to add, edit, or delete
     clients — each action dispatches a `workflow_dispatch` (add-, update-,
     or remove-client workflow) in the `infra` repo, which is the only thing
     that actually writes to Infisical and redeploys xray (see `DESIGN.md`).
     It has no login of its own: it is open only to a Discord admin-level
     grant (see below), and the app itself answers 403 to any `/admin`
     request that does not carry `X-Discord-Access-Level: admin`
4. Templates the API's `config.yaml` (DB/Redis URLs, shared Reality
   parameters, GitHub dispatch token, session-signing secret) from
   Infisical secrets
5. Deploys the nginx location config to
   `{{ nginx_domain_custom_locations_path }}/vless-config-generator.conf`
   (backends resolved per request via `resolver` + `set`, not a static
   `upstream{}`, so a recreated container's new IP is picked up without an
   nginx restart; a leftover
   `{{ nginx_custom_upstream_path }}/vless-config-generator-api.conf` from
   older deploys is removed) —
   `/api/` goes through `auth_request` against the backend's `/auth`,
   redirecting to `/login` on a 401; `/admin/` goes through the Discord SSO
   gate with an admin-level requirement and `/` (the static SPA) through
   the same gate without one (`meow-elite-club-portal`), see below
6. Purges the Cloudflare cache (when `cf_purge_cache: true`)

The static frontend is served directly by nginx (`alias`, no proxy), the
same as before; only `/api/`, `/admin/`, `/login`, `/logout`, and the
`auth_request` checks go through the new `vless-config-generator-api`
container. There's still no compose file — the API container is deployed
directly via `community.docker.docker_container`, on the same shared
Docker network and shared Postgres/Redis containers `hotline-listing` uses.

**Discord SSO gate on top of the site's own login**: `location /` also
carries `auth_request /internal/zw-auth` against `meow-elite-club-portal`
(see `docs/portal-architecture.md` in `infra`) — `X-Service-Slug: vless-gen`
must match a `GatedService` row created via the portal's `/admin/services`.
`/` and `/admin/` are gated this way (the latter with an admin-level
requirement, see below); nginx allows exactly one `auth_request` per
location, so it can't be stacked onto `/api/` without replacing its own
existing `auth_request`. In the normal browser flow this is equivalent to
gating the whole site (the SPA always loads from `/` first, then calls
`/api/`) — the one gap is a client that already holds a stolen/replayed
vless-gen site session cookie hitting `/api/` directly, bypassing Discord
entirely. Verified against a real `nginx:1.26`
image that the two auth mechanisms don't interfere with each other.

**`/admin/` is open only to a Discord admin-level grant.** The shared
operator username/password login (`/admin/login`, its `admin_session`
cookie and the `/admin/auth` target) is gone, so the admin panel cannot be
brute-forced and has no second credential to guard. `/admin/` runs
`auth_request /internal/zw-admin-auth` (the portal's `/auth`, with
`X-Service-Slug: vless-gen` **and** `X-Require-Level: admin`, so a member-level
grant doesn't qualify): no session at all (401) goes to the Discord login
(`@zw_login`), a session without an admin grant (403) gets the server's own
403 page. The location sets `X-Discord-User-Id`, `-Avatar-Url` and
`-Access-Level` from the portal's answer, replacing whatever the client
sent, and the backend refuses every `/admin` request whose
`X-Discord-Access-Level` is not `admin` (`require_admin` in `app.py`).
There is no break-glass password: if the portal or Discord is down, clients
are managed through the add-, update- and remove-client workflows in `infra`
directly. The `vless-config-generator-admin-username` and `-admin-password`
Infisical secrets are no longer read and can be deleted.

**A Discord login can also silently sign into the site's own login**,
skipping the email+`client_uuid` form on repeat visits — full federation,
not just a gate, like Grafana's `auth.proxy`. Unlike Grafana, there's no
account-matching-by-email here: a `Client.email` is just a label chosen
when the credential was created, not necessarily the Discord account's
own (possibly unset/unverified) email, so nothing tries to compare them.
Instead, `/login` is now gated the same as `/` (`auth_request
/internal/zw-auth`, `X-Discord-User-Id` captured via `auth_request_set`
and forwarded to the backend) — reaching it at all in the normal flow
already implies passing that gate first, since the SPA it's linked from
is itself behind it. The backend does the rest, in `models_db.DiscordLink`
(`discord_user_id` → `Client.email`, one row per Discord user):
`POST /login`'s existing email+uuid check, which already proves account
ownership, now also links the caller's Discord identity to that account
if one was forwarded; `GET /login` checks for an existing link first and,
if found (and its account still has a login-allowed-status client),
signs the visitor straight in and skips the form entirely. Logging in
under a different account later just overwrites the link. Verified
against a real Postgres: first login creates the link; a subsequent
visit with no `site_session` cookie auto-signs in via the link; relogging
in under a different account overwrites it; a wrong email/uuid neither
logs in nor creates a link; a request with no Discord header at all falls
through to the normal form.

**An operator can also link a Discord id manually**, from the admin
dashboard's "Discord ID" column on each client row (`POST
/admin/clients/{id}/link-discord`) — the same `DiscordLink` upsert
`POST /login` does implicitly, just triggered by the operator instead of
the account holder's own login. For an operator who already knows which
Discord user a given credential was handed to, this skips waiting on
that person to log in once themselves first. Deliberately **not**
matched automatically by comparing a Discord-verified email against
`Client.email`, even though the portal can supply one (`X-Discord-Email`,
see `meow-elite-club-portal`'s `/auth`) — unlike `Client.email`, which is
just a label, `client_uuid` is the actual bearer-token-like proof of
account ownership here, and auto-matching by email alone would grant
access to anyone whose Discord email happens to match that label,
without ever having been handed the real secret.

**A top-right "logged in as" menu** on the SPA shows the Discord avatar
and a Log out button, plus an Admin panel link when the visitor actually
has rights to `/admin/` (a Discord admin-level grant, the only way in — the
link only ever appears when it would actually work). Fed by a new
`GET /api/whoami`, gated the same way as `/login` (its own
`auth_request /internal/zw-auth`, not `/api/`'s site-only check — an
exact-match location takes precedence over the `/api/` prefix). Log out
(`POST /logout`) now also clears the `zw_session` cookie the portal set
on `zelgray.work`, in addition to the site login it already cleared — a
purely local action (per the earlier "local domain logout only"
decision), not a real Discord sign-out: since `portal_session` on
meow-elite.club is untouched, the very next Discord-gated page load
re-bridges a fresh `zw_session` automatically. That's intentional, not
a bug — the simplest way to force-refresh a stale one (see the SSO
debugging story this came out of), useful even though it means "log
out" doesn't leave you logged out. Verified against a real Postgres
(`/api/whoami`'s `isAdmin` for all four grant-source combinations;
`/logout`'s `Set-Cookie` clears both cookies) and a real `nginx:1.26`
image (`/api/whoami` forwards the right headers for admin/member/no
session).

**The admin dashboard (`admin/dashboard.html`) shows the avatar and the
Discord logout button** (`POST /logout`; the avatar is left out when the
portal sent none). The dashboard
card's `max-width` was also widened (960px → 1400px) so the client
table's columns, including "Discord ID", fit without needing the
horizontal scroll added earlier. Verified against a real Postgres
(menu present/absent matches the header, operator logout unaffected
either way) and a real `nginx:1.26` image (avatar forwarded only on
the Discord path, absent on the operator-credential path).

**Self-registers with the portal on every deploy** (`POST
/api/services/register`, Bearer-token auth via
`meow_elite_club_portal_service_registration_token` — see
`meow-elite-club-portal`'s own role README) — creates or updates its
`GatedService` row from `vless_config_generator_service_slug`/
`vless_config_generator_domain` instead of that slug also being
hand-typed into `/admin/services`.

## Variables

| Variable | Default | Description |
|---|---|---|
| `vless_config_generator_local_source_dir` | `{{ playbook_dir }}/../..` | Project root on the Ansible controller |
| `vless_config_generator_domain` | `vless-gen.zelgray.work` | Subdomain this site is served on |
| `vless_config_generator_api_container_name` | `vless-config-generator-api` | API container name |
| `vless_config_generator_api_image` | `vless-config-generator-api:local` | API image tag |
| `vless_config_generator_api_http_port` | `8999` | Port the API listens on inside its container |
| `vless_config_generator_api_data_dir` | `{{ docker_volumes_directory }}/vless-config-generator-api` | Rsync target + build context on the target host |
| `vless_config_generator_api_database_url` | built from `postgresql_container_name` and `vless_config_generator_db_password` | Postgres URL for the `clients` table |
| `vless_config_generator_api_redis_url` | built from shared `redis_container_name` | Redis URL for the rule-set category cache |
| `vless_config_generator_api_container_uid` | `65532` | Non-root user of the API image; owns the `0600` `config.yaml` (`USER` in `sources/Dockerfile`) |
| `vless_config_generator_api_cache_ttl` | `86400` | Rule-set category cache TTL (seconds) |
| `vless_config_generator_vless_server` | `vless.zelgray.work` | Connect address written into every client's API response (zelgray.work is proxied through Cloudflare, so this CNAME is used instead) |
| `vless_config_generator_vless_server_name` | `zelgray.work` | Reality SNI camouflage target written into every client's API response |
| `vless_config_generator_vless_server_port` | `443` | Port written into every client's API response |
| `vless_config_generator_github_repo` | `soksanichenko/infra` | Repo the API dispatches `workflow_dispatch` against |
| `vless_config_generator_github_workflow_file` | `add-vless-client.yml` | Workflow file name for adding a client |
| `vless_config_generator_github_remove_workflow_file` | `remove-vless-client.yml` | Workflow file name for removing a client |
| `vless_config_generator_github_update_workflow_file` | `update-vless-client.yml` | Workflow file name for editing a client's email/flow |
| `nginx_docker_container_name` | `nginx-server` | Nginx container name (for the reload handler) |
| `nginx_volumes_path` | `{{ docker_volumes_directory }}/nginx` | Nginx's volume root on the host |
| `nginx_confd_path` | `{{ nginx_volumes_path }}/conf.d` | conf.d path on the host |
| `nginx_html_path` | `{{ nginx_volumes_path }}/html` | Nginx's html volume root on the host |
| `nginx_domain_custom_locations_path` | `{{ nginx_confd_path }}/{{ vless_config_generator_domain }}-custom-locations` | Per-domain location snippets dir (created by infra's nginx role once `host_domains` includes this subdomain) |
| `nginx_custom_upstream_path` | `{{ nginx_confd_path }}/custom-upstream` | Shared custom-upstream dir (infra's nginx role); only used to remove this role's old upstream file |
| `meow_elite_club_portal_container_name` | `meow-elite-club-portal` | Discord SSO gate container, resolved per request for its `/auth` and `/bridge/consume` endpoints |
| `meow_elite_club_portal_http_port` | `8867` | Port the gate listens on |
| `vless_config_generator_service_slug` | `vless-gen` | `X-Service-Slug` sent to `/auth`; also the `slug` this role self-registers as its `GatedService` row |
| `meow_elite_club_portal_service_registration_token` | *(from Infisical `/hosts/shared` `meow-elite-club-portal-service-registration-token`)* | Bearer token for `POST /api/services/register` |

## Tags

| Tag | Effect |
|---|---|
| `vless-config-generator` | Run all tasks |
| `vless-config-generator-api` | API container build/deploy only |
| `vless-config-generator-nginx` | Nginx config only |
| `cf-purge` | Cloudflare cache purge only |

## Usage

```bash
cd ansible
ansible-playbook -i inventories/zelgray.work playbooks/deploy.yml
```

## Notes

- The frontend is still built once on the controller and synced straight
  into nginx's html volume, unchanged from before. Only the API is a real,
  always-running service now.
- Adding, editing, or deleting a client via `/admin/` does **not** apply
  anything to the real xray server by itself — it only dispatches a GitHub
  Actions workflow (add-, update-, or remove-client) in the separate
  `infra` repo, which holds the Infisical write credential and runs the
  actual `ansible-playbook` deploy for xray. All three workflows are a
  prerequisite documented in `DESIGN.md`, not part of this role.
- The `clients.json` static file and its Jinja2 template are gone — the
  frontend now fetches `/api/clients` from the live API instead.
- `/admin/` has no password login any more: it is gated by the portal's
  admin-level grant (see above), and the backend double-checks the header.
- Requires the Infisical secret `vless-config-generator-session-secret`
  (a random string of at least 32 characters, e.g. `openssl rand -hex 32`;
  the API refuses to start with a shorter one) for signing session
  cookies — not part of this role's own defaults since it's a secret value.
- The `vless_admin` database and the app's `vless-config-generator` PostgreSQL
  user (password: Infisical secret `vless-config-generator-db-password`) are
  created by the `postgresql` role of `infra`; deploy it first. The user cannot
  create databases.
