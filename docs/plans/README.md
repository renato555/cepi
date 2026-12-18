# Epic plans

Large features are built spec-first. Each epic has one plan here, `<slug>.md`, which is the single
source of truth for what the solution looks like and what is left to do.

1. **`/plan-epic`** — write the plan with Claude: goal, scope, scenarios, solution at the system
   level, constraints and acceptance criteria. Claude questions you until nothing relevant is unclear,
   then breaks the plan into tasks in the same file. The plan is committed to `master`.
2. **`/build-epic <slug>`** — Claude starts one fresh session per task, in order, on branch
   `epic/<slug>`. Each task ends in one commit that also updates its status in the plan.
3. **Review** — when all tasks are done, Claude checks the acceptance criteria and hands the branch
   to you. You merge it into `master`.

Plan status: `draft` → `tasks` → `ready` → `building` → `review` → `done`.
