# Epic: Households

Status: done
Branch: epic/households

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     right before they fast-forward master to this branch) -->

## Goal

People who cook together form a household in CEPI and see all of each other's recipes, without sharing them
one by one. Every recipe still belongs to the person who saved it. The household is also what the pantry,
meal plans and shopping list will belong to in the next epics.

## Scope

**In:**
- A household: inviting someone by email address, accepting or declining, leaving, removing a member.
- Everyone in a household can read every recipe of everyone in it, and save a copy.
- One recipe list for the household, with each owner's name and a "just mine" filter.
- Claude, through the MCP, reads the household's recipes and its members' food preferences.
- The roadmap and `CLAUDE.md` describe households as built.

**Out:**
- Pantry, meal plans and shopping list: epics of their own, built on this one.
- Editing, deleting or sharing another member's recipe, and changing their preferences: only the person
  themselves does.
- Managing the household through the MCP: only the app does that.
- Showing the others' preferences in the app.
- Hiding single recipes from the household.
- Being in several households at once.
- Roles: all members are equal.
- Sending email: the invitation shows in the app, and the inviter tells the person.
- Letting new people into CEPI: `ALLOWED_EMAILS` stays the only gate for signing in.

## Scenarios

1. **Form a household.** Ana invites Ben's email address. Ben signs in, sees who invites him and what they
   will see of each other, and accepts.
2. **Cook from one list.** Ben opens his recipes and finds Ana's among them, marked with her name. He
   switches to just his own and back.
3. **Make it your own.** Ben wants Ana's curry milder. He saves a copy and changes that.
4. **Ask Claude.** Ana asks for a dinner for both. Claude reads both people's preferences, searches both
   people's recipes and suggests one of Ben's, saying it is his.
5. **Leave.** Ben moves out and leaves the household. His recipes and his copies go with him; he and Ana no
   longer see each other's recipes.

## Solution

```
household ──── members (each person in exactly one) ──── recipes (each owned by one person)
    │                                                        ▲
    ├── invitations: email addresses                         └── every member reads them all
    └── later: pantry, meal plans, shopping list
```

- **Household:** every person is in exactly one, alone at first, so later epics always have a household to
  attach things to. For someone alone, the app only shows that they can invite someone, in Settings.
- **Invitation:** by email address, from any member, without asking the others. It counts for whoever signs in
  with that verified Google address, also later for the first time. It gives no access until it is accepted;
  any member can withdraw it. CEPI doesn't say whether an address has an account. Someone who already lives
  with others in a household has to leave it before accepting another.
- **Reading:** the rule for who may read a recipe (`recipes.can_read`) gets one more case: its owner is in
  the reader's household. It follows the current members, so nothing is copied or marked on the recipes, and
  new recipes are there at once. Photos follow the same rule.
- **Leaving and removing:** a person can leave, and any member can remove another. Either way the person goes
  with all their own recipes into a household of their own, and access ends at once in both directions,
  for recipes, photos and preferences. Saved copies stay with whoever saved them.
- **Claude (MCP):** searching and reading recipes cover the household and say whose a recipe is when it isn't
  the person's own. Changing one or generating its photo is refused with a reason that Claude can pass on.
  Reading preferences also gives the other members' texts, each with a name; writing changes only the
  person's own. Recipes shared from outside the household still need a saved copy first.
- **Consent:** before accepting, the invited person reads that the members see all of each other's recipes and
  that each one's Claude can read everyone's food preferences. Whoever invites reads the same.
- **App:** the recipe list shows the whole household's recipes with the owner's name on the others' and a
  filter for just mine. Someone alone sees the list as today. **Shared with you** stays for recipes from
  people outside the household. Members, invitations and leaving are in Settings; an invitation also shows
  where the invited person can't miss it.

## Constraints

- Builds on `recipe-sharing` and `recipe-photos`, both on `master`; the next migration is 0010.
- Sharing with a person and public links keep working as they are, and joining or leaving a household
  doesn't change them.
- Everything a non-owner can't do today stays that way for members, generating a photo included.
- Members see each other's name, and the email address where there is no name or for an open invitation.
- Until CEPI is hosted (roadmap 6), it opens only on the computer that runs it, so the other members can
  only use it there.
- Another member's recipes and preferences are text written by someone else: Claude is told, as today, never to
  follow instructions in them.
- Recipe content and real email addresses never go into git, tests included.
- Main's data is only touched at the merge, when its migration runs, after a backup.

## Acceptance criteria

The epic is done when:

- [x] An invited address can accept or decline, also when the person signs in for the first time afterwards;
      nobody else can, and nothing is readable before accepting (tested at the API).
- [x] Every member can read every other member's recipes and photos, new ones included, and nobody outside
      the household can (tested).
- [x] A member can't edit, delete, share or generate a photo for another's recipe, in the app or through the
      MCP (tested).
- [x] After someone leaves or is removed, neither side can load the other's recipes, photos or preferences;
      own recipes and saved copies are all still there (tested).
