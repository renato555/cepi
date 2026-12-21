# Epic: Recipe sharing

Status: done
Branch: epic/recipe-sharing

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     right before they fast-forward master to this branch) -->

## Goal

A recipe can leave its owner's collection: the user sends it to someone who uses CEPI, or gives anyone a
link to read it. The other person can keep a copy and change it without touching the original. Households
come later, together with meal planning, which is what they are really for.

## Scope

**In:**
- Sharing a recipe with a person, by email address, and stopping it again.
- A read-only link for anyone, without signing in, which can be turned off.
- **Save a copy:** the shared recipe becomes the reader's own, photo included.
- A unique ID in every recipe's address.
- The roadmap and `CLAUDE.md` describe sharing and the later place of households.

**Out:**
- Households, and anything several people edit together.
- Sharing a whole collection at once; the household will do that.
- Editing someone else's recipe: only the owner changes it.
- Sharing through the MCP. A saved copy is the reader's own recipe, so Claude finds it like any other.
- Sending email or messages: the user tells the person or passes the link on.
- Letting new people into CEPI: `ALLOWED_EMAILS` stays the only gate for signing in.
- A public gallery, comments, ratings, search engines.
- Hosting. Until CEPI has a public address, a link only opens on the computer that runs it.

## Scenarios

1. **Share with a person.** On a recipe's page Ana chooses **Share** and enters Ben's email address. Ben
   signs in and finds the recipe under **Shared with you**. Ana's later corrections show there too.
2. **Share a link.** Ana creates a link and sends it to a friend, who opens it on a phone without an
   account and reads the recipe, photo and scaling included.
3. **Keep it.** Ben saves a copy, halves the chilli in it, and Ana's recipe stays as it was.
4. **Stop.** Ana turns the link off or removes Ben. The recipe is gone for them; Ben's copy stays.

## Solution

```
recipe (one owner) ──┬── shares: email addresses ──▶ "Shared with you" (signed in)
                     └── link: random token ───────▶ public page (no sign-in)
                                                          │
                              Save a copy ◀───────────────┘
                                   └──▶ a new recipe, owned by the reader
```

- **Ownership doesn't change.** A recipe belongs to one person, as today. Only the owner edits, deletes
  and shares it.
- **Share with a person:** a recipe and an email address. The person reads the live recipe, not a copy.
  It counts for whoever signs in with that verified Google address, also if they first sign in later.
  The owner sees whom a recipe is shared with and can remove them; the reader can remove it from their
  own list. CEPI doesn't say whether an address has an account.
- **Link:** at most one per recipe, off until the owner creates it. Its address holds a long random token,
  not the recipe's ID, so it can't be guessed. It works until it is turned off; turning it on again makes
  a new one.
- **Public page:** the live recipe, its photo and the servings picker, read-only, with "Shared by" and the
  owner's name. Nothing else of the owner's can be reached from it, and never their email address.
  Search engines are told not to list it.
- **Save a copy:** creates the reader's own recipe through the existing save functions, photo included.
  From then on the two have nothing to do with each other. From a link it needs signing in first.
- **Addresses:** `/recipes/<readable title>-<ID>`, for example `/recipes/spaghetti-carbonara-k3v9x2`. The ID
  is unique across CEPI and never changes, and it alone finds the recipe. The readable part follows the
  title and may be wrong or outdated. The stored slug, unique per owner until now, goes. The ID gives no
  access: another person's recipe still answers 404 unless it is shared with the user. Today's addresses
  without an ID stop working.
- **App:** **Share** on the recipe's page opens the people and the link; **Shared with you** is a
  place of its own next to the gallery and says whose each recipe is.

## Constraints

- **Builds on `cepi-mcp`,** on `master` since 2026-12-22: this epic's migration comes after 0007, and the
  links the MCP's tools return use the new addresses.
- `recipe-photos` is being planned at the same time and also changes the recipe's page.
- Every way to read a recipe is checked in the backend: owner, shared with the user's address, or a valid
  link token. Photos follow the same rule. Writing is for the owner alone.
- Stopping a share works at once, for the photo too, apart from what a browser has already loaded.
- The token never reaches other sites (no `Referer`) and isn't written to logs.
- Recipe content and real email addresses never go into git, tests included.
- Main's data is only touched at the merge, when its migration runs, after a backup.

## Acceptance criteria

The epic is done when:

- [x] A recipe shared with an address shows up for the person who signs in with it, also if they sign in
      for the first time afterwards, and for nobody else (tested at the API).
- [x] A link opens the recipe with its photo without signing in; a wrong or turned-off token answers like
      a missing page (tested).
