# CEPI — Meal Planning & Discovery

## What is CEPI?

CEPI is a meal planning and recipe tool used through **Claude Code**. Project skills cover brainstorming
meals, planning the week, saving recipes and building shopping lists. Store MCPs in `store-mcps/` let Claude
search a grocery shop and fill its cart.

Core goals:
- Make **weekly meal brainstorming** fast and low-effort
- **Minimize time in the market** with shopping lists matched to real store products and prices
- Store recipes in a consistent, searchable format on disk

A CEPI web app and a CEPI MCP for recipes, pantry and shopping list are being built.

---

## Recipe Storage

Each recipe lives in its own folder under `recipes/`. Folder names are lowercase and hyphenated.

```
recipes/
├── recipe.schema.json              # Canonical JSON schema for all recipes
├── manifest.json                   # Index of all recipes, used by the recipe viewer
└── pasta-carbonara/
    ├── recipe.json                 # Recipe in English (follows schema)
    ├── recipe.hr.json              # Croatian translation (same schema, translated values)
    └── image.jpg                   # Photo of the finished dish
```

The schema is at `recipes/recipe.schema.json`. Key fields: `title`, `description`, `servings`, `prep_time`, `cook_time`, `tags`, `ingredients`, `instructions`, `notes`.

When saving a recipe:
- Use the schema to validate structure
- Folder name = lowercase hyphenated title (e.g. `smoky-chicken-with-greek-yogurt-fusilli`)
- Main file is always `recipe.json`
- Translation files use ISO 639-1 suffix: `recipe.hr.json`, `recipe.de.json`
- Photos are JPEG, saved as `image.jpg`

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
- Never place an order. The user checks out in the store's own app or site

---

## Folder Structure

```
cepi/
├── .claude/
│   └── skills/                     # Project skills (Claude Code slash commands)
│       ├── meal/SKILL.md           # /meal — single meal brainstorm
│       ├── week/SKILL.md           # /week — weekly meal plan
│       ├── market-check/SKILL.md   # /market-check — ingredient availability & prices
│       ├── shopping-list/SKILL.md  # /shopping-list — generate a shopping list
│       ├── save-recipe/SKILL.md    # /save-recipe — save recipe to storage
│       ├── create-image/SKILL.md   # /create-image — generate food photo
│       ├── nanobanana/             # /nanobanana — Gemini image generation (needs GEMINI_API_KEY)
│       ├── from-memory/SKILL.md    # /from-memory — reconstruct recipe from memory
│       ├── show-recipes/SKILL.md   # /show-recipes — open the local recipe viewer
│       ├── plan-epic/              # /plan-epic — write the spec for an epic, then its tasks
│       │   ├── SKILL.md
│       │   └── template.md
│       ├── build-epic/SKILL.md     # /build-epic — build an epic, one session per task
│       └── recipe-to-html/         # /recipe-to-html — export recipe to HTML
│           ├── SKILL.md
│           └── recipe_to_html.py
├── docs/plans/                     # Epic plans (specs + tasks), one file per epic
├── recipes/                        # Recipe data
├── store-mcps/                     # Store MCP servers (Konzum, Tommy)
├── recipe_viewer.py                # Local recipe gallery
└── CLAUDE.md
```

---

## Preferences

Who the meals are for and any dietary needs are personal, so they are not stored in this repository.
Use what you know about the user, and ask when it is not clear.

---

## Project Conventions

Skills always live in their own folder under `.claude/skills/<name>/`, even if the folder contains only a single `SKILL.md` file. Never create a flat skill file directly in `.claude/skills/`.

---

## Epics (spec-driven development)

Epic-level work starts with a plan, not code. `/plan-epic` writes `docs/plans/<slug>.md` with the user:
the solution at the system level first, then tasks. `/build-epic <slug>` builds the tasks one by one,
each in its own session and worktree, on branch `epic/<slug>`. The plan is the source of truth: when
it turns out wrong, change the plan first, then the code. Only the user merges an epic into `master`.
See `docs/plans/README.md`.

---

## Key Behaviors

- **Always narrate your thinking** before taking actions — explain what you're about to do and why before calling tools.
- **When asking the user questions, always use the `AskUserQuestion` tool** — never ask questions as plain text.
- When brainstorming a meal, ask clarifying questions first (protein, cook time, dietary constraints, what's in the fridge).
- When saving a recipe, validate against `recipes/recipe.schema.json` before writing.
- When generating a shopping list, match items to store products with a store MCP and show prices.
- When planning the week, prioritize ingredient reuse across meals to minimize shopping.
