# Epic: Simplify

Status: done
Branch: epic/simplify

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     when `/finish-epic` lands it on master) -->

## Goal

CEPI makes planning meals and buying for them easy. The features built so far work, but there are more pages,
states and tools than that needs. After this epic the way is short: plan the week, get one groceries list, buy.
Claude also helps a person work out daily targets that fit them, such as enough protein for training.

## Scope

**In:**
- Pantry and shopping list become one: **Groceries**.
- The groceries no longer follow later changes of the meal plan.
- Joining a household brings only the person's recipes along.
- Fewer MCP tools, with one that reads everything needed before suggesting meals.
- The meal skills go: `/week`, `/meal`, `/market-check` and `/shopping-list`. The MCP tells Claude how to plan.
- Sharing a recipe by email address goes, with the **Shared with you** page.
- Claude works out daily targets with the person, by asking.
- The preferences become what Claude remembers about the person, planning habits included.
- `CLAUDE.md` and the roadmap describe the new state.

**Out:**
- The store MCPs (`store-mcps/`): not touched. They come back later, once they are polished.
- The food log and the targets in the app: they stay as they are.
- Generated photos, public links, saving a copy, ticking without a connection: they stay.
- Hosting.

## Scenarios

1. **Plan and buy.** The user plans the week with Claude or in the app, adds what the days need to the groceries,
   and sees what is already at home. In the shop they tick off what they take.
2. **Used up.** Someone finishes the rice and taps it: it moves from *at home* to *to buy*. The others see it.
3. **Targets.** The user tells Claude that they go to the gym and want enough protein. Claude asks what it needs to
   know, proposes calories, protein, carbs and fat with a short reason, and saves them after a yes. From then on it
   takes them into account when it suggests meals.
4. **Moving in together.** Someone accepts an invitation, is told that their own plan and groceries will be gone, and
   from then on uses the household's. Their recipes come along.

## Solution

```
Meal plan ──▶ recipes, scaled ──▶ Groceries: to buy ◀──▶ at home
By hand, Claude ────────────────▶
```

- **Groceries** replace the pantry and the shopping list: one page, one table, one set of rules. An item goes by its
  name, written like a recipe's `item`, and is there once. It is either **to buy** or **at home**.
  - To buy: it can have amounts, one per unit, that add up as today. At home it has none.
  - Used up means it moves to *to buy*; bought means it moves to *at home*. Something that shouldn't be bought again
    is removed, with undo.
  - What is at home but not enough is simply *to buy*.
  - Ticking an item in the shop means it is bought: it moves to *at home* at once. What was just ticked stays in sight
    for a while, and unticking brings it back as it was, amounts included. There is no **Done shopping**.
  - "Low", "out", and the fridge, freezer and cupboard are gone. Both parts are grouped by shop section; a changed
    section stays with the item. One optional note, and the day it last changed, as today.
- **From the plan:** the user picks days, sees what they need and what of it is at home, and adds it, as today. A
  planned meal remembers only that it was added, so adding the same days again adds nothing. When it is changed or
  removed later, the groceries stay as they are and the user corrects them. A meal that gets another recipe counts
  as not added. Adding from a recipe's page stays.
- **Joining a household:** the person's plan and groceries are deleted; the app says so before they accept. Leaving
  starts with empty ones, as today. Recipes, preferences, log and targets always stay the person's own.
- **Sharing:** a recipe can be read by its owner's household, and by anyone with its public link. Whoever is signed
  in can save a copy from the link.
- **MCP tools**, 14 instead of 23:
  - Recipes: search, get, create, update, generate a photo. Update changes only the parts that are sent, so setting
    nutrition needs no tool of its own.
  - One tool reads what a suggestion needs: everyone's preferences, the groceries, the planned days asked for, and the
    person's own targets.
  - Change the preferences, the meal plan, the groceries.
  - What planned days need, and adding them.
  - The food log: read it, and change it (add, correct, delete in one tool). Set the targets.
