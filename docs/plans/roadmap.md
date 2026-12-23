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
| 6 | hosting | Next. CEPI on a public HTTPS address, and with it the MCP in the claude.ai and phone apps, and share links that open anywhere | 4 |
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
| 17 | restock | After 6. Usual items, with the product someone prefers per store; a weekly order with Claude: what is probably out, a few meals without days, deals, the cart; a home page that says what can be cooked now and what to restock; the meal plan out of the navigation; the MCP's instructions and the visitors' page lead with this | 6, 13, 14 |
| 18 | video | A new video for the visitors' page, once the app is finished; the first one was removed on 2026-12-23 | 17 |

Photos (7) can go anywhere after 3. Households (8) came right before pantry and meal plans, so those
are household-owned from the start. Simplify (13) replaces parts of 5, 8, 9, 10 and 11: their plans say what was
built then, the decisions below what holds now.

## Decisions

- **Knowing the household's food and restocking it comes first, planning second** (2026-12-23). People mostly decide
  on the go what to eat and order groceries about once a week. That is an assumption, not tested with users. The
  meal plan stays, for who wants it, but nothing leads with it or looks empty without it. Holds from restock (17) on:
  - What is at home is a guess that is confirmed once a week, when ordering. Nobody has to keep it up to date.
  - A usual item can remember the preferred product per store. CEPI still keeps no prices and talks to no store:
    deals and the cart stay in the conversation, through the person's own store MCP.
  - It has to be useful without a store MCP too, because connecting one is hard.
- **Hosting comes before restock** (2026-12-23): deciding on the go needs CEPI and its MCP on the phone.
- **The recipe form comes before the MCP** (confirmed 2026-12-21), but only edits and deletes: typing
  a recipe in is too much work, so adding recipes returns with the MCP (epic 4).
- **A recipe belongs to one person, always** (2026-12-22). Its owner's household reads it, and anyone
  with its public link; they keep a copy of their own to change. A household doesn't take recipes over. There is
  no sharing by email address (simplify).
- **Households own the planning.** The meal plan and the groceries belong to a household and
  everyone in it edits them; its members read each other's recipes and save copies. A person's
  preferences text and nutrition log stay personal: only they change them, and the household's Claudes
  read the preferences. Every user is in exactly one household, even alone. Whoever joins
  uses the household's plan and groceries, and their own are deleted; whoever leaves starts with empty ones
  (2026-12-22, simplify).
- **Groceries are one list of items, to buy or at home** (2026-12-22, simplify): no amounts at home, no "low"
  or "out", no places. A tick in the shop means bought. They don't follow later changes of the plan.
- **The MCP is the AI.** CEPI calls no language model: Claude in the user's own chat writes recipes,
  reads food photos and estimates nutrition, then stores the result through MCP tools. Generated
  recipe photos (Gemini) are the one paid AI feature.
- **Hosting is an epic of its own** (2026-12-21): the MCP was built for Claude's hosted apps too, but they
  need a public address, so until then it works from Claude Code on the computer that runs CEPI.
- **Nutrition per recipe is Claude's estimate**, filled in when a recipe is saved and correctable in
  the app. No nutrition database.
- **The daily log** gets entries from a recipe ("Ate this"), typed in by hand, or sent by Claude (for
  example estimated from a photo). Each person logs their own portion of a planned meal; the plan has only
  the servings to cook (2026-12-22).
- **Meal-plan days hold free-form meals**: any number of meals per day, no fixed slots, each with an
  optional label (breakfast, lunch, dinner or snack). The plan is one running calendar, shown by week
  (2026-12-22).
- **Groceries know no products, prices or stores** (2026-12-22): Claude finds those through the
  person's own store MCP, in the conversation. Restock (17) adds the preferred product of a usual item.
- **Targets are worked out with Claude** (2026-12-22, simplify), by asking; CEPI keeps only the four values, never
  what the person told about their body.
- **Preferences** are what Claude remembers about a person, planning habits included (2026-12-22, simplify): one
  markdown text per person, edited in the app or by Claude when asked or after a yes to its offer; the MCP
  tells Claude to read it (and the household members' texts) before suggesting meals.
