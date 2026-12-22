# CEPI — Meal Planning & Discovery

## What is CEPI?

CEPI makes planning meals and buying for them easy: plan the week, get one groceries list, buy. It is a web app
and an MCP, so that Claude can do the same in a conversation. How Claude plans meals is in the MCP's instructions,
so that every Claude app does it; there are no skills for it. Store MCPs in `store-mcps/` let Claude search a grocery
shop and fill its cart; nothing here needs one.

Core goals:
- Make **planning the week** fast and low-effort
- **Minimize time in the market** with one list of what the planned meals need and isn't at home
- Help a person eat for their own **targets**, such as enough protein
- Keep recipes in a consistent, searchable format in the app's database

The CEPI web app and the CEPI MCP, which gives Claude the person's recipes, preferences, meal plan,
groceries and food log, live in `app/` (see **App** below). Hosting and more come as epics
(`docs/plans/roadmap.md`).

---

## Recipes

Recipes live only in the app's database. There are no recipe files. The web app shows them (gallery and
detail page) and is where they are corrected, shared and deleted: **Edit**, **Share** and **Delete** on a
recipe's page. It has no way to add one; that is what the CEPI MCP is for.

A recipe belongs to one person, and only they change it. Their household reads it, and with **Share** anyone
can, by a public link that can be turned off. A reader who is signed in can **save a copy**, which is their own
recipe from then on. Every way to read a recipe or its photo goes through `can_read` in `cepi_api/recipes.py` or
a link's token in `cepi_api/sharing.py`.

People who cook together form a **household**: one invites the other's email address in Settings, and they
accept in the app. Its members read all of each other's recipes, in one list with a "just mine" filter,
and their Claudes read each other's preferences; changing stays with the owner. Everyone is always in
exactly one household, alone at first (`users.household_id`), and the meal plan and the groceries belong to it.
Whoever joins uses the household's: their own plan and groceries are deleted, and the app says so before they
accept. Whoever leaves starts with empty ones. Recipes, preferences, food log and targets always stay the
person's own. Only `cepi_api/households.py` changes who is in which, under its lock.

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

A recipe can say which meals it suits: breakfast, lunch, dinner, snack (`cepi_api/meals.py`, also the labels of the
meal plan); several, or none when nobody said. Claude or the person chooses them; CEPI never guesses, and a save that
doesn't mention them keeps them. They are not on the public page of a shared recipe. There are no free tags, cuisines or
diets. The Recipes page filters by one meal and by Quick (at most 20 min), Light (at most 450 kcal) and High protein (at
least 30 g), which follow from the recipe's numbers and are not saved: `app/frontend/src/recipe-filters.ts` has the
limits. The filters are in the address. Recipes that lack what a filter asks about are left out and counted in a line.

**The CEPI MCP** (server name `cepi`) has 14 tools. `get_overview` reads what a suggestion needs in one call:
everyone's preferences, the groceries, the planned days and the person's own targets. The others find, read, add and
change recipes (`search_recipes` filters by words, time, meal, calories, protein and what is missing; `update_recipe`
changes only the parts that are sent, meals and nutrition included) and start generated photos;
change the person's preferences, one markdown text that the app's Settings page edits too; change the household's
meal plan and groceries, and add what planned days need; and keep the person's food log and targets. It can't delete
or share recipes. It also reads the recipes and preferences of the other members of the person's household, and says
whose they are, but can't change them. What it tells Claude at the start (`_INSTRUCTIONS` in `cepi_api/mcp_server.py`)
is cut off at 4,096 characters.
Create or change something only when the user asked for it, then give the link. The command that connects
it is on the Settings page (click your name in the app). Without it a recipe agreed in a conversation
stays there.

Recipe content (titles, ingredient lines, photos), preferences, food logs and targets, what is in a meal plan or the
groceries, the email addresses households invite, and the tokens of share links never go into git or logs.

---

## Food log

Each person has a log of what they ate, on the app's **Food log** page, and optional daily targets, under
Settings. Both are personal health data: only their owner reads or changes them, whatever is shared and whoever
is in their household. Entries come from a recipe's page or a planned meal (**Ate this**), are typed in, or are
sent by Claude (`update_log`, only when asked). An entry keeps its own numbers when its recipe changes or goes;
the link to the recipe works while `can_read` allows it. A value nobody knows stays unknown, and totals with one
say they are incomplete. Days are calendar dates sent by the browser or Claude; the server never works out what
"today" is. `cepi_api/log.py` has the rules and the routes, `cepi_api/nutrition.py` the four values.

Claude works out targets with the person: it asks what it needs to know (goal, weight, height, age, sex, training),
proposes the four values with its reasoning, and saves them after a yes (`set_targets`). How is in the MCP's
instructions, so that every Claude app does it. CEPI calculates nothing and keeps only the four values. The answers
are never saved, also not in the preferences, which the household's other Claudes read.

---

