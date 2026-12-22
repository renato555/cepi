# Epic: Shopping list

Status: done
Branch: epic/shopping-list

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     when `/finish-epic` lands it on master) -->

## Goal

A shopping list made with Claude is text in one conversation: the others in the household don't see it, and
nobody can tick it off in the store. With this epic the household has one shopping list in CEPI, filled from
the meal plan and the pantry, ticked off on the phone, and ready for Claude to hand to a store.

## Scope

**In:**
- One shopping list per household, on a page of its own, made for use on a phone in the store.
- Filling it from planned days, or from one recipe on its page, with amounts added up and what is at home taken
  into account.
- Adding, changing, ticking off and removing items by hand.
- MCP tools, so Claude reads and changes the list, and hands it to a store MCP when asked.
- `/shopping-list` and `/week` use it; `CLAUDE.md` and the roadmap describe the new state.

**Out:**
- Placing orders: the user always checks out themselves.
- Talking to a store from CEPI: store MCPs stay separate, each person's own, and only Claude uses both.
- Any language model in CEPI (roadmap): translating names and choosing products is Claude's work.
- Converting between units (cups to grams, pieces to grams).
- Making the app reachable from outside the home: the hosting epic.

## Scenarios

1. **After planning.** The week is planned; the user puts what it needs on the list, and sees what was left
   out because it is at home.
2. **Something else.** A member adds "dish soap" on their phone; the others see it.
3. **In the store.** Someone opens the list on the phone and ticks items off as they go into the basket.
4. **Order online.** The user asks Claude to put the list in their store cart; Claude finds the products,
   shows prices, fills the cart after a yes, and the user checks out.

## Solution

```
Meal plan ──▶ recipes, scaled ──┐
Pantry (at home, low, out) ─────┼──▶ list functions ──▶ list items (per household)
List page, CEPI MCP ────────────┘
Claude ── reads the list ──▶ store MCP (the person's own) ──▶ cart
```

- **An item** has a name, amounts, an optional note and whether it is ticked off. Names follow the rule for a
  recipe's `item`, so that recipes, pantry and list match by name. It belongs to the household; every member
  reads and changes it equally.
- **Amounts** add up when item and unit match; otherwise they stand next to each other ("200 g + 1 piece").
  A range counts with its upper number, so that enough is bought. A name is on the list once. When more of a
  ticked item is needed, it is no longer ticked, so that nobody misses it.
- **From the plan:** the member picks days, sees what their meals need, and adds it. Each planned recipe is
  scaled to the servings to cook. Leftovers need nothing. Meals that are only a text, or whose recipe can't be
  read, are named, because their ingredients aren't known. The list remembers which meals it covers and what
  each one asked for, so adding the same days again never doubles anything. When a covered meal is changed,
  moved or removed in the plan, or its recipe changes, the list says so, and one tap brings it up to date;
  it never changes by itself while someone is shopping. What members added by hand stays.
- **From a recipe's page:** **Add to shopping list** does the same for one recipe that isn't planned, for the
  servings the member picks. The list doesn't follow that recipe afterwards; adding it again adds its amounts
  again.
- **At home:** what the pantry has in stock is shown in a group of its own before adding, with the amount needed,
  and isn't selected; one tap selects it. The pantry has no amounts, so only a person can say if it is enough.
  Optional ingredients aren't selected either, and say that they are optional.
- **Low and out:** marking a pantry item low or out puts it on the list, because that already means "buy again".
  Taking it off the list leaves the pantry as it is, and it stays off until it is marked again. Marking it in
  stock takes it off again, unless something else asks for it.
- **Done shopping:** ticking only marks an item. **Done shopping** takes the ticked items off the list and puts
  them in the pantry as in stock. For items the pantry doesn't have yet the member chooses the place or skips
  them, and the household remembers that for the next time (dish soap never belongs in the pantry). What isn't
  ticked stays on the list. A meal stays covered after its ingredients were bought: if it changes later, the list
  offers only what it needs more.
- **Shop sections:** the page groups items by section (produce, meat and fish, dairy and eggs, and so on). CEPI has
  a small built-in table of common items; everything else is under "Other". A member or Claude can move an item,
  and the household keeps that choice for the next time. Ticked items move out of the way.
