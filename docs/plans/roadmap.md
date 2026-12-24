# Roadmap

The epics CEPI is heading for, in build order. Each becomes its own plan (`<slug>.md`) through
`/plan-epic`; this file only holds the order, what each covers and the decisions that cut across
them. Brainstormed 2026-12-19.

| # | Epic | Covers | Needs |
|---|---|---|---|
| 1 | recipe-gallery | Google sign-in, recipes in the database, gallery and detail page (on `master`) | — |
| 2 | structured-ingredients | Amount, unit and item per ingredient line; servings as a number; scaling (done) | 1 |
| 3 | recipe-editor | Edit and delete recipes in a form, structured ingredient fields included; photo upload; the recipe API, creating included, that the MCP reuses (done) | 2 |
| 4 | cepi-mcp | MCP behind Google sign-in: search, get, create (the only way to add one), update recipes; preferences text; a Settings page; used from Claude Code (done) | 3 |
| 5 | recipe-sharing | Share a recipe with a person or by a public link, read-only; save a copy; a unique ID in every recipe's address (done) | 4 |
| 6 | hosting | Last, after 17 to 19. CEPI on a public HTTPS address, and with it the MCP in the claude.ai and phone apps, and share links that open anywhere | 4 |
| 7 | recipe-photos | "Generate photo" for recipes without one, in the app and as an MCP tool (Gemini, 30 a month per person; done) | 3 |
| 8 | households | Invite by email address; members read each other's recipes in one list, and their Claudes each other's preferences; pantry, plans and shopping list belong to the household (done) | 5 |
| 9 | pantry | Items the household has at home: in stock, low or out, in the fridge, freezer or cupboard; a page in the app, and Claude reads and updates it (done) | 8 |
| 10 | meal-plan | One running calendar per household: meals on days, each a recipe with servings to cook, leftovers of one, or free text; a page by week; logging a planned meal; Claude reads and changes it (done) | 2, 8 |
| 11 | shopping-list | From the meal plan and what is low or out in the pantry, minus what is at home, from a recipe or by hand; ticked off in the store, also without a connection; what was bought goes in the pantry; Claude reads and changes it and hands it to a store MCP (done) | 9, 10 |
| 12 | nutrition | Calories, protein, carbs, fat per serving, estimated by Claude; a daily log per person; daily targets (done) | 2, 4 |
| 13 | simplify | Pantry and shopping list become one, Groceries; joining a household brings only recipes along; no sharing by email address; fewer MCP tools and no meal skills; Claude works out targets with the person (done) | 5, 8–12 |
| 14 | redesign | One look for the whole app, taking its colour from the dish; a home page for visitors and **Today** for who is signed in; groceries beside the meal plan (done) | 13 |
| 15 | recipe-filters | The meals a recipe suits; filters on the Recipes page (meal, quick, light, high protein) and in Claude's search; recipes for the chosen meal when planning (done) | 10, 12 |
| 16 | form-suggestions | Fields that suggest as soon as someone is in them: the food log (planned meals, earlier entries, recipes, with photos), items to buy (what the coming days need) and their unit (done) | 11, 12, 15 |
| 17 | restock | Usual items; a weekly order with Claude: which of them are out, a few meals without days, deals, the cart; what was left out of a recipe is remembered; the MCP's instructions and the visitors' page lead with this. Its first step removed the meal plan, the food log and the targets, its last one what is at home (all built 2026-12-24; what a real weekly order shows can still change it) | 13, 14 |
| 18 | explore | Public recipes on the Recipes page that anyone can read and save a copy of, published by who runs CEPI; a landing page about cooking what you like and the groceries for it, instead of a planned week (built 2026-12-24) | 5, 17 |
| 19 | video | A new video for the visitors' page, once the app is finished; the first one was removed on 2026-12-23 | 18 |

Photos (7) can go anywhere after 3. Households (8) came right before pantry and meal plans, so those
are household-owned from the start. Simplify (13) replaces parts of 5, 8, 9, 10 and 11: their plans say what was
built then, the decisions below what holds now.

## Decisions

- **Knowing the household's food and restocking it comes first, planning second** (2026-12-23). People mostly decide
  on the go what to eat and order groceries about once a week. That is an assumption, not tested with users.
  So the first product has no meal plan, food log or targets (removed 2026-12-24, with their tables; nothing was in
  them). Recipes keep their nutrition. The rest holds from restock (17) on:
  - CEPI doesn't know what is at home (2026-12-24): nobody would keep it up to date. What a recipe or an order
    needs is added, and what is there after all is left out, ticked off or removed. CEPI remembers what was left out
    of a recipe, such as salt, and leaves it out of the next one.
  - A usual item is only a name the household always wants to have (2026-12-24): no amount, no schedule, and no
    preferred product per store for now, because the preferences text can hold that. Unlike the groceries, the usual
    items of someone who joins a household are added to its own. CEPI still keeps no prices and talks to no store:
    deals and the cart stay in the conversation, through the person's own store MCP.
  - It has to be useful without a store MCP too, because connecting one is hard.
- **Hosting comes last** (2026-12-24; before, it was to come ahead of restock). Until then CEPI and its MCP work only
  on the computer that runs them, not on the phone.
- **There is no home page** (2026-12-24): what to restock is in the Usual part of Groceries, and the app opens on
  Recipes.
- **The recipe form comes before the MCP** (confirmed 2026-12-21), but only edits and deletes: typing
  a recipe in is too much work, so adding recipes returns with the MCP (epic 4).
- **A recipe belongs to one person, always** (2026-12-22). Its owner's household reads it, and anyone
  with its public link; they keep a copy of their own to change. A household doesn't take recipes over. There is
  no sharing by email address (simplify).
- **Only who runs CEPI publishes recipes** (2026-12-24, explore). Anyone else publishing would need someone to look at
  what they put there. The public ones have no page of their own: they are a choice on the Recipes page. Accounts aren't filled with recipes either; people save copies.
- **Households own the groceries.** They belong to a household and
  everyone in it edits them; its members read each other's recipes and save copies. A person's
  preferences text stays personal: only they change it, and the household's Claudes
  read it. Every user is in exactly one household, even alone. Whoever joins
  uses the household's groceries, and their own are deleted; whoever leaves starts with empty ones
  (2026-12-22, simplify).
- **Groceries are one list of what is to buy** (2026-12-24, restock; before, it also had what is at home). A tick
  means bought, or at home already, and the item is gone a few hours later.
- **The MCP is the AI.** CEPI calls no language model: Claude in the user's own chat writes recipes
  and estimates nutrition, then stores the result through MCP tools. Generated
  recipe photos (Gemini) are the one paid AI feature.
- **Hosting is an epic of its own** (2026-12-21): the MCP was built for Claude's hosted apps too, but they
  need a public address, so until then it works from Claude Code on the computer that runs CEPI.
- **Nutrition per recipe is Claude's estimate**, filled in when a recipe is saved and correctable in
  the app. No nutrition database.
- **Groceries know no products, prices or stores** (2026-12-22): Claude finds those through the
  person's own store MCP, in the conversation. Usual items (restock, 17) are only names too.
- **Preferences** are what Claude remembers about a person, cooking habits included (2026-12-22, simplify): one
  markdown text per person, edited in the app or by Claude when asked or after a yes to its offer; the MCP
  tells Claude to read it (and the household members' texts) before suggesting meals.
