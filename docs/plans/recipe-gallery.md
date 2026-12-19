# Epic: Recipe gallery with Google sign-in

Status: building
Branch: epic/recipe-gallery

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     right before they fast-forward master to this branch) -->

## Goal

Recipes move from JSON files on one laptop into the CEPI database, owned by a signed-in user. A
person signs in with Google and sees their recipes as a photo gallery in the web app. This is the
base every later epic builds on: the CEPI MCP, pantry and shopping list all need users and recipes
in the database.

## Scope

**In:**
- Users and Google sign-in (sign in, stay signed in, sign out).
- A recipes table that holds everything `recipes/recipe.schema.json` describes, plus the photo.
- An import command that brings recipe folders (`recipes/<slug>/recipe.json` + `image.jpg`) into the
  database for a given user.
- The first page of the app: a gallery of the signed-in user's recipes, and a read-only detail page.
- App UI in English.
- Google Cloud setup steps, written down so the user can do them once.

**Out:**
- Creating or editing recipes in the app (later epic; the MCP will be the main way in).
- The CEPI MCP itself, pantry, shopping list, store integration.
- Hosting and production deploy (still undecided); this epic runs in dev environments.
- Generating photos in the app.
- Translations (`recipe.hr.json` etc.): not imported or shown; a `recipe_translations` table comes
  in a later epic without changing `recipes`.
- Sharing recipes between users.

## Scenarios

1. A new person opens the app, clicks **Sign in with Google**, picks their Google account, and lands
   on their (empty) gallery.
2. After their first sign-in, the user runs the import command on their recipe folder; the gallery
   now shows all their recipes as cards with photo, title, short description, total time and tags.
3. The user types in a search box or clicks a tag to narrow the gallery.
4. The user clicks a card and reads the full recipe: photo, servings, times, ingredients (with their
   groups), numbered steps and notes; **Back** returns to the gallery.
5. The user closes the browser, comes back days later and is still signed in; **Sign out** ends it.

## Solution

```
Browser ──/api──▶ Vite proxy (dev) ──▶ FastAPI ──▶ PostgreSQL
   │                                     │
   └── redirect ──▶ Google ── code ──────┘ (server-side OAuth code flow)
```

### Sign-in (server-side OAuth 2.0 / OpenID Connect code flow)

1. **Sign in with Google** links to `GET /api/auth/google/login`. The backend makes a random `state`
   (and PKCE verifier), keeps it in a short-lived signed cookie, and redirects to Google.
2. Google asks the person to choose an account and agree, then redirects to
   `GET /api/auth/google/callback?code=…&state=…`.
