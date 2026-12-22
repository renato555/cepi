---
name: plan-epic
description: Start an epic-level feature with spec-driven development, inside the epic's own dev environment (worktree on branch epic/<slug>). Together with the user, iteratively write a plan in docs/plans/<slug>.md that describes how the solution should look at the system level, question the user on everything unclear that matters, then break the plan into tasks in the same file and commit it on the epic branch. Use this when the user runs /plan-epic or wants to plan a large feature before building it.
allowed-tools: Read Glob Grep Write Edit Bash(git status:*) Bash(git add:*) Bash(git commit:*) Bash(git log:*) Bash(git diff:*) Bash(git branch --show-current:*)
---

# Skill: /plan-epic — Write the spec for an epic

An epic is built in two steps: first a spec (this skill), then the tasks are built one by one in
separate sessions (`/build-epic`). The spec is the only thing those sessions share, so it must be
complete enough that someone who never saw this conversation can build each task from it.

The plan lives in `docs/plans/<slug>.md` and follows `template.md` in this folder.

Every epic has its own dev environment: a worktree in `.worktrees/<slug>` on branch `epic/<slug>`,
with its own running app and databases (see `/dev-start`). The plan is written and committed there, and
reaches `master` only with the finished epic, when the user approved it (`/finish-epic`).

## Phase 0 — Check where you are

Run `git branch --show-current`.
- `epic/<slug>`: good; the slug is the part after `epic/`.
- Anything else (e.g. `master` in the main checkout): stop. Tell the user an epic is planned in its
  own environment: from their environments session, `/dev-start create <slug>` creates it, then run
  `/plan-epic <slug>` in a session in `.worktrees/<slug>`. Don't write the plan here.

## Phase 1 — Requirements

1. **Name the epic.** Get a short title from the user's request (ask if there is none). The slug is
   the branch's. If `docs/plans/<slug>.md` already exists, read it and continue from its `Status`
   instead of starting over.
2. **Read the context** before writing anything: `CLAUDE.md`, other plans in `docs/plans/`,
   and the code and docs the epic touches. Note existing decisions the epic must respect.
3. **Write a first draft** from the template with what you already know. Mark every gap in
   `Open questions` instead of guessing. Save the file after every round, so nothing lives only in
   the conversation.
4. **Question the user.** Use `AskUserQuestion`, at most 4 questions per round, each with your
   recommended option first. Ask only what changes the solution:
   - scope: what is in, what is explicitly out
   - who uses it and the main scenarios, end to end
   - the parts of the system, what each is responsible for, where data lives and who owns it
   - interfaces between parts (MCP tools, API, screens, at a coarse level)
   - sign-in, permissions, privacy, cost, limits, what happens when something fails
   - conflicts with earlier decisions or other plans; say so plainly
   Challenge vague answers and point out trade-offs. Don't ask about details that the implementer can
   decide later (names, styling, file layout).
5. **Record every answer** in `Decisions` (one line, with the date) and fold it into the sections
   above. Move questions to `Decisions` once answered, or to `Deferred` if the user postpones them.
6. **Repeat** until `Open questions` is empty. Then show the user a short summary of the solution and
   ask whether the requirements are complete. On yes, set `Status: tasks`.

Keep it at the system level: what the solution is and how its parts fit, not how each function is
written. A reader should understand the whole design in a few minutes.

## Phase 2 — Tasks

1. **Break the plan into as few tasks as possible** under `## Tasks`, using the task block from the
   template. Each task is built by a capable AI in a fresh session with the whole plan in front of
   it. It handles a large change across database, API, frontend, tests and docs in one go; every
   extra task costs a new session that has to read everything again.
   - **Start from one task for the whole epic** and split only for a reason below. Most epics end up
     with one or two tasks; for more than three, tell the user what forces each split.
   - Good reasons to split: the user has to decide on or review something midway that the rest builds
     on; a risky step on real data should be checked on its own; the work is clearly too big for one
     session (e.g. two separate subsystems).
   - Not reasons to split: different layers (database, API, frontend), cleanup or removals, tests,
     docs, a tidier order of steps, or a smaller diff.
   - Example: removing old storage, a new table with its API, converting existing data with the
     user's review, and a UI on top is two tasks, not four: all the code, then the conversion.
   - `Goal` says what must be true at the end, not the steps to get there; the session plans those.
   - Each task ends in one commit. Order them so each builds only on earlier ones; fill `Depends on`.
   - `Done when` must be checkable: a test that passes, a command that works, a screen that shows X.
   - Every acceptance criterion of the epic is covered by at least one task.
2. **Review the tasks with the user** (`AskUserQuestion`: approve, or what to change). Iterate.
3. On approval set `Status: ready`.

## Phase 3 — Commit

Commit only the plan file, on `epic/<slug>` (check again that it is the current branch), with the
repository's own git author (never the user's personal name or email):

```bash
git add docs/plans/<slug>.md
git commit -m "Plan: <short epic name>"
```

The message is that one line (no body, no trailer). Don't stage anything else, even if other files are changed, and don't push or merge. Then tell the
user the plan is ready and that `/build-epic <slug>`, run in this same worktree, starts the build.

## Notes

- The plan is written in English, short and plain. No code beyond an interface sketch where it
  really helps.
- If during the build the plan turns out wrong, the plan is updated first, then the code.
