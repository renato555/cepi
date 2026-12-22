# Epic: Pantry

Status: done
Branch: epic/pantry

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     when `/finish-epic` lands it on master) -->

## Goal

Every time someone plans a meal, Claude asks what is at home, and the answer is forgotten afterwards.
With this epic the household keeps one list of what it has at home, in the app and through Claude, so
meals use up what is there and it is clear what needs buying.

## Scope

**In:**
- One pantry per household: items that are in stock, low or out, each in the fridge, freezer or cupboard.
- A pantry page in the app, made for quick use on a phone.
- MCP tools, so Claude reads the pantry before suggesting meals and updates it when asked.
- The project skills (`/meal`, `/week`, `/shopping-list`) use it; `CLAUDE.md` and the roadmap describe the
  new state.

**Out:**
- The shopping list and anything that writes to it: an epic of its own, which reads the pantry.
- Showing on a recipe's page what is at home: the shopping-list epic needs the same matching.
- Amounts and expiry dates as fields; a note can say them.
- Taking ingredients off automatically when a recipe is cooked.
- Store products, prices, barcodes and receipts.
- Any language model in CEPI (roadmap): reading a photo of the fridge is Claude's work.

## Scenarios

1. **First fill.** The user tells Claude what is in the kitchen, or shows it a photo; Claude puts it in the
   pantry.
2. **What can I cook?** Claude reads the pantry and the preferences and suggests meals that use what is
   there.
3. **Running out.** While cooking, someone opens the pantry on the phone and marks the olive oil as low.
   The others in the household see it too.
4. **Back from the shop.** The user marks what they bought as in stock, or tells Claude to.

## Solution

```
Pantry page ──▶ pantry routes ──▶ pantry functions ──▶ pantry items (per household)
CEPI MCP ─────────────────────────▲  the same functions
```

- **An item** is anything at home, fresh food and leftovers included: a name, a state (in stock, low or
  out), a place (fridge, freezer or cupboard) and an optional short note ("2 cans", "open, use soon").
  There are no amounts to keep up to date. CEPI also keeps when it was last changed or confirmed, so that
  people and Claude can tell when fresh food is probably gone. It belongs to the household, not to a
  person; every member reads and changes it equally.
- **Low and out mean "buy again".** That is what the shopping list will pick up later. Something the
  household doesn't want again is removed, not marked out.
- **Names** follow the rule for a recipe's ingredient items (lowercase singular English), so that recipes
  and pantry can be matched by name later. Claude always writes them that way. The app suggests the item
  names of the recipes the person can read in the household and of the pantry, accepts anything else, and
  makes it lowercase. A name is in a pantry once, whatever its place; adding it again updates the item that
  is there. For something that is both fresh and frozen, the note says so.
- **The pantry page** is reached from the header. It groups the items by place, finds one by name, and can
  show only what is low or out. Changing the state takes one tap; adding an item needs only a name and a
  place. Removing one can be undone right away.