3. The backend checks `state`, exchanges the code for tokens directly with Google, and verifies the
   ID token (signature, audience, issuer, expiry). From it it takes `sub` (Google's stable user id),
   `email`, `email_verified`, `name`, `picture`.
4. It finds or creates the user by `sub`, creates a session, sets the session cookie and redirects
   to `/`.
5. Only emails in the `ALLOWED_EMAILS` setting (comma-separated, case-insensitive) may sign in; anyone
   else is sent back to the landing page with "CEPI is invite-only for now" and no user is created.
   The email must be `email_verified`. An empty list is not "everyone": opening up is a later,
   explicit change.
6. Every API call reads the cookie and looks up the session; `GET /api/me` tells the frontend who is
   signed in (401 if nobody). `POST /api/auth/logout` deletes the session.

The browser only ever talks to its own origin (the callback goes through the same `/api` proxy), so
the cookie is first-party and no CORS is needed. Google access/refresh tokens are not stored: CEPI
only needs to know who the person is, not to call Google APIs for them.

### Tables

**users** — one row per person.
| column | notes |
|---|---|
| id | UUID, primary key |
| google_sub | Google's user id, unique, never changes (email can) |
| email | unique, updated on each sign-in |
| name, picture_url | from Google, updated on each sign-in |
| created_at, last_login_at | |

**sessions** — one row per signed-in browser; server-side so sign-out and revoking really work.
| column | notes |
|---|---|
| id | SHA-256 of the random token in the cookie (a stolen DB row can't be used as a cookie) |
| user_id | → users, delete cascades |
| created_at, expires_at, last_seen_at | sliding expiry, e.g. 30 days |

Cookie: `HttpOnly`, `SameSite=Lax`, `Secure` outside localhost.

Google is the only sign-in method (decided 2026-12-16), so `google_sub` sits on `users` instead of a
separate identities table. Adding a second provider later means one migration that moves it out.

**recipes** — one row per recipe; the recipe JSON schema stays the exchange format (import, API, later
the MCP), the table stores it in queryable form.
| column | notes |
|---|---|
| id | UUID, primary key |
| owner_id | → users |
| slug | lowercase hyphenated title, unique per owner (used in URLs) |
| title, description | text |
| servings | text (ranges like "2–4" stay as written) |
| prep_minutes, cook_minutes | integers, parsed from "1 hr 15 min"; shown back in that format |
| tags | text array, indexed for tag filtering |
| ingredients | JSONB: strings and `{group, items}` objects, exactly as in the schema |
| instructions, notes | text arrays |
| created_at, updated_at | |

Recipes are private: every query is scoped to `owner_id` = the signed-in user. Sharing (household,
public) is a later epic.

**recipe_images** — the photo, kept in PostgreSQL (one thing to run and back up, no file paths).
| column | notes |
|---|---|
| recipe_id | → recipes, primary key (one photo per recipe), delete cascades |
| content_type | `image/jpeg`, `image/png` or `image/webp` |
| data | the bytes (`bytea`), max ~5 MB |
| updated_at | also the image's version for caching |

A separate table so listing recipes never loads image bytes. The image endpoint sends an `ETag` and
`Cache-Control: private` so the browser downloads each photo once.

### API (coarse)

- `GET /api/auth/google/login`, `GET /api/auth/google/callback`, `POST /api/auth/logout`, `GET /api/me`
- `GET /api/recipes` — the signed-in user's recipes as gallery cards (id, slug, title, description,
  tags, times, servings, image URL).
- `GET /api/recipes/{slug}` — one recipe in full, in the recipe schema's shape plus id and image URL.
- `GET /api/recipes/{id}/image` — the photo, only for its owner (404 for anyone else).

Another user's recipe answers 404, the same as a missing one.

### Import command

`uv run cepi import-recipes <folder> --owner <email>` (run in `app/backend`):
- The owner must already exist, i.e. have signed in once; otherwise it stops with that message.
- Each `<folder>/<slug>/recipe.json` is validated against `recipes/recipe.schema.json`; invalid ones
  are reported and skipped, the rest still import.
- The folder name is the slug. An existing recipe with that slug (same owner) is updated, so running
  it twice is safe.
- `image.jpg` / `.png` / `.webp`, if present, becomes the recipe's photo. Translation files,
  `recipe.html` and `manifest.json` are ignored.
- It ends with a summary: created, updated, skipped (with reasons).

### Frontend

- Signed out: a simple landing page with **Sign in with Google**.
- Signed in: header with the user's name/avatar and **Sign out**; the gallery as a responsive grid
  of cards; search by title and filter by tag (in the browser; the list is small). A recipe without
  a photo gets a neutral placeholder.
- `/recipes/<slug>`: the read-only detail page.
- All UI text in English.

### Google setup (one-time, done by the user)

Done in the Google Cloud Console (console.cloud.google.com), free:

1. **Create a project**, e.g. "CEPI".
2. **Google Auth Platform → Branding:** app name, user support email, developer contact email.
3. **Audience:** user type **External**. While the app is in **Testing**, only listed test users
   (max 100) can sign in: add your own Google account. **Publish** (In production) only when opening
   CEPI to others; with just `openid`, `email` and `profile` no Google review is needed.
4. **Data access:** scopes `openid`, `email`, `profile`.
5. **Clients → Create client → Web application.** Authorized redirect URIs must match exactly, so add
   one per dev frontend port: `http://localhost:5200/api/auth/google/callback` …
   `http://localhost:5205/api/auth/google/callback`. The production URL is added when hosting is
   decided.
6. Copy the **client ID** and **client secret** into the git-ignored file `.dev/secrets.env` in the
   main checkout (`GOOGLE_CLIENT_ID=…`, `GOOGLE_CLIENT_SECRET=…`). `/dev-start` copies them into each
   environment's `.dev/env`. They are never committed.

Plus `ALLOWED_EMAILS` (your Gmail address, in the same secrets file) and a `SESSION_SECRET` (random, generated by `/dev-start` if missing) for signing the short-lived
`state` cookie.

## Constraints

- Secrets (Google client secret, session secret) only in environment variables / git-ignored files.
- Sign-in must fail safe: a bad `state`, unverified email or Google error shows a clear message on
  the landing page, never a half-created session.
- A user only ever sees their own recipes and photos (checked in the backend, not just hidden in the
  UI).
- Tests never call Google: the token exchange is replaced by a fake in tests.
- Earlier decisions: Google sign-in only; the MCP is the main interface and the app a plain UI;
  hosting, invite-only vs open, and GDPR are still open. EU users → keep personal data to what sign-in
  needs.
- Existing dev-environment model: per-worktree ports, databases and `.dev/env`.

## Acceptance criteria

The epic is done when:

- [ ] In a dev environment, the user signs in with their Google account and lands on the gallery.
- [ ] Reloading or reopening the browser keeps them signed in; Sign out ends the session.
- [ ] The user's 16 existing recipes are in the database and shown in the gallery with photos.
- [ ] Search and tag filter narrow the gallery.
- [ ] Clicking a card opens its detail page with ingredients (groups kept), steps and notes.
- [ ] Running the import twice changes nothing the second time; an invalid recipe is reported and
      skipped.
- [ ] Another user's recipes and photos are not reachable (tested at the API).
- [ ] A Google account not on the allowlist is refused and no user row is created.
- [ ] Migrations create users, sessions and recipes from an empty database.
- [ ] Backend and frontend tests pass.

## Decisions

- 2026-12-16 — Sign-in method → Google only (earlier project decision).
- 2026-12-19 — Recipe JSON schema stays the exchange format; the database stores it in columns.
- 2026-12-19 — Who sees recipes → each user only their own; sharing later.
- 2026-12-19 — Who can sign in → email allowlist (`ALLOWED_EMAILS`); others are refused.
- 2026-12-19 — Photo storage → in PostgreSQL, separate `recipe_images` table.
- 2026-12-19 — Ingredients → free-text lines and groups as in the schema (JSONB); structure later.
- 2026-12-19 — Existing recipes → import command for a given (already signed-in) owner.
- 2026-12-19 — Pages → gallery plus a read-only detail page.
- 2026-12-19 — Translations → later epic; import ignores them.
- 2026-12-19 — UI language → English.

## Open questions


## Deferred

## Tasks

**Before T1 can be checked by hand**, the user does the Google setup (Solution → Google setup) and
puts `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `ALLOWED_EMAILS` into `.dev/secrets.env` in the
main checkout. Automated tests never need it.

### T1 — Sign in with Google, end to end

- **Status:** done
- **Depends on:** —
- **Goal:** `users` and `sessions` tables (one migration), the four auth endpoints with the allowlist,
  and the smallest frontend around them: a landing page with **Sign in with Google**, and when signed
  in a header with name, avatar and **Sign out** above an empty "No recipes yet" page. `/dev-start`
  copies `.dev/secrets.env` from the main checkout into each environment's `.dev/env` and generates
  `SESSION_SECRET` when missing; CLAUDE.md and the dev-start skill mention the secrets file.
- **Done when:** backend tests (Google faked) cover: new user created on first sign-in, same user on
  the next, bad `state` refused, unverified or non-allowlisted email refused with no user row,
  `/api/me` 401 without a session, sign-out deletes the session, expired session refused. Frontend
  tests cover both landing states. In the running environment the user signs in with their Google
  account, reloads and stays signed in, then signs out.
- **Notes:**
  - **Built.** Backend: `User` and `UserSession` in `cepi_api/models.py`, migration `0002`;
    `cepi_api/google.py` (`GoogleClient`: authorization URL, code exchange with `httpx2`, ID token
    verified with PyJWT against Google's JWKS; `get_google` dependency); `cepi_api/auth.py` (the four
    routes, signed `state` + PKCE cookie, sessions, allowlist); new settings in `config.py`
    (`CEPI_PUBLIC_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `ALLOWED_EMAILS`,
    `SESSION_SECRET`). Frontend: `App.tsx` (session check → `Landing` or `Header` + `Gallery`),
    `api.ts` (`fetchMe`, `signOut`, messages for `?auth_error=` codes), `Gallery.tsx` (the empty
    "No recipes yet" page for T3 to replace). `cepi_env.py` adds `CEPI_PUBLIC_URL`, copies the main
    checkout's `.dev/secrets.env`, keeps or generates `SESSION_SECRET`, and restarts a running
    backend when `.dev/env` changed. CLAUDE.md and the dev-start skill ("Secrets") describe the file.
  - **Choices within the plan.** The redirect URI is `CEPI_PUBLIC_URL` + `/api/auth/google/callback`
    (`http://localhost:<web port>`), so open the app at `localhost`, not `127.0.0.1` (the state
    cookie would be missing → "sign-in expired" message). Cookies are `Secure` when
    `CEPI_PUBLIC_URL` is https. Sliding expiry: 30 days, renewed (row and cookie) at most once a day.
    Refusals redirect to `/?auth_error=<code>`: `state`, `unverified`, `not_invited`, `cancelled`,
    `google`, `not_configured`, and `conflict` (the email already belongs to another `google_sub`).
    Google is asked with `prompt=select_account`. A new sign-in in the same browser replaces its old
    session.
  - **For the next tasks.** Protect a route with `user: CurrentUser` (from `cepi_api.auth`); it
    answers 401 without a valid session. In tests, sign a user in without Google by creating a `User`,
    calling `auth.start_session(db, user)`, committing, and setting the returned token as the
    `cepi_session` cookie on the `TestClient` (`tests/test_auth.py` also has a `FakeGoogle`).
    `tests/conftest.py` sets fake Google settings and truncates `users, sessions CASCADE` after each
    test; tables with a foreign key to `users` are emptied by the CASCADE, others must be added there.
    The frontend has no router yet (T4 adds one); `src/test-setup.ts` now unmounts after each test.
  - **Checked.** Backend 33 tests (Google faked, plus the real ID-token verification against a local
    RSA key), frontend 8 tests, ruff, oxlint, `tsc`, build; migrations from an empty database. In the
    running environment (no Google credentials yet): landing page; **Sign in with Google** comes back
    with "not set up in this environment"; with a session created in the database the header shows
    the user, survives a reload, and **Sign out** deletes the session row.
  - **Left for the user:** the real Google sign-in. After the Google setup, put `GOOGLE_CLIENT_ID`,
    `GOOGLE_CLIENT_SECRET` and `ALLOWED_EMAILS` in the main checkout's `.dev/secrets.env`, run
    `/dev-start` here (it restarts the backend), then sign in at http://localhost:5201, reload, and
    sign out.