- **Targets with Claude:** `set_targets` exists; what is new is that the MCP tells Claude how to get there: ask what is
  missing (such as goal, weight, height, age, sex, training), a few questions at a time; propose the four values with
  the reasoning, and say that they are an estimate; save them after a yes. CEPI calculates nothing and keeps only the
  four values: the answers stay in the conversation, and Claude doesn't write them into the preferences, which the
  household's other Claudes read. This works in every Claude app, because it is in the MCP and not in a skill.
- **Preferences as memory:** the one text per person now also holds how they plan, shop and cook. Claude offers to add
  what lasts, best once a plan is settled, and saves it after a yes; it doesn't ask what the text answers, and the text
  goes before the MCP's general advice. The household's Claudes read it, so private things stay out, and Settings, the
  invitation and the page that connects an app say what it holds and who reads it.
- **Planning with Claude** needs no skill: the MCP's instructions go from ideas to groceries. Suggest, agree, save the
  plan, add what it needs; the same for one meal, or for a list without a plan. So every Claude app does it.

## Constraints

- Targets and the log are health data: only their owner reads them. The household's other Claudes never do.
- Two people change the groceries at the same time: neither loses anything. A tick that arrives late must not hide
  that more is needed, nor touch a household the person has left.
- Ticks made without a connection still arrive.
- The migration keeps everything that has a place in the new model: list items, and low or out pantry items, become
  *to buy*; pantry items in stock become *at home*, unless they are on the list too. Recipes don't change.
- Shares by email address are deleted. Copies people saved stay.
- What the MCP tells Claude at the start is cut off at 4,096 characters.
- Claude changes something only when the person asked or agreed.
- Changes to what a household owns take `households.hold_household_alone`.
- No personal data in git, logs or tests.

## Acceptance criteria

- [x] The app has the pages Recipes, Meal plan, Groceries and Food log; Pantry, Shopping list and Shared with you are
      gone.
- [x] An item can be added, changed, moved between *to buy* and *at home*, and removed with undo, at desktop and phone
      width (tested).
- [x] Adding planned days scales and adds up, shows what is at home, and adds nothing twice (tested). Changing or
      removing a meal afterwards leaves the groceries alone (tested).
- [x] A tick moves an item to *at home* at once; unticking it soon after brings back its amounts (tested).
- [x] Ticks made without a connection arrive later, and two members' changes at once lose nothing (tested).
- [x] Accepting an invitation says what will be gone; afterwards the person sees the household's plan and groceries and
      still has their recipes, log and targets (tested).
- [x] A recipe can't be shared by email address any more; its public link and saving a copy still work, and nobody
      outside the household reads it without the link (tested).
- [x] The MCP has the tools above, and one call gives what a suggestion needs, without anyone else's targets (tested).
- [x] Through a real MCP client, targets can be set, and what the MCP tells Claude describes the questions first and says
      that the answers aren't saved.
- [x] No meal skill is left; what the MCP tells Claude at the start covers planning several days, without a store MCP.
- [x] The MCP tells Claude what to remember, to ask first, and what stays out; the app says who reads it (tested).
- [x] The migration is tested with data in the old pantry and list.
- [x] Backend and frontend tests pass; `CLAUDE.md` and the roadmap match.

## Decisions

- 2026-12-22 — Which simplifications? → All five: one Groceries page, no following of plan changes, joining brings only
  recipes, fewer MCP tools, one skill.
- 2026-12-22 — Sharing by email address? → Goes. Public links and saving a copy stay.
- 2026-12-22 — Food log and targets? → Stay. Claude helps to work out the targets by asking.
- 2026-12-22 — Generated photos and ticking without a connection? → Stay.
- 2026-12-22 — Store MCPs? → Not in this epic; they need polishing first.
- 2026-12-22 — Ticking in the shop? → Bought at once, with a way to undo; no **Done shopping**.
- 2026-12-22 — The body details behind the targets? → Not saved; only the targets are.
- 2026-12-22 (after the build) — Keep `/week`? → No. It works only in Claude Code inside this repository, and the MCP
  covers most of it; its planning advice moves into the MCP's instructions. Replaces "one skill" above.
