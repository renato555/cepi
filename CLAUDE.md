# CEPI — What to Eat & Buy

## What is CEPI?

CEPI knows what a household cooks, likes and usually buys, so that deciding what to eat and buying for it is easy. It is
a web app and an MCP, so that Claude can do the same in a conversation. How Claude suggests meals is in the MCP's
instructions, so that every Claude app does it; there are no skills for it. Store MCPs in `store-mcps/` let Claude
search a grocery shop and fill its cart; nothing here needs one.

The MCP is a standard one, for any AI app that supports MCP, such as Claude or ChatGPT. Where this file says Claude, it
means whichever the person uses. What people read in the app says "your AI assistant" and names a product only to
explain how to connect it; the MCP's instructions name none.

Core goals:
- Make **what to eat now** easy to decide, from recipes and preferences
- **Minimize time in the market** with one list of what is needed
- Keep recipes in a consistent, searchable format in the app's database

The CEPI web app and the CEPI MCP, which gives Claude the person's recipes, preferences and groceries, live in
`app/` (see **App** below). CEPI itself calls no language model: the thinking is Claude's, through the MCP,
and generated photos are the only paid AI in it. It has no meal plan and no food log on purpose: people decide
on the go what to eat and shop about once a week.

---

## Recipes

Recipes live only in the app's database. There are no recipe files. The web app shows them (gallery and
detail page) and is where they are corrected, shared and deleted: **Edit**, **Share** and **Delete** on a
recipe's page. It has no way to add one; that is what the CEPI MCP is for.

A recipe belongs to one person, and only they change it. Their household reads it, and with **Share** anyone
can, by a public link that can be turned off. A reader who is signed in can **save a copy**, which is their
own recipe from then on. Every way to read a recipe or its photo goes through `can_read` in
`cepi_api/recipes.py`, a link's token in `cepi_api/sharing.py`, or being public to everyone who uses CEPI.

**Public recipes** (`cepi_api/public.py`) are CEPI's own, nobody's in particular, for everyone who uses CEPI to read and
save a copy of; visitors can't. They are how people see what is possible; new accounts start empty, because Claude
takes what is in them as their taste. Each dish has a version in English and one in Croatian, and people get only the one
in the language of their app, whichever version's address they open. They are on the same Recipes page: a switch shows
the household's, just one's own (the same for someone who lives alone) or the public ones (`/recipes?public`). An empty
Recipes page says how to start with an AI assistant (`StartGuide.tsx`) and shows a few.

Only who runs CEPI writes public recipes, with the command `python -m cepi_api.collection` (`check`, `import`, `export`,
`remove`); the app can't. To correct one, export, change both versions and import again. It refuses a dish whose versions
differ in more than words. Photos of them are generated with it too (`generate-photos`), one for both versions. The steps for the server are in `deploy/README.md`.

**Visitors**, who aren't signed in, see only the home page, at every address, and signing in leads to that address.
Whoever is signed in opens it with the logo, at `/home`; `/` leads them to their recipes.
Only the privacy page opens too, and what someone sent them: an invite link, and a recipe behind its link. Nothing leads them to a page they
can't open.

People who cook together form a **household**: one sends the other an invite link from the Groceries page (see
**Who gets in**), and they accept in the app. That page shows who is in it, and there members are added, removed or leave. Its members read all
of each other's recipes, in one list with a switch to just one's own, and their Claudes
read each other's preferences; changing stays with the owner. Everyone is always in exactly one household, alone at
first (`users.household_id`), and the groceries belong to it. Whoever joins uses the household's: their own
groceries are deleted, and the app says so before they accept; only what is usual for them, and the shop sections
they chose, are added to the household's. Whoever leaves starts with none. Recipes and preferences always stay the
person's own. Only `cepi_api/households.py` changes who is in which, under its lock.

