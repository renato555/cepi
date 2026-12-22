---
name: finish-epic
description: Finish an epic the user has tested and approved - mark its plan done, squash its commits into one, rebase it onto master (resolving conflicts by meaning, migrations included), run the tests, fast-forward master, delete the epic's dev environment and archive its chats. Use this when the user runs /finish-epic, or approves a built epic and wants it merged, landed or cleaned up.
---

# Skill: /finish-epic — Land an approved epic and clean up

The last step after `/plan-epic` and `/build-epic`. It ends with one commit on `master`, no environment
and no open chats for the epic.

Running this skill is the user's approval of the epic and their go-ahead to move the local `master`. It
isn't a go-ahead to push, to delete the environment without asking (step 6), or to start `main`.

## 1. Check

Run it in the epic's worktree (`.worktrees/<slug>`, branch `epic/<slug>`), normally in the session that
planned or built it. The argument is the slug; without one, take it from the branch. Stop and tell the
user when:
- the plan's `Status` isn't `review` or `done`: the epic isn't built and checked yet (`/build-epic`)
- `git status --porcelain` shows anything here
- another session is still working in this worktree (`list_sessions`: same `cwd`, state `working`)
- the main checkout isn't on `master`, or isn't clean:
  `git -C <main> status --porcelain --branch`

`<main>` is the parent of `git rev-parse --path-format=absolute --git-common-dir`.

Then see what is ahead: `git log --oneline master..HEAD` and `git log --oneline HEAD..master`.

## 2. Mark done and squash

Set the plan's `Status: done`. Note the old tip (`git rev-parse HEAD`), then:

```bash
git add docs/plans/<slug>.md
git reset --soft "$(git merge-base master HEAD)"
git commit -m "<Epic title>"
```

One line, the epic's title as in earlier epics ("Recipe sharing"): no body, no trailer, the repository's
own git author. `git diff --stat <old tip> HEAD` must show the plan's status line and nothing else.
Something that isn't part of the epic (like a new skill) stays a commit of its own.

Squash before rebasing: then each conflict comes up once.

## 3. Rebase onto master

Skip this when `master` has nothing new. Otherwise first understand what came in, because the worst
conflicts are the ones git doesn't report:

- Read the plans of the epics that landed since, and `git diff $(git merge-base master HEAD)..master`.
- List the files both sides changed, and the functions, API fields, rules and texts one side changed and
  the other uses.

**Migrations.** When both sides added some, git sees no conflict (the file names differ), but the numbers
clash and Alembic has two heads. Master's stay as they are; the epic's move behind them. Before the
rebase, while the epic's own files are still here, take both of the environment's databases back to the
last shared migration. They remember the old number and would otherwise skip master's migration:

```bash
cd app/backend && set -a && . ../../.dev/env && set +a
uv run alembic downgrade <last shared>
DATABASE_URL="$TEST_DATABASE_URL" uv run alembic downgrade <last shared>
```

This drops what the epic's tables hold in the environment. If the user keeps anything there that isn't in
`cepi_main`, ask first. After the rebase give the epic's migrations the next numbers (file name,
`revision`, `down_revision`, docstring, and mentions in tests, code and the plan). `uv run alembic heads`
must show exactly one.

**Resolving.** Run `git rebase master`. For each conflict:
- Find out what each side wanted, from its plan and the code around it, and write the version that does
  both. Never take one side whole (`--ours`, `--theirs`) just to get through; in a rebase, "ours" is
  `master`.
- Where one side renamed, moved or changed the meaning of something, carry the other side's use of it
  along, also in files without a conflict.
- Rules about who may read or change what: keep the stricter combination that still meets both plans, and
  check every new way to read data against it.
- Docs (`CLAUDE.md`, the roadmap, skills): describe the state with both epics in it.
- Lockfiles: resolve the manifest, then regenerate the lockfile with its tool.
- When both can't be true at once, that is a product decision: ask with `AskUserQuestion`, your
  recommendation first, and record the answer in the plan.

Then compare `git diff master HEAD` with the epic's diff from before: everything that is missing or new
must be explained by a conflict you resolved. `git rebase --abort` and the old tip are the way back.

## 4. Test

Run `python3 .claude/skills/dev-start/cepi_env.py start` (dependencies, migrations), then the tests, linters
and build of every part the epic or the rebase touched, as in `/build-epic` step 6. If the rebase brought
anything in, also try in the running app what the two sides share, with temporary users that you remove
afterwards.

Fix what the rebase broke, in the same commit (`--amend`). If something is wrong that the user would
notice, or the fix changes what they approved, show them before going on.

## 5. Move master

1. **Back up main's data** when the epic has migrations, since the next start of `main` runs them:

   ```bash
   (umask 077; docker exec cepi-postgres pg_dump -U cepi -Fc cepi_main \
     > <main>/.dev/backups/cepi_main-before-<slug>-$(date +%Y%m%d-%H%M%S).dump)
   ```

   Check that it is there and readable: `docker exec -i cepi-postgres pg_restore -l < <file>`.
2. `git -C <main> merge --ff-only epic/<slug>`. If it refuses, `master` moved again: back to step 3. Never
   force it.
3. `git merge-base --is-ancestor epic/<slug> master` must succeed before anything is deleted.

Don't push unless the user asks.

## 6. Delete the environment

The dry run, from outside the worktree and with `master`'s copy of the script:

```bash
(cd <main>/.worktrees && python3 ../.claude/skills/dev-start/cepi_env.py delete <slug>)
```

It must say that the branch is merged. Look whether the environment's database holds anything of the
user's that `cepi_main` doesn't (recipes, photos, preferences), without printing the content. Then ask with
`AskUserQuestion`: what is deleted, that it can't be undone, and what would be lost, if anything. Name
the chats that step 7 archives in the same question. On a yes, run it again with `--yes`.

From here on this session's folder is gone: start every command with `cd <main>/.worktrees &&`.

## 7. Archive the chats

The epic's chats are those whose `cwd` is its worktree (`list_sessions`). Leave the environments session,
other epics' chats and general ones alone; when it isn't clear whether one belongs, ask.

1. Archive the others with `archive_session`. One that is still working stays; say so.
2. Write the user the closing report first, because archiving this session ends it: the commit on
   `master`, conflicts and how they were resolved, test results, the backup, what was deleted and
   archived, and what is left:
   - `/dev-start` in the main checkout runs the new migrations on main's data
   - environments that are still open and now behind `master`, with any migration number they share with
     this epic
3. Archive this session last (`archive_session` with `self`), if it is one of the epic's.

Without the session tools (for example in the terminal CLI), list the chats for the user to archive.