- 2026-12-22 (after the build) — Where do planning habits and general things about a person go? → Into the preferences,
  as Claude's memory. It always asks before saving.
- 2026-12-22 — Requirements and the single task T1 → approved.

This replaces earlier decisions: that joining brings pantry, list and planned meals along (roadmap), and that the list
offers an update when the plan changed and that **Done shopping** moves what was bought (shopping-list).

## Open questions


## Deferred

## Tasks

<!-- Filled in Phase 2. One block per task; as few as possible, often just one. -->

### T1 — One path from plan to groceries

- **Status:** done
- **Depends on:** —
- **Goal:** the whole epic: Groceries replace pantry and shopping list in the database, the API, the app and the MCP;
  the simpler rules for the plan, joining and sharing hold; Claude has the smaller set of tools and helps with
  targets; no meal skill is left. What is replaced is removed, not left beside the new.
- **Done when:** every acceptance criterion above is met. In the running environment, with made-up data and temporary
  users (removed again), the scenarios are walked through at desktop and phone width, with the connection cut once,
  and those with Claude through a real MCP client.
- **Notes:**
  - Built: `groceries.py` and `grocery_needs.py` with migration 0015 in place of the pantry and shopping list; the
    **Groceries** page with **To buy** and **At home** (`/groceries`); 14 MCP tools, with `get_overview` for what a
    suggestion needs; sharing by public link only; `/week` as the only meal skill
    (removed afterwards, see Decisions).
  - What was just bought stays in sight, and can be unticked, for 3 hours. That also shows something that was moved to
    *at home* another way, such as by undoing **Used up**.
  - `get_overview` names the parts that didn't fit in one answer, to be read with a call of their own.
  - Tests: 493 in the backend, 237 in the frontend. Walked through in Chrome at 375 and 1200 px with two temporary
    users, the connection cut at both widths; the users and their data are removed again.
  - Claude's scenarios ran through the MCP SDK's client with the real sign-in, against a second, temporary backend on
    the same database: this environment lets only invited addresses connect an app, and the made-up ones aren't.
  - Not checked: a conversation in which Claude itself asks for the details and proposes targets, and `/week` run by
    Claude; only the tools and what the MCP tells Claude were. No photo was generated.

## Review

Updated after `/week` was removed and the preferences became Claude's memory; all tests ran again.

2026-12-22, by the planning session, in the running environment with two temporary users (removed again).

- **Built:** Groceries in place of pantry and shopping list, the simpler rules for the plan, joining and sharing, 14 MCP
  tools, targets worked out with Claude, and no meal skills. The change removes about 2,500 lines more
  than it adds.
- **Tests:** 495 backend and 237 frontend tests pass; Ruff, oxlint, the production build and the schema check are clean.
- **Checked over HTTP:** adding planned days, scaled and never twice; a changed and a removed meal; ticking, unticking
  and a late tick; removing with undo; 16 changes by two members at once; joining and leaving; reading as an outsider,
  by public link and saving a copy.
- **Checked through the MCP**, over HTTP on a second backend with its own `ALLOWED_EMAILS`: planning, needs, a partial
  recipe update, targets, and the overview, which leaves out the other member's targets. What the MCP tells Claude at
  the start has 3,991 characters, close to the limit of 4,096.
- **Checked in the browser:** at phone width ticking, unticking, a tick without a connection that arrived after a
  reload, planned meals, and what the app says before joining; at desktop width **Used up**, editing, removing with
  undo, and sharing.
- **Acceptance criteria:** all met. The migration was checked by its tests and by reading.
- **Not checked:** a conversation in which Claude works out targets or plans a week, and a real phone.