**Who gets in** has one rule, `has_access` in `cepi_api/access.py`, for signing in, sessions and the MCP: whoever used an
invite link, for good (`users.let_in_at`), and whoever is in `ALLOWED_EMAILS`, while they are. Having an account isn't
enough. Anyone who uses CEPI makes invite links, as many as they like, each for one person and 7 days
(`cepi_api/invite_links.py`): in Settings one that only lets into CEPI, with **Add member** on Groceries one that also
invites to the household. Nobody joins a household without accepting there. Only a completed sign-in uses a link, or
someone who is signed in already and asks for the household's invitation; opening it doesn't. The token is after the `#` of
`/invite#…`, so that it is never sent in an address, and goes on in request bodies; only its hash is stored, so a link
can't be shown again. Whose link let someone in is kept with their account (`users.invited_by_id`), only for who runs
CEPI: `python -m cepi_api.guests` lists it. Whether a link was used, cancelled, too old or never there is not told.

**Deleting an account** (`cepi_api/account.py`, in Settings) deletes the person and all that is theirs, at once. The
household's groceries stay while someone else is in it. The privacy page (`Privacy.tsx`, its texts under `privacy`) says
what CEPI keeps, who sees it and what is in the browser: a change to any of that changes the page too.

**Languages:** the app is in English and Croatian. `users.language` says which for an account, a cookie for a
visitor who chose, else the browser; the switch is in Settings and, as flags, at the top of the visitors' pages, and a new account gets the
one its sign-in page was in. A recipe has its own `language`: its title, items, notes and steps are in it, and its lines
are written the way that language does ("200 g flour", "Brašno, 200 g"). Claude writes new recipes and grocery names in
the person's language unless they ask for another. Nothing is translated by CEPI, and "onion" and "luk" are two items.
Public recipes are the exception: they are written in both (see above).

A recipe's address is `/recipes/<readable title>-<code>`; only the code counts (`cepi_api/addresses.py`).

`RecipeContent` in `app/backend/src/cepi_api/saving.py` defines what a recipe is and how to write one;
the functions next to it do every write. An ingredient line is only fields (amount, unit, item, note,
optional); the frontend writes the line the cook reads from them (`app/frontend/src/line.ts`).

A recipe without a photo can get one generated from its content, by its owner, on its page, under **Edit**
or through the MCP (`generate_photo`), 30 a month per person. It costs money, so only when the user asked
for it or said yes. A photo that is there is never replaced; uploading and removing one happens under
**Edit**.

A recipe can have nutrition: calories, protein, carbs and fat per serving, all four or none. It is always
Claude's or the person's estimate; CEPI never makes one, and nothing is made up for a recipe without it. Every
save follows one rule (`_change_nutrition` in `saving.py`): values that stay the same while the ingredient
lines or servings change are marked outdated until someone changes or confirms them; a save that doesn't
mention them keeps them.

A recipe can say which meals it suits: breakfast, lunch, dinner, snack (`cepi_api/meals.py`); several, or none when
nobody said. Claude or the person chooses them; CEPI never guesses, and a save that doesn't mention them keeps
them. They are not on the public page of a shared recipe. There are no free tags, cuisines or diets. The Recipes
page filters by one meal and by Quick (at most 20 min), Light (at most 450 kcal) and High protein (at least 30 g),
which follow from the recipe's numbers and are not saved: `app/frontend/src/recipe-filters.ts` has the limits. The
filters are in the address. Recipes that lack what a filter asks about are left out and counted in a line.

**The CEPI MCP** (server name `cepi`) has 12 tools, one of them only for a button. `get_overview` reads what a
suggestion needs in one call: everyone's preferences and the groceries, what is usual included. The others find, read,
add and change recipes (`search_recipes` filters by words, time, meal, calories, protein and what is missing;
`update_recipe` changes only the parts that are sent, meals and nutrition included), show them and start generated
photos; change the person's preferences, one markdown text that the app's Settings page edits too; and change the
household's groceries. It can't delete or share recipes. It also reads the recipes and preferences of the other members
of the person's household, and says whose they are, but can't change them. Public recipes it finds only when asked for
them (`public` in `search_recipes`), so that they are never taken for the person's taste. `save_copy` makes a public or
a member's recipe the person's own. What it tells Claude at the start (`_INSTRUCTIONS` in `cepi_api/mcp_server.py`) is
cut off at 4,096 characters. Create or change something only when the user asked for it, then give the link. The MCP's
address and links to how AI apps add it are on the Settings page (click your name in the app). Without it a recipe
agreed in a conversation stays there.

