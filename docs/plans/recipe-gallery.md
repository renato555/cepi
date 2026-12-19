# Epic: Recipe gallery with Google sign-in

Status: review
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
   now shows all their recipes as cards with photo, title, short description and total time.
3. The user clicks a card and reads the full recipe: photo, servings, times, ingredients (with their
   groups), numbered steps and notes; **Back** returns to the gallery.
4. The user closes the browser, comes back days later and is still signed in; **Sign out** ends it.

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
  times, servings, image URL).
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
  of cards with a recipe count; no search or filters (see Decisions). A recipe without a photo
  gets a neutral placeholder.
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
- [x] The user's 16 existing recipes are in the database and shown in the gallery with photos.
- [x] Clicking a card opens its detail page with ingredients (groups kept), steps and notes.
- [x] Running the import twice changes nothing the second time; an invalid recipe is reported and
      skipped.
- [x] Another user's recipes and photos are not reachable (tested at the API).
- [ ] A Google account not on the allowlist is refused and no user row is created.
- [x] Migrations create users, sessions and recipes from an empty database.
- [x] Backend and frontend tests pass.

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
- 2026-12-19 — Tags → removed after review (39 tags, most used once: little signal): not in the
  database, API or UI. Migration 0003 was edited in place (the epic is not on `master` yet). The
  recipe files keep their tags; the import validates them but ignores them.
- 2026-12-19 — Search → removed from the gallery after review: with 16 recipes the grid is enough.

## Open questions


## Deferred

- Tags (column, filter, UI) and search, when there is a need.

## Review