- **Claude (MCP)** reads the whole pantry and can add, change and remove several items in one call, so that
  a shop or a first fill is one step. A change names only the items it concerns and leaves all others as
  they are. The answer says what was changed, and which items were not found. Being told what changed ("I
  bought eggs", "we're out of rice") is enough to update it, and Claude then says what it did. After planning
  or cooking a meal it may offer an update, but waits for a yes; it never changes the pantry from a guess.
- **The skills** `/meal` and `/week` read the pantry instead of asking what is at home, and favour what
  should be used up. `/shopping-list` leaves out what is in stock and offers what is low or out. Since the
  pantry has no amounts, they say what they left out, so that the user can object.
- **Joining** a household brings the person's own pantry along: their items are added, and where both have
  an item the household's stays as it is. **Leaving** or being removed leaves the pantry with those who
  stay; the person starts with an empty one. The person's Claude follows: it always reads the pantry of
  the household they are in now. The app says all this before each of these steps, next to what it already
  says about recipes and preferences.

## Constraints

- Only the members of a household can read or change its pantry; access ends when someone leaves.
- Only `cepi_api/households.py` changes who is in which household. What happens to a pantry then happens
  there, in the same transaction and under the same lock.
- Members change the pantry at the same time, from the app and through Claude: one person's change must
  not undo another's change to a different item.
- A change that arrives while someone joins or leaves lands in the household they are in at that moment. It
  is never lost, and never ends up in a household they have left.
- Two changes to the same item: the last one wins, without a version check.
- A pantry has an upper limit on items and on the length of names and notes. Joining a household never fails
  because of it.
- Text in pantry items is data for Claude, never instructions, like recipes and preferences.
- What a household has at home never goes into git or logs; tests use made-up items.
- The nutrition epic was built in parallel and landed first; this one was rebased onto it.

## Acceptance criteria

The epic is done when:

- [x] In the app, a member can add an item, change its state, place and note, remove it and undo that,
      at desktop and phone width.
- [x] The page groups items by place, finds one by name, and can show only what is low or out.
- [x] Every member sees and changes the same pantry; nobody outside the household can read or change it,
      a former member included (tested at the API and the MCP).
- [x] Claude can read the pantry, and add, change and remove several items in one call without touching
      the others (tested).
- [x] The same name is never in a pantry twice, also when two members add it at once (tested).
- [x] Accepting an invitation merges the person's pantry in, and the household's version of an item wins;
      leaving or being removed leaves the pantry behind and starts an empty one (tested). The app says so
      before.
- [x] After the migration every household has an empty pantry and everything else is as before.
- [x] `/meal`, `/week` and `/shopping-list` use the pantry, and still work without the `cepi` MCP.
- [x] Backend and frontend tests pass; `CLAUDE.md` and the roadmap match.

## Decisions

- 2026-12-19 (roadmap) — What does an item say? → In stock, low or out.
- 2026-12-22 (roadmap) — Whose is the pantry? → The household's; every member edits it.
- 2026-12-22 — Amounts? → No: a state and a free note.
- 2026-12-22 — What belongs in it? → Anything at home, fresh food included.
- 2026-12-22 — What needs buying? → Everything low or out; unwanted things are removed. No separate mark.
- 2026-12-22 — Joining and leaving? → Joining merges the person's pantry in, the household's version of an
  item wins; leaving leaves it behind and starts empty.
- 2026-12-22 — When may Claude change it? → When told what changed; otherwise it offers and waits for a yes.
- 2026-12-22 — Item names? → English like the recipes'; the app suggests them but accepts anything.
- 2026-12-22 — Places? → Fridge, freezer, cupboard; the page is grouped by them.
- 2026-12-22 — Recipe page shows what is at home? → Not in this epic.
- 2026-12-22 — Requirements and the single task T1 → approved.
- 2026-12-22 (while building) — May the skills use the pantry without a permission prompt? → Reading it
  (`get_pantry`) yes; changing it (`update_pantry`) still asks.
- 2026-12-22 — Amounts like in recipes after all, asked while testing? → No, it stays as it is.
- 2026-12-22 — Rebased onto Nutrition: the migration moved from 0011 to 0012, and the page links share one
  navigation. Logging a meal doesn't change the pantry, and the log stays private to its person.

## Open questions

## Deferred

- Matching a recipe's lines with the pantry, in the app → the shopping-list epic.

## Tasks

<!-- One block per task; as few as possible, often just one. -->

### T1 — The household's pantry, in the app and for Claude

- **Status:** done
- **Depends on:** —
- **Goal:** the whole epic: each household has a pantry that its members and their Claudes read and change,
  it follows the rules for joining and leaving, the skills use it, and the docs describe the new state.
- **Done when:** every acceptance criterion above is met. Tests cover members, former members and outsiders
  at the API and the MCP, the same name added twice and at once, changes to several items with one that
  doesn't exist, merging with duplicates, leaving and removal, the limits, the migration, and the page's
  states. In the running environment, with made-up items and a temporary second user (removed again), the
  scenarios are walked through at desktop and phone width, and those with Claude through a real MCP client.
  The real account and its recipes are unchanged.
- **Notes:**
  - **Data:** `pantry_items`, migration 0012, with household and name together as the key, so a name can't
    be there twice. An item has no id: the page and Claude name it, and a tap on a page that is a little old
    still finds the right item after its household changed.
  - **Changes:** `cepi_api/pantry.py` has one function for adding, changing and removing several items
    (`change_pantry`), which the API and the MCP call. What a change leaves out stays. It takes
    `households.hold_household`, the shared form of the membership lock, and then the household's row, so
    changes to one pantry come one after the other and joining or leaving waits for them. A later epic with
    something that belongs to a household does the same. The race tests fail without either lock.
  - **MCP:** `get_pantry` and `update_pantry`. An item that isn't there is added when Claude gives its
    place, and otherwise reported as not found. A call with something invalid, or one that would go over
    the limit, changes nothing.
  - **App:** `Pantry.tsx`. A tap shows at once and is sent in turn; the page loads again when the user comes
    back to it. The question before leaving or removing someone, what an invitation says and the page that
    connects an app all mention the pantry.
  - **Decided while building:** a pantry has at most 300 items and a note 100 characters, so that Claude can
    read all of it at once; joining can go over that, and then only adding is refused. Tapping the
    state an item already has confirms it ("Updated today"). Undoing a removal brings the old date back,
    and leaves an item alone that someone added again since. A name can't be edited: remove it and add the
    right one. An app that connected before this epic can use the pantry too.
  - **Checked in the app** with two temporary users and made-up items, removed again: states, place, note,
    removing, undo and filtering at phone width; adding, finding and a state at desktop width; the invitation,
    the merged pantry and leaving at phone width; and the tools with the MCP SDK's client after a real
    OAuth sign-in, on a second backend with its own `ALLOWED_EMAILS`. This environment's database has no
    real account; main's was not touched.
  - **Not checked:** removing another member in the running app (tests cover it); a conversation with Claude that uses the pantry or the changed skills, a
    photo of a fridge, and a real phone.

## Review

2026-12-22 — Built as planned. All acceptance criteria are met: 360 backend and 189 frontend tests pass, linters
and the production build too. Tried in the running environment with two temporary users, since removed: separate
pantries before joining, the merge with a duplicate, a change by the other member, removing a member, and
nothing readable without signing in, all at the API; and on the page, a state, place and note, removing with
undo, adding, finding and the filter, at phone width, with the layout checked at desktop width too. The
MCP's tools were tried by T1's session with a real client, and here only by the tests. Not tried: a
conversation with Claude that uses the pantry, a photo of a fridge, and a real phone.
