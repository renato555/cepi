# Epic: Hosting

Status: done
Branch: epic/hosting

## Goal

CEPI runs on a small rented server at its own address, so that it works on phones, with the AI apps on the web, and for
people who are invited.

## Scope

**In:**
- Containers for one server, deployed with one command; HTTPS; how to do it, in `deploy/README.md`.
- Security headers; a privacy page; deleting one's account.

**Out:**
- Backups, and any change to generated photos (decided by the user).
- The store MCPs on the same server: later.

## Solution

```
browser, AI app ──https──▶ web (Caddy) ──▶ api (one process) ──▶ db (PostgreSQL)
                           frontend, headers                     volume db-data
```

- Only `web` has ports. `api` believes `X-Forwarded-For` only from `web`'s fixed address, and Caddy replaces what a
  visitor sent. IPv4 only, because Docker would show everyone on IPv6 as one address.
- `api` migrates the database when it starts, and is one process, because the request limits are in its memory.
- Docker builds the images on the server over SSH. The settings stay on the computer that deploys, in `deploy/.env`.
- **Deleting an account** (`cepi_api/account.py`) deletes the person; what hangs on them goes by the database's cascades.
  The household goes too when nobody else is in it; otherwise the groceries stay with the others.
- **The privacy page** (`/privacy`) is open to visitors. Whom to write to is the setting `CONTACT_EMAIL`.

## Acceptance criteria

- [x] The containers start from nothing, migrate, and serve the app, the API and the MCP on one address.
- [x] A visitor can't make up an address to get around the request limits.
- [x] No page of the app is stopped by the headers, and no other site can embed one.
- [x] The data from this computer can be moved to the server.
- [x] Deleting an account leaves nothing of the person, and the others' groceries as they were.
- [ ] On the real server: signing in with Google, and connecting an AI app on the web.

## Decisions

- 2026-12-24 — Where does it run? → One small VM with Docker containers; the store MCPs join it later.
- 2026-12-24 — Backups? → Not needed.
- 2026-12-24 — Generated photos? → Stay as they are.

## Tasks

### T1 — Containers, headers, privacy page, deleting an account

- **Status:** done
- **Depends on:** —
- **Notes:** built in one go; checked with the production containers on this computer. The privacy page has not been read
  by a lawyer.
