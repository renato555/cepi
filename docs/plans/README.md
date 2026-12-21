# Epic plans

Large features are built spec-first. Each epic has one plan here, `<slug>.md`, which is the single
source of truth for what the solution looks like and what is left to do.

Each epic is built in its own dev environment: a worktree in `.worktrees/<slug>` on branch
`epic/<slug>`, with its own running app and databases (see the `/dev-start` skill). Everything for the
epic, the plan included, is committed on that branch and reaches `master` in one fast-forward.

1. **`/dev-start create <slug>`** (in your environments session, from the main checkout) creates the
   environment and offers a session in its worktree for the next step.
2. **`/plan-epic <slug>`** (in the environment) — write the plan with Claude: goal, scope,
   scenarios, solution at the system level, constraints and acceptance criteria. Claude questions you
   until nothing relevant is unclear, then breaks the plan into a few large tasks (often just one)
   in the same file. The plan is committed on `epic/<slug>`.
3. **`/build-epic <slug>`** (in the environment) — Claude starts one fresh session per task, in
   order, all in the environment's worktree. Each task ends in one commit on `epic/<slug>` that also
   updates its status in the plan.
4. **Review and test** — when all tasks are done, Claude checks the acceptance criteria in the
   running environment and hands it to you. You try it at the environment's URL.
5. **Approve** — Claude sets the plan to `done` and commits it. You fast-forward `master`:
   `git merge --ff-only epic/<slug>` in the main checkout.
6. **`/dev-start delete <slug>`** (in your environments session) stops the environment, drops its
   databases, removes the worktree and deletes the merged branch.

Plan status: `draft` → `tasks` → `ready` → `building` → `review` → `done`.