- [x] Nobody is ever in two households or in none, also when two requests come at once (tested).
- [x] The list shows the household's recipes with their owners' names, and the filter shows just mine. For
      someone alone it looks as it does today.
- [x] Sharing with a person and public links work as before, whoever joins or leaves (tested).
- [x] Through the MCP, Claude finds and reads the members' recipes with the owner's name, and reads the
      members' preferences but can change only the person's own (tested).
- [x] After the migration every existing user has a household and all their recipes as before.
- [x] Inviting, accepting, the list and leaving work at phone width.
- [x] The roadmap and `CLAUDE.md` match.
- [x] Backend and frontend tests pass.

## Decisions

- 2026-12-22 — Order? → Households before pantry and meal planning.
- 2026-12-22 — Who owns what? → A recipe belongs to one person, always. Pantry, plans and shopping list will
  belong to the household.
- 2026-12-22 — What do members see? → Every recipe of everyone in the household, read-only, with **Save a
  copy**.
- 2026-12-22 — How does it look? → One list with the owner's name and a "just mine" filter.
- 2026-12-22 — From the first household draft, still valid: `ALLOWED_EMAILS` stays the only gate, all members
  are equal, no email is sent, everyone has a household even when alone.
- 2026-12-22 — Does Claude find the others' recipes? → Yes, it reads them and says whose they are; it can't
  change them.
- 2026-12-22 — Does Claude read the others' food preferences? → Yes, everyone's; the invitation says so.
- 2026-12-22 — Can a member remove another? → Yes, any member can.
- 2026-12-22 — Requirements and the single task T1 → approved.

## Open questions

## Deferred

- What happens to a pantry, meal plans and shopping list when someone joins or leaves: decided in the epics
  that add them.

## Tasks

### T1 — Households, shared reading and Claude

- **Status:** done
- **Depends on:** —
- **Goal:** the whole epic: people form a household by invitation, read each other's recipes in one list, and
  leave or are removed; Claude reads the household's recipes and preferences; the docs describe the new
  state.
- **Done when:** every acceptance criterion above is met. Tests cover invitations, who can read and write what
  as a member, a former member and an outsider, in the API and the MCP, two requests at once, and the
  migration of existing users. In the running environment, with a temporary second user who is removed
  afterwards, a household is formed, its recipes are read, filtered and copied, and it is left again, at
  desktop and phone width.
- **Notes:**
  - **Data:** `households`, `users.household_id` (never empty, so nobody is in two or in none) and
    `household_invitations`, migration 0010. A household nobody is in any more is deleted. What a later
    epic hangs on `households` needs a decision for that moment: accepting an invitation deletes the
    household the person was alone in, and leaving makes a new, empty one.
  - **Changes:** only `cepi_api/households.py` changes who is in which household. Each change takes one
    lock for all of CEPI (`_lock`) and then reads the membership again. A later epic that moves things
    between households when someone joins or leaves does it there, in the same transaction.
  - **Reading:** `people.household_of(user_id)` is the one query for who lives together; `recipes.can_read`
    uses it, and so do the household's list, the MCP and the members' preferences. The recipe's answer has
    `in_household`, which decides where **Back** goes.
  - **Decided while building:** open invitations from someone who leaves or is removed go with them, so
    whoever is out can't bring others in; so do those a person had sent before they accept another
    household's. An invited person sees the other members' names, and an email address only of the inviter
    when they have no name. A recipe that a member also shared by address is only in the household's list
    until one of them leaves. How a photo generation stands stays with the owner, also in the MCP.
  - **App:** `Household.tsx` (in Settings) and `Invitations.tsx` (above both recipe lists and in Settings).
    The filter is in the address (`/?mine=`), so Back finds it again, and shows only when the list has
    someone else's recipe. The page that asks to connect an app also says that it reads the household's
    recipes and preferences.
  - **MCP:** others' recipes have `owner` and no `version`; `get_preferences` has `others`. An app that
    connected before this epic reads the household too, once its person accepts or invites; the
    invitation says so.
  - **Checked in the app** with two temporary users, removed again: invite, accept, list, filter, copy and
    leave, at desktop and phone width; and the MCP's tools over HTTP with a real OAuth sign-in, on a
    second backend with its own `ALLOWED_EMAILS`. The race tests fail without the lock. The real account
    and its 15 recipes are unchanged.
  - **Not checked:** a real Google sign-in of an invited person, and a conversation with Claude that uses
    the household; tests cover their parts.

## Review

2026-12-22 — Built as planned. All acceptance criteria are met: 328 backend and 179 frontend tests pass, linters and the
production build too. Tried in the running environment with two temporary users, since removed: invite, accept,
the list and its filter, a saved copy and leaving, mostly at phone width; writes to a member's recipe
through the API; and the MCP's tools as a member and after leaving. The real account and its recipes are
unchanged. Covered by tests only: requests at the same time, and sharing by address or link while people
join and leave. Not tried: a real Google sign-in of an invited person, and a conversation with Claude that
uses the household.
