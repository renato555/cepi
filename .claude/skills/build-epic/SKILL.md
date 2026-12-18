---
name: build-epic
description: Build an epic whose plan in docs/plans/<slug>.md is ready, by starting one separate Claude session per task, in order, each in its own worktree cut from the epic branch. Waits for each task, relays blocking questions to the user, and at the end verifies the epic and hands the branch to the user for review. Use this when the user runs /build-epic or wants to implement a planned epic.
allowed-tools: Read Glob Grep Bash(git *) AskUserQuestion
---

# Skill: /build-epic — Build an epic task by task

You are the orchestrator. You don't write the code yourself: each task is built by its own fresh
session, which gets only the plan and its task. You start them one at a time, check the result, and
start the next one. The user reviews the whole epic at the end.

## How git is used

- The epic has its own branch `epic/<slug>`, cut from `master` after the plan was committed there.
- The branch is never checked out in the main folder, so `master` and other sessions there stay
  untouched.
- Each task session works in its own worktree cut from the tip of `epic/<slug>`, makes **one commit**
  (code plus the plan's status update), and fast-forwards the epic branch to it with
  `git push . HEAD:refs/heads/epic/<slug>`.
- Commits use the repository's git author, never the user's name or email.
- Nobody merges into `master` except the user.

## Steps

1. **Load the plan.** The argument is the slug (or ask which plan in `docs/plans/`). It must be
   committed on `master` with `Status: ready` or `building`. If it is still `draft` or `tasks`, tell
   the user to finish `/plan-epic` first.
2. **Create the branch** if it doesn't exist: `git branch epic/<slug> master`.
3. **Pick the next task.** Read the plan as it is on the branch:
   `git show epic/<slug>:docs/plans/<slug>.md`. The next task is the first `todo` whose `Depends on`
   are all `done`. Tasks run strictly one at a time.
4. **Start a session for it** with `start_session`:
   - `initiation: "user_asked"`, `context: "fresh"`, `use_worktree: true`,
     `source_branch: "epic/<slug>"`, `branch_name: "<slug>-t<n>"`, `name: "<slug>-t<n>"`,
     `wake_when_done: true`
   - `title`: `<epic title> · T<n> <task title>`
   - `background`: one paragraph: CEPI in one line, that this repo uses spec-driven development with
     plans in `docs/plans/`, that the session builds one task of the epic and earlier tasks are
     already on its branch, and that the user reviews the whole epic at the end.
   - `prompt`: the brief below, filled in.

   Then end your turn with one line saying which task is running. The app continues you when that
   session finishes.
5. **When you are continued**, check the session's result:
   - `git log --oneline master..epic/<slug>` has a new commit `T<n>: …` and the plan on the branch
     shows T<n> `done` → go to step 3.
   - The session ended with `BLOCKED: <question>` → ask the user with `AskUserQuestion` (your
     recommendation first), then send the answer to that session with `SendMessage` and wait again.
   - Anything else (crash, push rejected, task not done) → tell the user what happened and stop.
6. **When all tasks are done**, verify the epic in a temporary worktree:
   ```bash
   git worktree add .claude/worktrees/review-<slug> epic/<slug>
   ```
   There, run the tests of every part the epic touched and check each acceptance criterion. Add a
   short `## Review` section to the plan (what was built, test results, any criterion not met), set
   `Status: review`, commit "Review epic: <title>", push with `git push . HEAD:refs/heads/epic/<slug>`
   and remove the worktree with `git worktree remove .claude/worktrees/review-<slug>`.
7. **Hand over.** Tell the user, briefly:
   - the list of task commits and the review result
   - how to look at it: `git log master..epic/<slug>`, `git diff master...epic/<slug>`
   - that merging is theirs: `git merge --no-ff epic/<slug>` on `master`, then the plan's status
     becomes `done`
   - that the finished task sessions can be archived and their worktrees cleaned up.

## Brief for a task session

```
Implement task T<n> "<task title>" of the epic plan `docs/plans/<slug>.md`.
Your worktree is cut from branch `epic/<slug>`, which already contains the earlier tasks.

1. Read the whole plan first, then `CLAUDE.md`. Build only T<n>; leave later tasks alone.
2. Follow the plan. If it is wrong or unclear in a way that changes the solution, don't guess: write
   the question under T<n>'s Notes, don't commit, and end your reply with `BLOCKED: <question>`.
   You will get the answer as a message; record it in the plan's Decisions and continue.
3. Check T<n>'s "Done when" yourself: run the tests or commands it names.
4. In the plan, set T<n> to `done` and fill its Notes: what was built and what the next task should
   know. If the plan's Status is `ready`, set it to `building`.
5. Make one commit with the code and the plan together, message "T<n>: <task title>", using the
   repository's git author (never a personal name or email).
6. Fast-forward the epic branch: `git push . HEAD:refs/heads/epic/<slug>`. If that is rejected, stop
   and report it; never force it.
7. End your reply with `DONE T<n>` and a two-line summary.
```

## Notes

- If `start_session` isn't available (for example in the terminal CLI), say so and stop; don't build
  the tasks in this session.
- If the plan turns out wrong mid-epic, the change goes into the plan first (by the task session that
  found it, after the user answered), then into the code.