## Meal plan

What the household plans to eat: one running calendar with any number of meals on a day, on the app's **Meal
plan** page, by week, or through Claude (`get_overview`, `update_meal_plan`). A meal has an optional label
(breakfast, lunch, dinner, snack) and is a recipe of someone in the household with the servings to cook,
leftovers of one (nothing is cooked or bought), or free text. Every member changes it. Adding a meal in the app
suggests the recipes that suit the chosen label; any recipe can be planned for any meal.

`cepi_api/plan.py` has the rules and does every write. A recipe in the plan is a link that `can_read` decides
about; the meal keeps its title when the recipe goes. A removed meal is only marked, and kept for about an hour
so that removing can be undone: every query of meals has to leave those out. The plan says how much is cooked;
each person logs their own portion, and the plan never shows that they did.

Read what is planned before planning days. Change it when the user asks or agrees, and ask before replacing
meals that are there.

---

## Groceries

What the household has to buy and what it has at home, on the app's **Groceries** page, made for a phone in the
shop, or through Claude (`get_overview`, `update_groceries`). An item goes by its name, written like a recipe's
`item`, and is there once: either **to buy**, with one amount per unit (they add up, never converted), or **at home**,
without amounts. It has an optional note, a shop section, and the day it last changed. Used up means it is to buy,
bought means it is at home; what shouldn't be bought again is removed, with undo. Groceries know no products, prices
or stores.

They are filled by hand, from a recipe's page, and from days of the meal plan: what those need is shown first, and
what is at home or optional is only added when selected. A meal remembers only that it was added, so the same days
add nothing twice; another recipe on it counts as not added. Later changes of the plan leave the groceries alone.
A tick in the shop moves an item to what is at home at once; it stays in sight for a few hours, and unticking brings
its amounts back.

`cepi_api/groceries.py` has the rules, the routes and every write, `cepi_api/grocery_needs.py` what meals and recipes
need, `cepi_api/sections.py` the built-in table of sections. Every change takes `households.hold_household_alone`
first, so that it lands in the household the person is in at that moment and other changes to that household's things
wait; use that for anything else a household will own. An item's `version` goes up when more of it is needed; a tick
names the item's id and version, so one that arrives late can't hide that. The page keeps ticks in the browser until
they are sent (`app/frontend/src/groceries-store.ts`).

Read the groceries before suggesting meals. Change them when the user says what changed or agrees. A filled cart is not
bought yet.

---

## Stores

Each store MCP lives in `store-mcps/<store>/`. Each person runs it with their own token and connects it to
Claude themselves; see the store's `README.md`.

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
├── docs/plans/                     # Epic plans (specs + tasks), one file per epic
├── store-mcps/                     # Store MCP servers (Konzum, Tommy)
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
- The look is "the colour of the day": the page takes its colour from the photo of the dish in front (`tint.ts`), and
  all styles are in `index.css`, on the variables at its top. Menus, dialogs, dropdowns and day fields exist as
  components (`Menu.tsx`, `Modal.tsx`, `Combobox.tsx`, `DayField.tsx`); use those. A field that can suggest something
  is a `Combobox`, with photos and at once (`atOnce`) where that helps; the meal dialog lists recipes that stay in
  sight (`RecipeSuggestions.tsx`). Nothing is loaded from other sites but Google's profile pictures, and the pictures
  in `public/art/` are of made-up dishes.
- The MCP (`cepi_api/mcp_server.py`) and the OAuth sign-in for it (`cepi_api/oauth.py`) are part of the
  backend, at `/mcp` on the frontend's address. A new path of theirs goes into `PATHS` there and into the
  proxy in `vite.config.ts`. The tools call the same functions as the API's routes.
- Generated photos: `cepi_api/generation.py` has the rules (quota, state, the image request) and makes them
  in the background; `cepi_api/gemini.py` is the only code that talks to Google's image model. Without
  `GEMINI_API_KEY` the app doesn't offer them. The model (`GEMINI_IMAGE_MODEL`) and the quota
  (`PHOTOS_PER_MONTH`) are settings. Tests use a fake model and never call Google.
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

A person's preferences are what Claude remembers about them: what they like and can't eat, who eats, how they plan
and cook. They are one text that the person reads and corrects in Settings. Claude offers to add what lasts and saves
it after a yes; they go before the general planning advice in the MCP's instructions. The household's Claudes read
them, so targets, body details and other private things stay out.

Who the meals are for and any dietary needs are personal, so they are not stored in this repository.
They are in the user's CEPI preferences (`get_overview`), next to those of the others in their
household. Use what you know about the user besides, and
ask when it is not clear.

---

## Project Conventions

Skills always live in their own folder under `.claude/skills/<name>/`, even if the folder contains only a single `SKILL.md` file. Never create a flat skill file directly in `.claude/skills/`.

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
- When planning the week, prioritize ingredient reuse across meals to minimize shopping.
