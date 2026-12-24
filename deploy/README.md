# Deploying CEPI

One small server runs three containers: `web` (Caddy: HTTPS, the frontend, security headers), `api` (the backend with the
MCP) and `db` (PostgreSQL); the Konzum MCP can be a fourth. Only `web` can be reached from outside. The images are built on the server by Docker, from
the files on your computer, over SSH: the server needs no copy of the repository.

Run every command from the main checkout, on `master`.

## Once

1. **Server.** Rent a VM with Ubuntu or Debian, in the EU, with 2 GB of memory or more. Install
   [Docker](https://docs.docker.com/engine/install/), and let in only the ports 22, 80 and 443 in the provider's firewall
   (Docker goes around `ufw`). Sign in to it with an SSH key, not a password.
2. **Domain.** Add an A record with the server's IPv4 address. No AAAA record: CEPI doesn't answer over IPv6.
3. **Google**, in the [Cloud Console](https://console.cloud.google.com/) → Google Auth Platform:
   - Clients: a web client with the redirect URI `https://<domain>/api/auth/google/callback`. Better a new one than the
     one for development.
   - Branding: the home page `https://<domain>` and the privacy page `https://<domain>/privacy`.
   - Audience: **Publish app**. While it is in testing, only the people listed there can sign in.
4. **Settings.** Copy `deploy/.env.example` to `deploy/.env` and fill it in. It stays on your computer, out of git; keep a
   copy in your password manager. Use the same Google Cloud project as in development if you bring its data along.
5. **Connect Docker** to the server:

   ```bash
   docker context create cepi --docker "host=ssh://<user>@<server>"
   ```

6. **Deploy** (next section). To bring your recipes along, do that right after it, before anyone uses CEPI.

## Deploy, now and after every change

```bash
docker --context cepi compose -f deploy/compose.yaml up -d --build --wait
```

It also runs new database migrations. CEPI is away for a few seconds. Then `https://<domain>/api/health` says `ok`.

## Bring the recipes from this computer

This **replaces everything** in the server's database.

```bash
docker --context cepi compose -f deploy/compose.yaml stop api
```

```bash
docker exec cepi-postgres pg_dump -U cepi -Fc --no-owner cepi_main | docker --context cepi compose -f deploy/compose.yaml exec -T db pg_restore -U cepi -d cepi --clean --if-exists --no-owner --exit-on-error
```

```bash
docker --context cepi compose -f deploy/compose.yaml up -d --wait
```

## Public recipes

They are in the database, in English and Croatian. Export them, change or add dishes in the file, and import it again;
dishes that aren't in the file stay as they are. Keep the file out of git (`.dev/` is).

```bash
docker --context cepi compose -f deploy/compose.yaml exec -T api python -m cepi_api.collection export > .dev/public-recipes.json
```

```bash
docker --context cepi compose -f deploy/compose.yaml exec -T api python -m cepi_api.collection import < .dev/public-recipes.json
```

`remove <key>` instead of `import` takes a dish out for good.

A dish has one photo for both languages. `generate-photos <key> …` has them made, and each costs money; do that in
development, look at them, and bring them over with `export-photos` and `import-photos`, the same way as the dishes.

## Look after it

- Logs: `docker --context cepi compose -f deploy/compose.yaml logs -f api`. There is no log of requests. A warning that
  visitors "may be counted as one" means that their addresses don't arrive.
- Who let whom in by an invite link: `docker --context cepi compose -f deploy/compose.yaml exec -T api python -m cepi_api.guests`.
  It has names and email addresses.
- `down` stops CEPI and keeps the data. `down -v` deletes the database: never use it.
- There are no backups. The database is the volume `cepi_db-data`; the provider's snapshots would cover it.
- New versions of Caddy, PostgreSQL 17 and Python come with
  `docker --context cepi compose -f deploy/compose.yaml build --pull`, `pull db`, and a deploy. Update the server itself too.

## The Konzum MCP

It can run on the same server, at `https://<domain>/konzum-mcp`. It is apart from CEPI: its own container, its own keys.

1. Fill in `store-mcps/konzum/.env`, as [its README](../store-mcps/konzum/README.md) says: a Konzum token and a key.
2. Put `COMPOSE_PROFILES=konzum` in `deploy/.env`, and deploy.
3. Connect it to your AI app with that address and the key, as its README says.

After a change in `store-mcps/konzum/.env`, such as a new token or another account, only this part has to start again:

```bash
docker --context cepi compose -f deploy/compose.yaml up -d --wait konzum
```

It doesn't start with a mistake in that file; `logs konzum` says what is wrong, never a key or token.

Another store MCP is added the same way: a service in `compose.yaml` on the `edge` network, without `ports`, and an address
in the `Caddyfile`, passed on to its port 8080 as `/mcp`.