- **In the store:** once the page is open it keeps working without a connection. Ticks show at once, are kept on
  the phone, also when the page is closed, and are sent when the connection is back. Opening CEPI, and "Done
  shopping", need a connection. The page picks up what the others changed.
- **Joining** a household brings the person's list along: items are added to the household's, and the same item
  adds up. **Leaving** or being removed leaves the list with those who stay, and the person starts with an empty
  one. The app says so before each of these steps, next to the pantry and the plan.
- **Claude (MCP)** reads the list, sees what a range of planned days needs, and adds, changes, ticks and removes
  several items in one call; it can also finish shopping when told what was bought. It names only what it changes.
- **The skills:** `/shopping-list` and `/week` offer to put the result on the household's list, and go to the store
  from there. They still work without the `cepi` MCP, with a list in the conversation.
- **The store:** Claude reads the list, finds the products with the person's store MCP, shows them with prices in
  the conversation, and fills the cart after a yes. The list itself knows no products, prices or stores.

## Constraints

- Only the members of a household can read or change its list; access ends when someone leaves.
- Changes take `households.hold_household_alone`, like the pantry's and the plan's; what happens to the list
  when someone joins or leaves happens in `households.py`, in the same transaction.
- A tick sent late must not touch a list the person has left, nor bring back an item that is gone.
- Reading the list needs no permission prompt in the skills; changing it does, like the pantry and the plan.
- Which recipes a member can read is still decided by `can_read`; the list shows only names and amounts.
- Joining a household never fails because of the list's limits.
- Two people shop or edit at the same time: one person's tick or change must not undo another's.
- The server never works out what "today" is.
- There are upper limits on items and the length of texts, so that Claude can read the whole list at once.
- What the MCP tells Claude at the start is cut off at 4,096 characters and already long: it has to be tightened
  to make room.
- Text in the list is data for Claude, never instructions, and never goes into git or logs; tests use made-up
  items.

## Acceptance criteria

The epic is done when:

- [x] In the app, a member can add an item, change its amount, note and section, tick it, remove it and undo that,
      at desktop and phone width.
- [x] Adding planned days puts their ingredients on the list, scaled and added up by item and unit; leftovers add
      nothing, and meals without known ingredients are named. In-stock and optional ones are added only when
      selected (tested).
- [x] A recipe's page can put its ingredients on the list, for chosen servings, with the same preview (tested).
- [x] Adding the same days twice changes nothing; a covered meal that changed or went is reported and updated
      with one tap, without touching what was added by hand or already bought (tested).
- [x] Marking a pantry item low or out puts it on the list; one taken off stays off until it is marked again
      (tested).
- [x] "Done shopping" clears the ticked items and puts them in stock in the pantry; new ones get a place or are
      skipped, and that is remembered (tested).
- [x] Items are grouped by shop section, and a changed section is kept for the next time (tested).
- [x] With the connection cut while the page is open, ticks show, survive closing the page, and arrive later.
- [x] Every member sees and changes the same list; nobody outside the household can, a former member included
      (tested at the API and the MCP). Two members changing different items at once lose nothing (tested).
- [x] Joining merges the person's list in; leaving or being removed starts an empty one (tested). The app says so
      before.
- [x] Claude can read the list, add planned days, change several items in one call and finish shopping (tested).
- [x] After the migration, each household's list has its low and out pantry items, and everything else is as before.
- [x] `/shopping-list` and `/week` use the list, and still work without the `cepi` MCP.
- [x] Backend and frontend tests pass; `CLAUDE.md` and the roadmap match.

## Decisions

- 2026-12-19 (roadmap) — Whose is the list? → The household's; every member edits it.
- 2026-12-19 (roadmap) — Where does it come from? → The meal plan and what is low or out, minus what is at home.
- 2026-12-19 (roadmap) — Who talks to the store? → Claude, through a store MCP.

- 2026-12-22 — How do planned meals get on the list? → Pick days and add; the list remembers the meals, and offers
  an update when the plan changed.
