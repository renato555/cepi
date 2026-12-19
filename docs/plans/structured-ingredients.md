# Epic: Structured ingredients

Status: draft
Branch: epic/structured-ingredients

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     right before they fast-forward master to this branch) -->

<!-- Idea captured 2026-12-19 during the recipe-gallery epic; not planned with the user yet.
     Start with `/dev-start create structured-ingredients`, then `/plan-epic structured-ingredients`
     in that environment, which continues from this draft. Build it after recipe-gallery is on master. -->

## Goal

Ingredients are free text today (`"200g linguine or spaghetti"`), so the app can't add up amounts,
scale a recipe or match products. Give every ingredient line machine-readable fields (amount, unit,
item) and servings a number, so later epics can build shopping lists, Konzum matching and nutrition
on top. What the user reads stays the same.

## Scope

**In:**
- Structured fields for every ingredient line, next to its original text.
- Servings as a number, so a recipe can be scaled.
- Recipe schema, import, database and API updated for it.
- One-time conversion of the existing 15 recipes (163 ingredient lines), reviewed by the user.
- `/save-recipe` and `/from-memory` write the new fields.

**Out:**
- Shopping lists, adding up a week's ingredients (later epic; this one makes it possible).
- Konzum product matching and prices.
- Nutrition per serving (needs structured ingredients first).
- Converting between units that need density (cups ↔ grams).

## Scenarios

1. The user saves a new recipe with Claude; its ingredients get structured fields automatically.
2. The existing recipes are converted once; the user reviews the lines Claude was unsure about.
3. On a recipe's detail page the user picks a number of servings and the amounts scale.

## Solution

Rough shape from the first discussion (2026-12-19); to be confirmed in `/plan-epic`.

**An ingredient line** keeps its original text for display and adds fields:

```json
{ "text": "2–3 tbsp warm water (to loosen the sauce)",
  "item": "water", "amount": 2, "amount_max": 3, "unit": "tbsp",
  "prep": "warm", "note": "to loosen the sauce", "optional": false }
```

- `item`: canonical English name (`cucumber`, `garlic`, `canned tuna`): the key for adding up
  amounts and, later, for products and nutrition.
- `unit`: from a small fixed list (`g`, `ml`, `tsp`, `tbsp`, `piece`, `clove`, …). Amounts add up
  only when item and unit match; no density conversions.
- Edge cases seen in the current recipes: ranges (`200–250g`), fractions (`½`), no amount
  (`Salt and pepper to taste`, `Pinch of …`: no amount, "you need some"), alternatives (`… or 1 cup
  tomato sauce`: first option is the item, the rest goes in `note`), sizes (`1 large cucumber`),
  brand notes (`ŠPINAT O'PLANT 400g`: into `note`), optional items.
- Ingredient groups ("For the sauce") stay.

**Servings** become a number (ranges like `"2–4"` resolved with the user); scaling multiplies every
amount by the same factor.

**Who fills in the fields:** Claude, at save time (recipes already enter CEPI through Claude's
skills) and once for the existing recipes. Schema validation catches missing fields; the user
reviews the tricky lines (about 30 of 163). No hand-written parser and no manual form.

**Database:** ingredients move from the `recipes.ingredients` JSONB column into a
`recipe_ingredients` table, one row per line (recipe, position, group, text, item, amount,
amount_max, unit, prep, note, optional), so "recipes with chicken" or a week's shopping list is a
plain query.

## Constraints

- The recipe JSON files stay the exchange format; `recipe.schema.json` lives on `master` and the
  skills that write recipes must follow it.
- The import stays safe to run again (upsert by slug, never deletes).
- Display uses the original text, so nothing the user reads gets worse.

## Acceptance criteria

The epic is done when:

- [ ] …

## Decisions

## Open questions

- Structured fields in the JSON files too, or only in the database (filled in at import)?
- Translation files (`recipe.hr.json`): do they carry structured fields, or only translated text?
- Which units, and are `tsp`/`tbsp` kept or turned into `ml`?
- Servings as a single number, or number plus a separate yield ("12 cookies")?
- Make `tags` optional in the schema while it changes anyway? The app dropped tags in the
  recipe-gallery epic, but the schema still requires them.
- Is there a shared ingredients list (canonical names) now, or later with Konzum matching?

## Deferred

## Tasks
