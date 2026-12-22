# Epic: Recipe photos

Status: done
Branch: epic/recipe-photos

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     right before they fast-forward master to this branch) -->

## Goal

A recipe that comes in through Claude has no photo, so the gallery fills up with placeholders. With this
epic a photo of the dish can be generated from the recipe itself, in the app or by asking Claude, at a
known and limited cost.

## Scope

**In:**
- Generating a photo for a recipe that has none, from the recipe's own content (Gemini).
- **Generate photo** in the app, and the same as a tool of the CEPI MCP.
- One house style for all of them, and an optional short wish from the user or Claude.
- A quota per person, so that the cost stays limited.
- The `/nanobanana` skill moves to current models and prices; `CLAUDE.md` and the roadmap describe the
  new state.

**Out:**
- Generating without being asked, for example for every new recipe.
- Generating over an existing photo.
- Finding photos on the web.
- Uploading a photo through Claude; uploading stays in the app's form.
- Editing or cropping photos, several photos per recipe, photos of single steps.
- Marking generated photos, or storing that a photo was generated.
- Bringing back `/create-image` (the MCP tool replaces it) and `/recipe-to-html` (the recipe's page does).
- Any language model in CEPI: the image model is the one paid AI feature (roadmap).
- Hosting.

## Scenarios

1. **In the app.** On the page of a recipe without a photo the user chooses **Generate photo**, sees that
   it is being made, and a little later the photo is there, also in the gallery.
2. **Through Claude.** After saving a recipe Claude offers a photo; the user says yes. Claude starts it
   and answers with the link to the recipe's page, where the photo appears.
3. **Not good enough.** The user removes the photo in the recipe's form and generates another one with a
   wish: "in a blue bowl, seen from above".
4. **Quota used up.** The user is told that this month's photos are used up and when there are new ones.
   Uploading a photo still works.

## Solution

```
Recipe page ──▶ recipe routes ──┐
                                ├──▶ photo generation ──▶ Gemini API
CEPI MCP ───────────────────────┘      │  quota, state
                                       ▼
                     existing "set photo" (shrink, clean) ──▶ PostgreSQL
```

- **Photo generation** is one part of the backend that everything else calls. It checks the owner and the
  quota, writes the image request from the recipe, calls Gemini and stores the result through the
  existing photo code, so a generated photo is stored exactly like an uploaded one.
- **It runs in the background.** Starting it answers at once; the recipe says whether a photo is being
  made or the last try failed. The page checks until it is done, and leaving the page doesn't stop it.
  The reason: an MCP tool has to answer within 10 seconds (cepi-mcp plan), and an image can take longer.
- **MCP tool `generate_photo`:** thin like the others: it starts the generation and returns at once.
  `get_recipe` says whether the recipe has a photo, is getting one, or the last try failed. The server's
  instructions tell Claude to generate only when the person asked for it or said yes to an offer. Today
  they say that photos can't be added from there; that changes to: generated yes, uploaded no.
- **The image request** is a fixed text, filled in with the recipe's title, description, ingredients and
  steps, and the wish when there is one; the image model works out from them what the dish looks like.
  The house style is the one of the removed `/create-image` skill (in git history, removed in a683a83):
  photorealistic, natural light, the finished dish in a fitting vessel on a plain table, no text, people
  or hands. The format is 4:3, as the app shows photos, at 1K.
- **The wish** is one short text. It adds to the house style, isn't stored, and is a parameter of the tool
  too, so Claude can describe the dish from the conversation.
- **In the app** the button and the wish stand on the recipe's page, only while the recipe has no photo.
  The page says how many photos are left this month. The edit form offers the same when no photo is
  showing in it, also right after **Remove photo**: **Save and generate photo**.
- **Only without a photo.** A recipe that has one is refused, in the app and in the tool. One generation
  per recipe at a time.
- **Quota:** 30 photos per person per calendar month, a setting. Every image Gemini delivers counts, also
  when it is removed later; a failed try doesn't. Starting reserves a place, so parallel requests can't go
  over it. The count is stored apart from the recipe, so deleting a recipe doesn't give a photo back.
- **Gemini client:** the only code that talks to the image model, replaced by a fake in tests, like
  Google sign-in. The model's name is a setting, because Google retires image models within months.

## Constraints

- Only the recipe's owner can generate its photo; someone else's recipe answers 404.
- The key (`GEMINI_API_KEY`) stays in the backend and in the git-ignored `.dev/secrets.env`; it isn't
  there yet. Without it the app works as before and doesn't offer generating.
- Checked on Google's pages on 2026-12-22: `gemini-nano-banana-3` is the model for new projects, about
  $0.034 per 1K image; no image model has a free tier, so the key needs billing. The model the
  `/nanobanana` skill uses, `gemini-3.1-flash-image-preview`, is listed as shut down since 2026-06-25.
- The recipe's content goes to Google. On the paid tier Google doesn't use it to improve its products;
  in the EEA only the paid tier may serve users. Nothing about the person is sent.
- Every generated image carries Google's invisible SynthID watermark.
- A failed or refused generation leaves the recipe as it was, says so, and can be tried again. One cut
  off by a restart of the backend counts as failed after a few minutes, so no recipe stays stuck.
- Recipe text and wish are only data for the image; whatever they say, the result is only ever stored as
  this recipe's photo, through the same checks as an upload.
- A photo the user added while one is being generated is never overwritten.
- Recipe content and photos never go into git or logs.
- **Builds on `cepi-mcp` and `recipe-sharing`,** both on `master` since 2026-12-22, with this branch
  rebased onto them: this epic's migration is 0009.
- **Shared recipes:** someone a recipe is shared with, or who has its public link, sees the finished photo
  but can't generate one; only the owner can. Whether one is being made, what went wrong and the quota are
  for the owner only: readers get nothing of it, and the public link's answer doesn't have the field. A
  saved copy takes the photo along and uses nobody's quota.
- Households come later. A recipe always belongs to one person and a household doesn't take it over, so
  nothing changes here: the owner generates, from their own quota.

## Acceptance criteria

The epic is done when:

- [x] A recipe without a photo gets a generated one from its page, and the gallery shows it.
- [x] Claude can start a generation through the MCP, gets its answer within 10 seconds, and can see
      later whether the photo is there.
- [x] A recipe that has a photo is refused, in the app and through the MCP (tested).
- [x] While it is being made the page says so, also after a reload; a failure is shown and can be retried.
- [x] A wish changes the picture; without one the house style is used. The result is 4:3.
- [x] When the quota is used up nothing is sent to Gemini and the user is told (tested).
- [x] A photo added in the meantime is never overwritten (tested).
- [x] Nobody can generate for someone else's recipe (tested at the API).
- [x] Without a key the app doesn't offer generating, and everything else works (tested).
- [x] The `/nanobanana` skill makes an image with a current model; `CLAUDE.md` and the roadmap match.
- [x] Tests never call Gemini; backend and frontend tests pass.

## Decisions

- 2026-12-22 — The MCP tool, with `cepi-mcp` not on `master` yet? → Part of this epic; the build waits
  until `cepi-mcp` is merged (it was, the same day).
- 2026-12-22 — When is a photo generated? → Only when someone asks. Claude may offer it.
- 2026-12-22 — A recipe that already has a photo? → No generating; remove the photo first.
- 2026-12-22 — Quota? → 30 per person per calendar month (about $1), changeable as a setting.
- 2026-12-22 — Look? → The house style of the old `/create-image`, plus an optional short wish.
- 2026-12-22 — Mark generated photos? → No, neither shown nor stored.
- 2026-12-22 — `/nanobanana` with its retired model? → Updated in this epic.
- 2026-12-22 — `/create-image` and `/recipe-to-html`? → Neither comes back.
- 2026-12-22 — Requirements and the single task T1 → approved.
- 2026-12-22 — May the build session change the `/nanobanana` skill and `CLAUDE.md` (auto mode had blocked
  it)? → Yes, both.
- 2026-12-22 — Progress while a photo is made? → None: Google documents no
  progress for images, and a bar estimated from the time was tried and removed as not reliable. The page
  shows a turning circle in the photo's place and says that it usually takes about 10 seconds.
- 2026-12-22 — Generating again after removing a photo (the user, testing, didn't find how)? → Also in the
  edit form, where the photo is removed.

## Open questions

## Deferred

## Tasks

<!-- Filled in Phase 2. One block per task; as few as possible, often just one. -->

### T1 — Generated photos in the app and the MCP

- **Status:** done
- **Depends on:** — inside this epic. Before the build: `GEMINI_API_KEY` (a key with billing) is in the
  main checkout's `.dev/secrets.env`, and `/dev-start` has run here since.
- **Goal:** the whole epic: a recipe without a photo gets one from its page or through Claude, within
  the quota; the `/nanobanana` skill works again; `CLAUDE.md` and the roadmap describe the new state.
- **Done when:** every acceptance criterion above is met. Tests use a fake image model and cover the
  quota with parallel starts, a recipe that has a photo, a photo added in the meantime, another user's
  recipe, a failed, refused and interrupted generation, the missing key, the MCP tool, and the page's
  states. In the running environment, with a made-up recipe and a temporary test user (removed again), a
  photo is generated for real once from the page, once with a wish and once through a real MCP client,
  at desktop and phone width; at most 10 real images in all, about $0.35.
- **Notes:**
  - **Built:** `gemini.py` (client for Google's Interactions API), `generation.py` (rules, image request,
    background thread), `saving.add_photo` (never overwrites), migration 0009 `photo_generations`,
    `POST /api/recipes/{id}/image/generate`, `photo_generation` in the recipe's answer,
    `GeneratePhoto.tsx`, the MCP tool and `photo` in `get_recipe`. Settings: `GEMINI_IMAGE_MODEL`,
    `PHOTOS_PER_MONTH`.
  - **How it works:** one row per try holds both the state and the count, and stays when the recipe is
    deleted. A try still running after 5 minutes counts as failed. Months are in UTC. Without a key the
    MCP doesn't list the tool, and its instructions say so.
  - **Gemini, seen for real:** 4:3 at 1K gives 1152 × 864 in about 10 seconds. Billing is on. A blocked
    request is documented as HTTP 400 with a code such as `safety`; an answer in words comes as
    `completed` without an image. Both count as refused. Google doesn't say whether it charges for
    refused images; here they don't count.
  - **Checked in the app** with a temporary user, removed again: a photo from the page at desktop width
    with a reload meanwhile, one with a wish at phone width after removing the first, the gallery, the
    failed and the used-up state (rows put in by hand). Claude Code, signed in through OAuth, saved a
    recipe, only offered a photo, started it after a yes, and saw it later. The temporary user isn't in
    `ALLOWED_EMAILS`, so that ran on a second backend with its own list. The 15 real recipes are
    unchanged.
  - **Not checked:** a real refusal by the safety filter (only with the fake).
  - **`/nanobanana`:** the script now needs only Python and uses the same API as the app; checked by
    making an image and by editing it.
  - **After the user's first test:** generating from the edit form (`PhotoOffer.tsx`, shared with
    the page). For that the owner gets `photo_generation` for a recipe with a photo too. Checked in the app with a temporary user (removed
    again) and one real image: from the form, with a reload while it was being made.
  - **Real images made:** 8 of 10, the planning session's check included, without the user's own.
  - `migrations/env.py` no longer switches off the app's loggers, so the tests that look for private text
    in the log see it.
  - **Rebased onto `master` with `recipe-sharing` (2026-12-22):** the migration moved from 0008 to 0009;
    this environment's database was dumped to `.dev/before-sharing-rebase.dump`, taken back to 0007 and
    upgraded again. `photo_generation` is only in `RecipeDetail` and only filled for the owner;
    `RecipeView` has a place under the photo that only the owner's page uses. Tested: readers and the
    public link see no state and no quota and can't start one, a copy leaves the quotas alone, and the
    migrations from 0007 to 0009.
    Checked in the browser with temporary users (removed again) and a fake image model, so without a new
    real image: the owner generates a photo, the reader and the public page don't offer it but show the
    result. The 15 recipes and their photos are unchanged and open at their new addresses.