### T2 — Recipes in the database and the import command

- **Status:** todo
- **Depends on:** T1
- **Goal:** `recipes` and `recipe_images` tables (one migration) and
  `uv run cepi import-recipes <folder> --owner <email>` as described in Solution → Import command:
  schema validation, "1 hr 15 min" parsed to minutes, upsert by slug, photo stored, summary printed.
- **Done when:** tests cover a valid import, a re-import that changes nothing, an invalid recipe
  skipped with a reason, an unknown owner refused, ingredient groups kept, and time parsing
  ("0 min", "45 min", "1 hr", "1 hr 15 min"). Run against the main checkout's `recipes/` for the user
  it reports 16 created; a second run reports 0 created.
- **Notes:**

### T3 — Gallery page

- **Status:** todo
- **Depends on:** T2
- **Goal:** `GET /api/recipes` and `GET /api/recipes/{id}/image` (owner only, `ETag`,
  `Cache-Control: private`), and the gallery replacing the empty page: responsive card grid with
  photo or placeholder, title, description, total time, tags; search by title and tag filter in the
  browser.
- **Done when:** backend tests show a user gets only their own recipes, another user's image is 404,
  and a matching `If-None-Match` gets 304. Frontend tests cover cards, search, tag filter and the
  placeholder. In the running environment the gallery shows all 16 imported recipes with photos.
- **Notes:**

### T4 — Recipe detail page

- **Status:** todo
- **Depends on:** T3
- **Goal:** `GET /api/recipes/{slug}` (the schema's shape plus id and image URL; 404 for missing or
  someone else's) and the page `/recipes/<slug>`: photo, servings, prep and cook time, ingredients
  with group headings, numbered steps, notes (hidden when empty), and **Back** to the gallery. Cards
  in the gallery link to it; a direct link or reload of the URL works.
- **Done when:** backend tests cover found, missing and another owner's recipe. Frontend tests cover
  grouped and flat ingredients and a recipe without notes. In the running environment clicking
  "Creamy Garlic Prawn Linguine" shows its 10 ingredients, 8 steps and 3 notes.
- **Notes:**