2026-12-19, by the `/build-epic` orchestrator, in the running `recipe-gallery` environment
(http://localhost:5201).

**Built:** T1 Google sign-in, T2 recipes tables and `cepi import-recipes`, T3 gallery, T4 detail
page. On `master` the epic is two commits: "Google sign-in" (T1) and "Recipes and gallery" (T2–T4
and the changes after review).

**Tests:** backend 74 passed, Ruff clean; frontend 32 passed (20 runs in a row, no failure), oxlint
clean, build OK. One frontend test was flaky at first (page title read before its effect ran);
fixed with `waitFor`.

**Checked against the running app and database** (throwaway users, deleted afterwards; dev database
left empty):
- Migrations build `users`, `sessions`, `recipes`, `recipe_images` in a new empty database.
- Import of the user's folder: created 16; second run created 0, updated 0, unchanged 16; a broken
  recipe is reported and skipped while the valid one next to it still imports.
- API: 16 cards, 15 with photos (the hot sauce board has none); the linguine detail has 10
  ingredients, 8 steps, 3 notes; a second user gets an empty list and 404 for the first user's
  recipe and photo; no session → 401; sign-out ends the session.
- Browser: landing page signed out; gallery with tag bar and cards; tag "pasta" → 4 of 16, kept in
  the URL; card → detail page with photo, servings, times, ingredients, numbered steps, notes and
  the recipe as tab title; Back → `/?tag=pasta`; Sign out → landing page, still signed out after
  reload.

**After review:** tags were removed from the database, API and UI, and search from the gallery
(see Decisions). Tests after that: backend 74 passed, Ruff clean; frontend 26 passed, oxlint clean,
build OK.

**Not verified yet (needs the user's Google setup):** a real Google sign-in, staying signed in
after a real sign-in, and refusal of a real non-allowlisted account. Their logic is covered by
backend tests with Google faked, and signed-in screens were checked with a session made in the
database. These three criteria stay open until the user tries them.

**Known limits, for later epics:** opening a `/recipes/<slug>` link while signed out lands on the
gallery after sign-in, not on that recipe; whatever hosts the built frontend must serve
`index.html` for `/recipes/*`; the backend's auto-reload also watches `.venv`.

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

- **Status:** done
- **Depends on:** T1
- **Goal:** `recipes` and `recipe_images` tables (one migration) and
  `uv run cepi import-recipes <folder> --owner <email>` as described in Solution → Import command:
  schema validation, "1 hr 15 min" parsed to minutes, upsert by slug, photo stored, summary printed.
- **Done when:** tests cover a valid import, a re-import that changes nothing, an invalid recipe
  skipped with a reason, an unknown owner refused, ingredient groups kept, and time parsing
  ("0 min", "45 min", "1 hr", "1 hr 15 min"). Run against the main checkout's `recipes/` for the user
  it reports 16 created; a second run reports 0 created.
- **Notes:**
  - **Built.** `Recipe` and `RecipeImage` in `cepi_api/models.py`, migration `0003` (unique
    `(owner_id, slug)`, `ingredients` JSONB, `instructions`/`notes` text
    arrays, `notes` empty when the recipe has none). `cepi_api/recipe_import.py`: `parse_minutes` /
    `format_minutes` ("1 hr 15 min" ↔ 75), `read_recipe_folder` (validates with `jsonschema` against
    the repo's `recipes/recipe.schema.json`), `import_recipes(session, folder, owner_email)`.
    `cepi_api/cli.py` is the `cepi` console script (`[project.scripts]`), so `uv run cepi
    import-recipes <folder> --owner <email>` works in `app/backend`. New dependency `jsonschema`.
  - **Choices within the plan.** An upsert only writes what differs, so a re-run changes nothing,
    not even `updated_at`; the summary therefore has a fourth count, *unchanged* ("Created 0,
    updated 0, unchanged 16, skipped 0."). Skipped (with the reason) are: a folder name that isn't a
    lowercase hyphenated slug, no `recipe.json`, invalid JSON, every schema error, a time that
    isn't like "45 min" / "1 hr 15 min", and a photo over 5 MB or not really JPEG/PNG/WebP (the
    content type is taken from the bytes, not the extension). Photo order: `image.jpg`, `.png`,
    `.webp`. The import never deletes: recipes missing from the folder, and a stored photo whose
    folder has none, are kept. The owner is found by email, case-insensitively. Exit code 1 when
    anything was skipped or the owner/folder is missing. `recipes.owner_id` cascades on user
    delete (deleting a user deletes their recipes and photos).
  - **For the next tasks.** Query recipes with `Recipe.owner_id == user.id` (the unique index
    serves it). `Recipe.image` is a lazy relationship to the bytes: for the gallery list, check
    for a photo without loading it (e.g. an `exists()` / outer join on `recipe_images.recipe_id`, or
    select `RecipeImage.updated_at` only). `RecipeImage.updated_at` changes only when the bytes
    change, so it can be the ETag. Show times with `recipe_import.format_minutes`. Rebuild the
    schema shape by leaving out `notes` when it is empty. In tests, create recipes with
    `import_recipes` on a `tmp_path` folder (`tests/test_recipe_import.py` has `recipe_json` and
    `write_recipe` helpers) or directly as `Recipe` rows; `conftest.py` now also truncates
    `recipes, recipe_images`. The user's folder has 16 recipes but only 15 photos:
    `volim-ljuto-hot-sauce-tasting-board` has no `image.jpg`, so the gallery shows the placeholder
    for it (T3's "all 16 with photos" really means 15 photos + 1 placeholder unless a photo is
    added).
  - **Checked.** Backend 58 tests (25 new: times, valid import with groups and photos, re-import
    unchanged incl. `updated_at`, update in place, 9 kinds of invalid recipe skipped with reasons,
    unknown owner, same slug for two owners, CLI output and exit codes), ruff, `alembic check` (no
    drift), `0003` downgrade + upgrade. Against the main checkout's `recipes/` in this environment's
    database, for a throwaway user: first run "Created 16 … skipped 0", second run "Created 0,
    updated 0, unchanged 16"; 15 photos; "Creamy Garlic Prawn Linguine" has 10 ingredients, 8 steps,
    3 notes. The throwaway user and its recipes were deleted again (the database is empty).
  - **Left for the user:** after your first Google sign-in in this environment, import your recipes
    (from the worktree root; use the email you sign in with):
    `cd app/backend && uv run cepi import-recipes /home/rjurisic/Desktop/github/cepi/recipes --owner <your Gmail address>`

### T3 — Gallery page

- **Status:** done
- **Depends on:** T2
- **Goal:** `GET /api/recipes` and `GET /api/recipes/{id}/image` (owner only, `ETag`,
  `Cache-Control: private`), and the gallery replacing the empty page: responsive card grid with
  photo or placeholder, title, description, total time, tags; search by title and tag filter in the
  browser.
- **Done when:** backend tests show a user gets only their own recipes, another user's image is 404,
  and a matching `If-None-Match` gets 304. Frontend tests cover cards, search, tag filter and the
  placeholder. In the running environment the gallery shows all 16 imported recipes with photos.
- **Notes:**
  - **Built.** Backend: `cepi_api/recipes.py` (router `/api/recipes`, registered in `main.py`).
    `GET /api/recipes` returns `RecipeCard`s, sorted by title case-insensitively, with fields
    `id, slug, title, description, servings, prep_time, cook_time, total_time, tags, image_url`
    (times via `format_minutes`; `image_url` null without a photo). It selects columns only plus
    `RecipeImage.updated_at` through an outer join, so it never loads photo bytes.
    `GET /api/recipes/{id}/image` is scoped to the owner (join on `recipes.owner_id`). It reads
    `updated_at`/`content_type` first, answers 304 on a matching `If-None-Match` (weak comparison,
    lists and `*`), and only then loads the bytes. A bad UUID, another owner's recipe and a recipe
    without a photo are all 404, and so is a 304 attempt on another owner's photo. Frontend:
    `api.ts` (`RecipeCard`, `fetchRecipes`, `SignedOutError` on 401); `Gallery.tsx` (loading, error,
    "No recipes yet", then the grid); styles in `index.css`.
  - **Choices within the plan.** The image URL carries the photo's version
    (`/api/recipes/{id}/image?v=<updated_at in µs>`, the same value as the ETag), so the response is
    `Cache-Control: private, max-age=31536000`: a new photo gets a new URL, and the browser doesn't
    ask again for the old one. The URL also works without `?v`. Search matches the title only. It
    ignores case, accents and punctuation, and every word must match ("pan seared" finds
    "Pan-Seared …"). Tag filter: one tag at a time, toggled by a chip in the tag bar or a tag on a
    card, combined with the search. The bar sorts tags by how many recipes use them and shows the
    top 12 (`TOP_TAGS`) plus **More tags (n)**, because the user's recipes have 39 tags, most used
    once; a selected tag always stays visible. A count line ("5 of 16 recipes") with **Clear
    filters**, and "No recipes match" when nothing is left. Photos are `loading="lazy"` with
    `alt=""`, since the title is right below. The placeholder is `role="img"` named "No photo". If
    `/api/recipes` answers 401, `Gallery` calls `onSignedOut` and `App` shows the landing page
    (`App` passes a `useCallback`, because the callback is an effect dependency).
  - **For the next task (T4).** Cards are `<article class="recipe-card">` in a `<ul
    class="recipe-grid">`, and their tags are `<button>`s (they filter). So don't wrap the whole card
    in an `<a>` (a button inside a link is invalid). Link the title instead, and if the whole card
    should be clickable, stretch the link with a positioned `::after` and lift the tag buttons above
    it (`position: relative; z-index: 1`). Search and tag state live in `RecipeGrid`'s `useState`.
    With a router, Back from the detail page remounts the gallery and the filters reset. Move them
    into the URL (`?q=&tag=`) if they should survive. The card fetch is in `Gallery`'s effect.
    Reuse `image_url` from the card list for the detail photo, or build it with
    `recipes.image_url()`. Backend tests for the API are in `tests/test_recipes_api.py`
    (`make_user`, `make_recipe`, `signed_in_client` helpers). Frontend tests stub `fetch`;
    `App.test.tsx`'s `fakeApi` now also answers `/api/recipes` (empty).
  - **Checked.** Backend 68 tests (10 new: list scoped to the owner with all card fields and the
    photo/no-photo URL, case-insensitive order, 401s, image with ETag and private caching, 304 for
    `If-None-Match` as exact/weak/list/`*`, a new photo gives a new ETag and URL, another owner's
    image 404 even with its ETag, 404 for no photo / unknown id / bad id), ruff check and format.
    Frontend 18 tests (10 new: cards, placeholder, search, tag bar, card tags, More tags,
    empty, API error, 401 → landing), oxlint, `tsc`, build. In the running environment (throwaway
    user, the main checkout's 16 recipes imported, signed in with a session made in the database):
    16 cards, 15 photos loaded and the placeholder on "Volim Ljuto Hot Sauce Tasting Board"; "tuna"
    → 3 of 16; tag "vegetarian" → 5; through the Vite proxy the photo has its ETag and private
    caching, revalidation answers 304, and after a reload the photos come from the browser cache.
    The phone width shows one column. The throwaway user (with its session, recipes and photos) was
    deleted again; the dev database is empty.
  - **Left for the user:** nothing new beyond T1/T2 (Google setup, then the import for your own
    account); after that, the gallery at http://localhost:5201 shows your recipes.

### T4 — Recipe detail page

- **Status:** done
- **Depends on:** T3
- **Goal:** `GET /api/recipes/{slug}` (the schema's shape plus id and image URL; 404 for missing or
  someone else's) and the page `/recipes/<slug>`: photo, servings, prep and cook time, ingredients
  with group headings, numbered steps, notes (hidden when empty), and **Back** to the gallery. Cards
  in the gallery link to it; a direct link or reload of the URL works.
- **Done when:** backend tests cover found, missing and another owner's recipe. Frontend tests cover
  grouped and flat ingredients and a recipe without notes. In the running environment clicking
  "Creamy Garlic Prawn Linguine" shows its 10 ingredients, 8 steps and 3 notes.
- **Notes:**
  - **Built.** Backend: `GET /api/recipes/{slug}` in `cepi_api/recipes.py` returns `RecipeDetail`:
    the schema's fields (`title, description, servings, prep_time, cook_time, tags, ingredients,
    instructions, notes`) plus `id`, `slug` and `image_url` (the same versioned URL as the card,
    null without a photo). `notes` is left out when empty (as in the schema); `ingredients` keeps
    strings and `{group, items}` exactly. Owner-scoped by `(owner_id, slug)`; missing or someone
    else's is 404 `{"detail": "Not found"}`. It selects `RecipeImage.updated_at` through an outer
    join, never the photo bytes. Frontend: new dependency `react-router` (8.x); `App.tsx` wraps the
    signed-in part in a `BrowserRouter` with routes `/` (gallery), `/recipes/:slug`
    (`RecipeDetail.tsx`) and a "Page not found" for anything else; the header's **CEPI** links to
    `/`. `api.ts` has `RecipeDetail`, `fetchRecipe` and `NotFoundError`. The photo/placeholder moved
    into `RecipePhoto.tsx`, shared by cards and the detail page.
  - **Choices within the plan.** The detail page shows the photo beside title, description,
    servings/prep/cook and tags (stacked on a phone), then ingredients next to numbered steps, then
    notes. Ingredient groups get a heading each; plain lines next to each other share one list
    without a heading, so mixed lists keep their order. The page title becomes "<recipe> · CEPI".
    Tags on the detail page link to the gallery filtered by that tag (`/?tag=…`). A card's title is
    the link, stretched over the whole card with `::after`; the card's tag buttons sit above it and
    still filter. The gallery's search and tag now live in the URL (`/?q=…&tag=…`, replaced, not
    pushed, per keystroke), so they survive Back and a reload. **Back**: opened from a card it goes
    back in history (search, tag and scroll position as they were; the scroll position is kept in
    `sessionStorage` for that one return); opened from a direct link or reload it is a link to `/`.
    An unknown or someone else's slug shows "Recipe not found" with **Back**.
  - **For the final review.** Signing in still lands on `/`: opening a `/recipes/<slug>` link while
    signed out shows the landing page, and after sign-in you are on the gallery, not that recipe
    (fine for now; returning to the link would need the login route to carry a safe `next` path).
    Direct links work in dev because Vite serves `index.html` for unknown paths; whatever hosts the
    built frontend later needs the same SPA fallback for `/recipes/*`. The browser pane in the
    desktop app changed the case of the first letter of a cookie set with `document.cookie`
    (`Z6…` arrived as `z6…`), so a hand-made session for browser checks should start with a
    lowercase letter; real sign-in sets the cookie from the server and is not affected.
  - **Checked.** Backend 74 tests (6 new: 401, full shape with groups/notes/photo URL, no notes
    or photo, missing and wrong-case slug, another owner's recipe 404, the same slug for two
    owners), ruff check and format. Frontend 32 tests (14 new: flat and grouped ingredients in
    order, no notes, facts and tags, not found, error, 401, Back from the gallery and from a direct
    link; filters in the URL both ways and the card link; in `App`, card → detail → Back with the
    search kept, a direct link, an unknown path), oxlint, `tsc`, build. In the running environment
    (throwaway user, the main checkout's 16 recipes imported, signed in with a session made in the
    database): tag "pasta" → clicking the linguine card's photo opens
    `/recipes/creamy-garlic-prawn-linguine` with the photo, 2 servings, 10 min / 20 min,
    10 ingredients, 8 numbered steps and 3 notes; **Back** returns to `/?tag=pasta` (4 of 16).
    From further down, Shakshuka (4 ingredient groups) and Back returns to the same scroll
    position. A tag on a card still filters. A direct load and a reload of
    `/recipes/volim-ljuto-hot-sauce-tasting-board` show it (groups, placeholder, 7 steps,
    6 notes), and Back goes to the gallery; an unknown slug shows "Recipe not found"; the phone
    width is one column without sideways scrolling. The throwaway user (with its sessions,
    recipes and photos) was deleted again; the dev database is empty.
  - **Fixed after review:** the detail page sets `document.title` in an effect, so the title checks
    in `RecipeDetail.test.tsx` now wait for it (`waitFor`); it failed 2 of ~16 runs before, and
    passed 20 of 20 in a row after.
  - **Left for the user:** nothing new; after the Google setup and your import, click any card at
    http://localhost:5201.