`show_recipes` puts up to 8 recipes into the conversation as cards with their photos, in AI apps that support MCP Apps;
others get the text. The photos are small copies in the answer's `_meta`, which the model doesn't get, and must stay
within `MAX_CARD_PHOTOS`: Claude shows no cards when an answer is too long.

`show_checklist` is for going through what to buy before an order or a shop: what is on the groceries, what recipes
that weren't added yet need besides, and what is usual, to untick what is at home and tick what is needed. Its button
calls `save_checklist`, which apps keep from the model; it adds by the rules of a recipe's page (`grocery_needs.py`)
and removes what was unticked, unless more of it was needed since. A checklist is saved once (`used_checklists`), so
that a second press, or an old conversation, changes nothing. Only a recipe's ingredients go on the groceries without
it: `recipes` in `update_groceries`, which leaves out what a recipe's page wouldn't select.

What these look like is in `cepi_api/cards/`: a page for each, and what they share, which `_page` puts into them,
because an AI app gets one file. They have CEPI's look, the colour of the day included, and their texts are in them. The
font and the picture of the groceries come from CEPI's address (`/fonts`, `/art`); an app that refuses to load them shows
the pages without.

Recipe content (titles, ingredient lines, photos), preferences, what is in the groceries, the email addresses
households invite, and the tokens of share and invite links never go into git or logs.

---

## Groceries

What the household has to buy, on the app's **Groceries** page, made for a phone in the shop, or through Claude
(`get_overview`, `update_groceries`). An item goes by its name, written like a recipe's `item`, and is there once,
with one amount per unit (they add up, never converted), an optional note and a shop section. CEPI finds the section
by the name; one that someone chooses is remembered for that name (`item_sections`). For an item it doesn't know, the
page asks when it is added by hand. Groceries know no products, prices or stores, and CEPI doesn't know what is at
home: nobody would keep that up to date.

Next to those is what is **usual**: names of what the household always wants to have (`usual_items`), nothing else.
Buying or removing an item doesn't change that. In the **Usual** part of the page they are added by name, put on what
is to buy, and taken off; the form that edits an item has it too. There is no limit to them.

The page is filled from recipes, from what is usual and by hand; then what is at home after all is ticked off or
removed. A recipe's page shows first what the recipe needs, to untick what the household has. What was left out is
remembered (`left_out_items`), such as salt, and isn't selected the next time, until someone selects it; neither is
what is optional. Unticking something in the checklist of a conversation counts as leaving it out, too. Adding a recipe
again adds it again.
A tick means bought, or at home already. The item stays in sight under **Done** for a few hours, and unticking brings
its amounts back; then it is gone. That it was ticked off is kept, with the amounts and when (`bought_items`), so that
CEPI can later suggest what is bought again and again as usual; nothing reads it yet. Unticking takes that back, and
removing an item without a tick isn't buying it. Claude says what was bought with `bought` in `update_groceries`.

