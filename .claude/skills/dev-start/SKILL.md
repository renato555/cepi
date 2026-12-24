---
name: dev-start
description: Run and manage CEPI dev environments. Each environment is a git worktree with its own branch, its own running backend (FastAPI) and frontend (Vite/React) on ports that don't clash, and its own PostgreSQL databases. With no argument, starts the stack in the current worktree (also applies new dependencies and migrations) and reports its URLs. Verbs - create <name> (usually one per epic, branch epic/<slug>), list, start/stop/logs <name>, delete <name> (stack, databases, worktree, merged branch; always confirmed). Use this when the user runs /dev-start, wants to run or restart the app, asks to create, show, stop or delete an environment (e.g. "start a new environment for epic X", "delete environment X"), or a task needs the running app to check its work.
allowed-tools: Bash(python3 .claude/skills/dev-start/cepi_env.py:*) Bash(git worktree list:*) Bash(git status:*) Bash(git log:*) AskUserQuestion
---

# Skill: /dev-start — Run and manage dev environments

An environment is:
- a worktree with its own branch: the main checkout is `main` (slot 0, branch `master`); the others
  live in `.worktrees/<name>`, on branch `epic/<name>` by default, cut from the committed `master`
- a backend on port `8100 + slot` and a frontend on `5200 + slot`
- the databases `cepi_<name>` and `cepi_<name>_test` in the shared `cepi-postgres` container
- an entry in `.dev/environments.json` (git-ignored registry in the main checkout)

`cepi_env.py` in this folder does the work; don't recreate its steps by hand. Run it from the root of
the worktree you are in (the script path below is relative to that root):

```bash
python3 .claude/skills/dev-start/cepi_env.py <command> [args]
```

The user usually keeps one long-running "environments" session in the main checkout for `create`,
`list` and `delete`. Sessions inside an environment mostly use the plain `/dev-start`.

## /dev-start (no argument): run the app here

1. Run `cepi_env.py start`. It makes sure `cepi-postgres` is up, creates the environment's
   databases, writes `.dev/env`, runs `uv sync` and `npm ci` (only when the lockfile changed), runs
   `alembic upgrade head`, starts whatever isn't running yet, and waits until both answer. A worktree
   that isn't registered yet is registered on first start. Add `--skip-install` when dependencies
   haven't changed.
2. Report the web and API URLs it prints, in one or two lines.
3. If it fails, run `cepi_env.py logs` and explain the cause. Fix it only if it is part of the task
   at hand.

Running it again is safe. To restart after a change hot reload doesn't pick up (e.g.
`vite.config.ts`), run `cepi_env.py stop`, then `start`.

## create <name>

"Start a new environment for epic X" means this.

1. Derive the name: the epic's slug, lowercase and hyphenated (e.g. "CEPI MCP" → `cepi-mcp`). If the
   request doesn't make it clear, ask with `AskUserQuestion`, your suggestion first.
2. Run `cepi_env.py create <name>`. It creates branch `epic/<name>` from `master` (or reuses that
   branch if it exists), the worktree, the databases, installs dependencies and starts the stack. For
   work that isn't an epic, pass `--branch <branch>`.
3. Report the worktree path, branch and web URL in a few lines, and stop there. The user opens a
   session in the worktree themselves (e.g. to run `/plan-epic <name>`); don't offer, propose or start
   one.

## list

Run `cepi_env.py list` and show the table as it is. Status is `running`, `stopped`, `partial`,
`unhealthy` (processes up, API not answering) or `missing` (worktree gone; `delete` cleans up the
rest). Add `--json` if you need to process it.

## start <name> / stop <name> / logs <name>

`cepi_env.py start <name>`, `stop <name>`, `logs <name> -n 80`. Without a name they act on the
current worktree. Stopping keeps the worktree and databases. After a reboot, environments are
stopped; start the ones the user needs. Use `logs` when an environment is `unhealthy` or fails to
start, and explain what it shows.

## delete <name>

"Delete environment X" means this, typically after the user fast-forwarded `master` to the epic.

1. Dry run first. `cepi_env.py delete <name>` changes nothing and prints exactly what would happen.
2. Confirm with `AskUserQuestion`, quoting the plan: stop the stack, drop both databases (this can't
   be undone), remove the worktree, and what happens to the branch. Options: delete, or cancel.
   - If the branch is merged into `master`, it is deleted with `git branch -d`; nothing is lost.
   - If it isn't, the default is to keep it. Ask separately, naming the number of commits that would
     be lost, whether to delete it too (`--delete-unmerged-branch`). Recommend keeping it.
   - If the worktree has uncommitted changes, list them and ask whether to discard them (`--force`).
     Recommend cancelling.
   - If a Claude session is still working in that worktree, say so; delete only after it is done.
3. On a yes, run the same command with `--yes` and only the flags the user agreed to.
4. Report what was removed. Mention that sessions that worked in that worktree can be archived.

`main` can't be deleted, and `delete` refuses to run from inside the worktree it deletes.

## Working in an environment

- Settings: `.dev/env` (`CEPI_ENV`, ports, `CEPI_PUBLIC_URL`, `DATABASE_URL`, `TEST_DATABASE_URL`,
  plus the secrets below). Generated; don't edit. Backend and frontend read it, so plain commands
  work in any worktree.
- Backend tests: `cd app/backend && uv run pytest` (uses the environment's `_test` database, migrated
  automatically). Lint: `uv run ruff check . && uv run ruff format --check .`
- Frontend tests: `cd app/frontend && npm test`. Lint: `npm run lint`. Build: `npm run build`.
- New migration: `cd app/backend && uv run alembic revision --autogenerate -m "<what>"`, review it,
  then `/dev-start` applies it.
- Database shell: `docker exec -it cepi-postgres psql -U cepi cepi_<env>` (hyphens in the
  environment name become underscores).
- Logs: `.dev/backend.log` and `.dev/frontend.log`, or `cepi_env.py logs`.

## Secrets

Secrets shared by all environments live in one git-ignored file in the **main checkout**,
`.dev/secrets.env` (`KEY=value` lines). The user writes it once; never commit it, and never print
its values:

```
GOOGLE_CLIENT_ID=….apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=…
ALLOWED_EMAILS=you@gmail.com            # comma-separated; these may sign in without an invite link
RECIPE_PUBLISHERS=you@gmail.com         # comma-separated; these may make their recipes public
```

Every `start` copies it into the environment's `.dev/env` and adds `SESSION_SECRET` (random, kept
across restarts) when the file doesn't set one. If the settings changed, a running backend is
restarted so it sees them. Without the file the app runs, but **Sign in with Google** answers "not
set up in this environment"; backend tests never need it (they fake Google).

Getting the Google client: Google Cloud Console → Google Auth Platform, an External app in
Testing with your account as test user, scopes `openid email profile`, and a **Web application**
client whose authorized redirect URIs are `http://localhost:<web port>/api/auth/google/callback`
for each dev web port (5200–5205). Step by step: `docs/plans/recipe-gallery.md`, Solution → Google
setup.

## Notes

- `cepi-postgres` (port 5433, volume `cepi-pgdata`) is shared and keeps running; it restarts with
  Docker. Never remove it or its volume unless the user asks.
- An environment whose branch predates the app skeleton has no `app/` and can't be started.