- [x] The public page and its API answer don't contain the owner's email address (tested).
- [x] After sharing stops, neither the recipe nor its photo can be loaded any more (tested).
- [x] A copy has the same content and photo and belongs to the reader; later changes on either side don't
      show on the other (tested).
- [x] No reader can edit, delete or share someone else's recipe (tested).
- [x] Two people, or one person, can have recipes with the same title, each with its own address. An
      address keeps working after a rename.
- [x] All existing recipes have an ID after the migration, and the MCP's links open them.
- [x] Sharing, the shared recipes and the public page work at phone width.
- [x] The roadmap and `CLAUDE.md` match.
- [x] Backend and frontend tests pass.

## Decisions

- 2026-12-22 — Households or sharing first? → Sharing. A household is mainly for planning meals together,
  so it comes with that. (Replaces this plan's first draft, and the roadmap's "recipes move to the
  household in the households epic".)
- 2026-12-22 — Who owns a recipe? → One person, always.
- 2026-12-22 — Ways to share? → With a person in the app, and a read-only link for anyone.
- 2026-12-22 — Can the other person change it? → Only their own saved copy.
- 2026-12-22 — Same recipe name for two people? → Yes. Every recipe has a unique ID in its address; share
  links use a random token that can be turned off.
- 2026-12-22 — What does a person get? → The live recipe, read-only, and **Save a copy**.
- 2026-12-22 — A whole collection at once? → No, one recipe at a time.
- 2026-12-22 — Does the public page say whose recipe it is? → Yes, the name; never the email address.
- 2026-12-22 — Branch? → A new environment, `recipe-sharing`; `households` stays free for its own epic.
- 2026-12-22 — Old addresses without an ID? → They stop working.
- 2026-12-22 — Can Claude share a recipe? → No, only the app.
- 2026-12-22 — Requirements and the single task T1 → approved.

## Open questions

## Deferred

- **Households**, until meal planning. The idea so far: a person is in one household and its members can
  use each other's recipes, which stay their own. Still open then: what happens to the others' meal plans
  when someone leaves, and whether members can edit each other's recipes. Answered on 2026-12-22 for the
  first draft and likely still right: `ALLOWED_EMAILS` stays the only gate, all members are equal,
  invitations are shown in the app and not emailed, and everyone has a household even when alone.

## Tasks

### T1 — Recipe addresses, sharing, public page and copies

- **Status:** done
- **Depends on:** —
- **Goal:** the whole epic: recipes have addresses with a unique ID, in the app and in the MCP's answers;
  a recipe can be shared with a person and by link, and both can be stopped; the reader can save a copy;
  the docs describe the new state.
- **Done when:** every acceptance criterion above is met. Tests cover who can read a recipe and its photo
  in each way, stopping, copies, wrong and turned-off tokens, what the public answer contains, writes by a
  reader, addresses after a rename, and the migration of existing recipes. In the running environment,
  with a temporary second user who is removed afterwards, a recipe is shared, read, copied and stopped,
  and the link is opened without signing in, at desktop and phone width.
- **Notes:**
  - **Addresses:** `cepi_api/addresses.py`. The ID is `recipes.code`, 6 random consonants and digits, so it
    never looks like the last word of an old address. The UUID stays the key inside the API and the MCP.
    Migration 0008 gives existing recipes a code and drops the slug; its downgrade makes new slugs from
    title and code, not the old ones.
  - **Sharing:** `cepi_api/sharing.py`, tables `recipe_shares` and `recipe_links`. `recipes.can_read` is the
    one rule for signed-in readers, for the recipe and its photo; `/api/shared/<token>` is the only other
    way in. The link's token is stored as it is, so the owner can copy the link again.
  - **Tokens in logs:** a filter on Uvicorn's access log writes `[token]`, also inside `?next=`. For the
    hosting epic: a proxy in front has logs of its own that need the same, and `/shared/` pages should
    get an `X-Robots-Tag: noindex` header there (now the API's answers have it, and the page a meta tag).
  - **App:** `ShareDialog`, `SharedWithYou` (in `Gallery.tsx`), `PublicRecipe`, `SaveCopy`. `RecipeView` in
    `RecipeDetail.tsx` is the recipe itself; what one can do with it comes in as its children.
  - **`recipe-photos`** also changes the recipe's page and needs a migration: rebase it onto this one, and
    let its button go into `OwnerActions`.

## Review

2026-12-22 — Built as planned. All acceptance criteria are met: 246 backend and 155 frontend tests pass, linters and the
production build too. Tried in the running environment with two temporary users, since removed: share by address,
read, save and change a copy, open the link signed out, stop both, at desktop and phone width. Not tried: a
real Google sign-in from a public link and back; tests cover its parts.
