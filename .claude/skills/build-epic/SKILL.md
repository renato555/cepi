---
name: build-epic
description: Build an epic whose plan in docs/plans/<slug>.md is ready, inside the epic's dev environment (worktree on branch epic/<slug>), by starting one fresh Claude session per task, in order, in that same worktree. Waits for each task, relays blocking questions to the user, then verifies the epic in the running environment and hands it to the user to test, approve and fast-forward master. Use this when the user runs /build-epic or wants to implement a planned epic.
allowed-tools: Read Glob Grep Edit Bash(git *) Bash(python3 .claude/skills/dev-start/cepi_env.py:*) Bash(uv run *) Bash(npm test:*) Bash(npm run *) AskUserQuestion
---

# Skill: /build-epic — Build an epic task by task

You are the orchestrator. You don't write the code yourself: each task is built by its own fresh
session, which gets only the plan and its task. You start them one at a time, check the result, and
start the next one. The user tests and approves the whole epic at the end.

## How git and the environment are used

- The epic has its own dev environment (see `/dev-start`): a worktree in `.worktrees/<slug>` with branch
  `epic/<slug>` checked out, its own running app and its own databases. The plan was committed there
  by `/plan-epic`. You run in that worktree.
- Tasks run strictly one at a time, so each task session works **in this same worktree**, directly on
  `epic/<slug>`, and makes one commit there. Nothing is pushed and no other branches or worktrees are
  made. The task can check its work against the environment's running app and database.
- While a task session runs, nobody else edits this worktree (you only wait).
- Commits use the repository's git author, never the user's name or email, and a one-line message
  of at most ~50 characters with no body or trailer (see CLAUDE.md).
- Only the user moves `master`: they fast-forward it to `epic/<slug>` when the epic is approved.

## Steps

1. **Check the place and the plan.** The argument is the slug (or ask which plan in `docs/plans/`).
   - `git branch --show-current` must be `epic/<slug>`. If not, tell the user to run `/build-epic` in
     the epic's environment (`.worktrees/<slug>`; `/dev-start create <slug>` makes one) and stop.
   - The plan must have `Status: ready` or `building`. If it is still `draft` or `tasks`, tell the
     user to finish `/plan-epic` first.
   - `git status --porcelain` must be empty. If not, show the user what is uncommitted and stop.
2. **Make sure the environment runs:** `python3 .claude/skills/dev-start/cepi_env.py start`. Note its web and API URLs
   for the brief.
3. **Pick the next task** from `docs/plans/<slug>.md`: the first `todo` whose `Depends on` are all
   `done`.
4. **Start a session for it** with `start_session`:
   - `initiation: "user_asked"`, `context: "fresh"`, `use_worktree: false` (it runs in this
     worktree), `name: "<slug>-t<n>"`, `wake_when_done: true`
   - `title`: `<epic title> · T<n> <task title>`
   - `background`: one paragraph: CEPI in one line, that this repo uses spec-driven development with
     plans in `docs/plans/`, that the session builds one task of the epic in the epic's dev
     environment, where earlier tasks are already committed, and that the user reviews the whole
     epic at the end.
   - `prompt`: the brief below, filled in.

   Then end your turn with one line saying which task is running. The app continues you when that
   session finishes.
5. **When you are continued**, check the session's result:
   - `git log --oneline master..HEAD` has a new commit `T<n>: …`, the plan shows T<n> `done` and
     `git status --porcelain` is empty → run `python3 .claude/skills/dev-start/cepi_env.py start` (applies new
     dependencies and migrations; harmless otherwise), then go to step 3.
   - The session ended with `BLOCKED: <question>` → ask the user with `AskUserQuestion` (your
     recommendation first), then send the answer to that session with `SendMessage` and wait again.
   - Anything else (crash, uncommitted changes, task not done) → tell the user what happened and
     stop. Don't clean up the worktree yourself.
6. **When all tasks are done, verify the epic** here, in the running environment:
   - Run the tests and linters of every part the epic touched (backend:
     `cd app/backend && uv run pytest && uv run ruff check .`; frontend:
     `cd app/frontend && npm test && npm run lint && npm run build`; other parts as their READMEs say).
   - Check each acceptance criterion against the running app (its web URL; use the browser pane for
     screens) and database.
   - Add a short `## Review` section to the plan (what was built, test results, any criterion not
     met), set `Status: review`, commit "Review: <short epic name>".
7. **Hand over.** Tell the user, briefly:
   - the list of task commits and the review result
   - where to try it: the environment's web URL; how to read it: `git log master..epic/<slug>`,
     `git diff master...epic/<slug>`
   - that the next step is theirs: test it, then tell you whether it is approved
   - that the finished task sessions can be archived.
8. **On the user's approval:** set the plan's `Status: done`, commit "Done: <short epic name>". Then tell
   the user how to finish:
   - in the main checkout, on `master`: `git merge --ff-only epic/<slug>`
   - then, in their environments session: `/dev-start delete <slug>`.

   If `master` has moved on since the epic branched, the fast-forward fails. Then offer to rebase the
   epic onto `master` here (`git rebase master`, rerun the tests and step 6's checks) and do it only
   on the user's yes.

## Brief for a task session

```
Implement task T<n> "<task title>" of the epic plan `docs/plans/<slug>.md`.
You work in the epic's dev environment: this worktree has branch `epic/<slug>` checked out, with the
earlier tasks already committed. Its app is running: web <web URL>, API <API URL>; its settings
(ports, DATABASE_URL, TEST_DATABASE_URL) are in `.dev/env`.

1. Read the whole plan first, then `CLAUDE.md`. Build only T<n>; leave later tasks alone.
2. Follow the plan. If it is wrong or unclear in a way that changes the solution, don't guess: write
   the question under T<n>'s Notes, don't commit, and end your reply with `BLOCKED: <question>`.
   You will get the answer as a message; record it in the plan's Decisions and continue.
3. Check T<n>'s "Done when" yourself: run the tests or commands it names, and check it against the
   running app where it makes sense. After adding dependencies or migrations, run
   `python3 .claude/skills/dev-start/cepi_env.py start` to apply them.
4. In the plan, set T<n> to `done` and fill its Notes: what was built and what the next task should
   know. If the plan's Status is `ready`, set it to `building`.
5. Make one commit on `epic/<slug>` with the code and the plan together. The message is one line
   of at most ~50 characters, "T<n>: <short task title>" (e.g. "T2: Recipe tables and import"),
   with no body and no Co-Authored-By trailer. Use the repository's git author (never a personal
   name or email).
   Leave the worktree clean. Don't push, don't switch branches, don't create branches or worktrees.
6. End your reply with `DONE T<n>` and a two-line summary.
```

## Notes

- If `start_session` isn't available (for example in the terminal CLI), say so and stop; don't build
  the tasks in this session.
- If the plan turns out wrong mid-epic, the change goes into the plan first (by the task session that
  found it, after the user answered), then into the code.