`cepi_api/groceries.py` has the rules, the routes and every write, `cepi_api/grocery_needs.py` what a recipe
needs, `cepi_api/sections.py` the built-in table of sections, with the Croatian names in `sections_hr.py`
(only "paprika" depends on the reader's language). Every change takes `households.hold_household_alone`
first, so that it lands in the household the person is in at that moment and other changes to that household's things
wait; use that for anything else a household will own. An item's `version` goes up when more of it is needed; a tick
names the item's id and version, so one that arrives late can't hide that. The page keeps ticks in the browser until
they are sent (`app/frontend/src/groceries-store.ts`).

For an order, start with the recipes to cook and ask what of them is at home, then go through the usual items that
aren't to buy and ask which are needed. Change them when the user says what changed or agrees. A filled cart is not
bought yet.

---

## Stores

Each store MCP lives in `store-mcps/<store>/`. People host it themselves and connect it to Claude; see the store's
`README.md`. Konzum's can run on CEPI's server, at `/konzum-mcp` (`deploy/README.md`), and serve several accounts: the key
in a request decides whose cart and orders it uses (`RequireKey` in its `server.py`). What was read with a token is never
shared between them. CEPI itself knows nothing of shops or their tokens.

| Store | Folder | MCP server name |
|---|---|---|
| Konzum | `store-mcps/konzum/` | `konzum` |
| Tommy | `store-mcps/tommy/` | `tommy` |

When working with store data:
- Product names are Croatian. Translate ingredient names before searching
- Search for all ingredients in one call where the tool allows it
- Prices are in EUR
- For the household's groceries, read what is to buy from CEPI, show the products with prices, and fill the cart after
  a yes
- Never place an order. The user checks out in the store's own app or site

---

## Folder Structure

```
cepi/
├── .claude/
│   └── skills/                     # Project skills (Claude Code slash commands)
│       ├── nanobanana/             # /nanobanana — Gemini image generation (needs GEMINI_API_KEY)
│       ├── dev-start/              # /dev-start — run the app; create, list, stop, delete environments
│       │   ├── SKILL.md
│       │   └── cepi_env.py         # Does the work: worktrees, ports, databases, processes
│       ├── plan-epic/              # /plan-epic — write the spec for an epic, then its tasks
│       │   ├── SKILL.md
│       │   └── template.md
│       ├── build-epic/SKILL.md     # /build-epic — build an epic, one session per task
│       └── finish-epic/SKILL.md    # /finish-epic — land an approved epic on master and clean up
├── app/
│   ├── backend/                    # FastAPI + SQLAlchemy + Alembic (uv project, package cepi_api)
│   └── frontend/                   # Vite + React + TypeScript (npm)
├── deploy/                         # Production: compose file, Caddyfile, README.md with the steps
├── docs/
│   ├── development.md              # For people: CEPI on their own computer, to try or change it
│   └── plans/                      # Epic plans (specs + tasks), one file per epic
├── store-mcps/                     # Store MCP servers (Konzum, Tommy)
├── README.md                       # For people: what CEPI can do and how to start using it
└── CLAUDE.md
```

---

## App

| Part | Stack | Tests |
|---|---|---|
| `app/backend` | Python 3.13+, FastAPI, SQLAlchemy 2 (sync) + psycopg 3, Alembic, uv, Ruff | `uv run pytest` |
| `app/frontend` | React, TypeScript, Vite, oxlint, npm | `npm test` (Vitest + Testing Library) |
| Database | PostgreSQL 17 in Docker (`cepi-postgres`, port 5433) | own `_test` database per environment |

- The frontend calls the backend under `/api`; in development Vite proxies it.
- The look is "the colour of the day": the page takes its colour from the photo of the dish in front, or from the
  weekday (`tint.ts`), and all styles are in `index.css`, on the variables at its top. Menus, dialogs and dropdowns
  exist as components (`Menu.tsx`, `Modal.tsx`, `Combobox.tsx`); use those. A field that can suggest something is a
  `Combobox`, at once (`atOnce`) where that helps. Nothing is loaded from other sites but Google's profile
  pictures, and the pictures and the film in `public/art/` are of made-up dishes and of some of CEPI's own public
  recipes, a few of whose names are in the texts: the one exception to keeping recipe content out of git.
- Every text a person sees is in `app/frontend/src/texts/`, in `en.tsx` and `hr.tsx`, never in a component (but for the
  pages the MCP shows); a text
  missing in Croatian fails the build. Components take them with `useTexts()`. Croatian says "ti", uses one word per
  thing (listed at the top of `hr.tsx`), never inflects a name or value that is filled in, and doesn't assume
  anyone's gender. The backend sends no texts for people: a refusal is a code with values (`cepi_api/refusals.py`),
  and `problems.ts` finds its text. Its English messages are for Claude. New pages have to fit 360 px in Croatian.
- The MCP (`cepi_api/mcp_server.py`) and the OAuth sign-in for it (`cepi_api/oauth.py`) are part of the
  backend, at `/mcp` on the frontend's address. A new path of theirs goes into `PATHS` there and into the
  proxy in `vite.config.ts`. The tools call the same functions as the API's routes.
- Generated photos: `cepi_api/generation.py` has the rules (quota, state, the image request) and makes them
  in the background; `cepi_api/gemini.py` is the only code that talks to Google's image model. Without
  `GEMINI_API_KEY` the app doesn't offer them. The model (`GEMINI_IMAGE_MODEL`) and the quota
  (`PHOTOS_PER_MONTH`) are settings. Tests use a fake model and never call Google.
- Request limits (`cepi_api/limits.py`), counted in memory per process: registering apps and signing in by address,
  photo uploads by person. The address is uvicorn's: it believes `X-Forwarded-For` only from the proxies in
  `FORWARDED_ALLOW_IPS` (by default this computer), and Vite sets it in development. In production every proxy in front
  must be named there, never `*`, which lets visitors make an address up; the outermost must replace the header or add
  the address it sees at the end. If visitors' addresses don't arrive, all would count as one; the backend logs a
  warning.
- Production is three containers on one server (`deploy/README.md`): Caddy, the backend as one process, PostgreSQL;
  the Konzum MCP can be a fourth.
  Caddy sets the security headers: something loaded from another site has to be in its Content-Security-Policy. A new
  path of the backend goes into the `Caddyfile` too, and a new setting into `compose.yaml` and `.env.example`.
- Settings come from environment variables; in development from the generated `.dev/env`.
- Models go in (or are imported from) `cepi_api/models.py`. Schema changes are Alembic migrations in
  `app/backend/migrations/versions/` (`uv run alembic revision --autogenerate -m "..."`).

## Dev environments

Every worktree is a dev environment with its own branch, running backend and frontend on its own
ports (backend `8100+slot`, frontend `5200+slot`) and its own databases (`cepi_<env>`,
`cepi_<env>_test`). The main checkout is `main` (slot 0); others live in `.worktrees/<env>`, usually
one per epic on branch `epic/<slug>`. The `/dev-start` skill runs and manages them; its `cepi_env.py`
does the work and keeps a git-ignored registry in `.dev/environments.json`.

- `/dev-start` starts the stack in the current worktree (also applies new dependencies and migrations).
- Secrets (Google OAuth client, `ALLOWED_EMAILS`, `GEMINI_API_KEY`) go in the git-ignored
  `.dev/secrets.env` of the main checkout; `/dev-start` copies them into each environment's `.dev/env`.
  Never commit them. Tests fake Google and Gemini and don't need them.
- `/dev-start create|list|start|stop|logs|delete <name>` manages environments, usually from one
  long-running "environments" session in the main checkout. `delete` always shows a dry run and asks
  first.

---

## Preferences

A person's preferences are what Claude remembers about them: what they like and can't eat, who eats, how they shop
and cook. They are one text that the person reads and corrects in Settings. Claude offers to add what lasts and saves
it after a yes; they go before the general advice in the MCP's instructions. The household's Claudes read
them, so body details and other private things stay out.

Who the meals are for and any dietary needs are personal, so they are not stored in this repository.
They are in the user's CEPI preferences (`get_overview`), next to those of the others in their
household. Use what you know about the user besides, and
ask when it is not clear.

---

## Project Conventions

Skills always live in their own folder under `.claude/skills/<name>/`, even if the folder contains only a single
`SKILL.md` file. Never create a flat skill file directly in `.claude/skills/`.

Commit messages are one short line: at most ~50 characters, imperative, e.g. `T2: Recipe tables and
import`. No body and no `Co-Authored-By` trailer; the details belong in the code, the plan or the
conversation. Commits use the repository's git author, never a personal name or email.

---

## Epics (spec-driven development)

Epic-level work starts with a plan, not code, in the epic's own dev environment: `/dev-start create <slug>`
makes it, then in its worktree `/plan-epic` writes `docs/plans/<slug>.md` with the user (the solution
at the system level first, then tasks) and commits it on `epic/<slug>`. `/build-epic <slug>` builds
the tasks one by one, each in its own fresh session in that same worktree, and the user tests the
result there. The plan is the source of truth: when it turns out wrong, change the plan first, then
the code. `/finish-epic <slug>` lands the approved epic: one squashed commit, rebased, on `master`; then
it deletes the environment and archives the epic's chats. `master` moves only that way, or by the user.
See `docs/plans/README.md`.

---

## Key Behaviors

- **Always narrate your thinking** before taking actions — explain what you're about to do and why before calling tools.
- **When asking the user questions, always use the `AskUserQuestion` tool** — never ask questions as plain text.
- When brainstorming a meal, ask clarifying questions first (protein, cook time, dietary constraints, what's in the fridge).
- When a store MCP is connected, offer to match what is to buy to its products and show prices.
- When suggesting several meals, prioritize ingredient reuse across them to minimize shopping.