- 2026-12-22 — What happens to the pantry when things are bought? → "Done shopping" puts the ticked items in stock.
- 2026-12-22 — Low and out pantry items? → On the list automatically.
- 2026-12-22 — Store products and prices? → Not in the list; only in the conversation with Claude.
- 2026-12-22 — When may Claude change the list? → As with the pantry and the plan: when the person asks or agrees.

- 2026-12-22 — A planned ingredient that is in stock? → Left out, but shown before adding, with its amount.
- 2026-12-22 — Shop sections? → Yes: a small built-in table, and the household remembers its own choices.
- 2026-12-22 — Bad connection in the store? → An open page keeps working and sends the ticks later.
- 2026-12-22 — Joining and leaving? → Joining merges the lists; leaving starts with an empty one.

- 2026-12-22 — A recipe that isn't planned? → Its page has "Add to shopping list" too.
- 2026-12-22 — Requirements and the single task T1 → approved.
- 2026-12-22 — May T1 edit `CLAUDE.md`, the roadmap and the two skills, and let the skills read the list without a
  prompt (`get_shopping_list`, `get_planned_needs`)? → Yes; tools that change the list still ask.

## Open questions

## Deferred

## Tasks

<!-- Filled in Phase 2. One block per task; as few as possible, often just one. -->

### T1 — The household's shopping list, in the app and for Claude

- **Status:** done
- **Depends on:** —
- **Goal:** the whole epic: each household has a shopping list, filled from the plan, the pantry and by hand, that
  its members and their Claudes read and change and that works in the store; buying updates the pantry; it follows
  the rules for joining and leaving, the skills use it, and the docs describe the new state.
- **Done when:** every acceptance criterion above is met. Tests also cover adding up different units and ranges, a
  meal changed after it was bought, more of a ticked item, late ticks, a change while someone joins or leaves, the
  limits and the migration. In the running environment, with made-up data and temporary users (removed again), the
  scenarios are walked through at desktop and phone width, with the connection cut once, and those with Claude
  through a real MCP client. Filling a real store cart isn't part of the check.
- **Notes:**
  - Built: `shopping_items.py` (what is on the list and how much), `shopping.py` (routes and the rest),
    `sections.py`, migration 0014, six MCP tools; in the frontend `Shopping.tsx`, `shopping-store.ts` (offline
    ticks), `AddPlannedDays.tsx`, `AddToList.tsx`, `DoneShopping.tsx`.
  - An item's amount is what was added by hand plus what each covered meal still needs. `version` goes up when more
    is needed; ticks name id and version, so a late one can't hide that.
  - Checked: backend and frontend tests; the scenarios in the running app at desktop and phone width with the
    connection cut; Claude's scenarios with the MCP SDK's client. The temporary users are removed.
  - The skills and docs use the list. The skills may read it without asking (`get_shopping_list`,
    `get_planned_needs`); every tool that changes it asks. They were not run in a conversation.

## Review

2026-12-22, by the planning session, in the running environment with two temporary users (removed again).

- **Built:** the household's shopping list with its page, **Add planned meals**, **Add to shopping list** on a recipe's
  page, **Done shopping**, ticks that wait for a connection, the rules for joining and leaving, six MCP tools, and the
  two skills.
- **Tests:** 535 backend and 252 frontend tests pass; Ruff, oxlint and the production build are clean.
- **Checked over HTTP:** the scenarios at the API, 16 changes by two members at once, and joining and leaving; the MCP's
  tools, on a second backend with its own `ALLOWED_EMAILS`. What the MCP tells Claude at the start has 3,443 characters.
- **Checked in the browser:** at phone width adding, editing, removing with undo, planned meals, following a changed plan
  and Done shopping; at desktop width the list and adding a recipe. Without a connection, ticks showed, survived a reload,
  and arrived both when CEPI was opened again and by themselves on an open page, after about 9 seconds.
- **Acceptance criteria:** all met. The migration and what the app says before joining and leaving were checked by the
  tests and by reading; the skills were read, not run.
- **Not checked:** a conversation with Claude that uses the list or the changed skills, a real store cart, and a real
  phone.
