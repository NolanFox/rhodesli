# Model, role and autonomy gate (startup, resume, and every agent dispatch)

Applies to Claude Code and Codex sessions in this repo whenever work is delegated to another model
or agent, and at session start or resume. Generic rule; no private handoffs or receipts belong here.

1. **Newest suitable model, verified.** Check current provider release and actual account
   availability. Record the response-side model and effort from the run's own output (stream or
   session log), not the alias, picker, init echo or self-report. No silent downgrade: an older model
   needs an explicit owner exception; otherwise mark the lane BLOCKED. Standard included tier only;
   no paid fallback, no Fast mode unless the owner authorizes it for that task.
2. **Declare the role separately from the model** at dispatch: `ROLE: autonomous research lead |
   coordinator | bounded specialist | independent reviewer`. A lead needs real repository access, real
   tools and a working delegation path; prove it on the first useful authorized task (a worker's output
   that the lead actually consumed). A one-turn tool-free review is a review, not a lead.
3. **One integrator writes canonical files**; research and review lanes write elsewhere. No fixed
   worker ceiling: size concurrency to measured machine load and provider limits.
4. **Check receipts** with `node scripts/model_role_preflight.mjs --self-test` and
   `node scripts/model_role_preflight.mjs <receipt.json>`. Nonzero means HOLD. A structural pass does
   not prove traces are authentic; an independent reviewer inspects the actual evidence.
5. **Accept only with evidence on the exact candidate**: old-bad/new-good with the same predicate,
   real rendered checks for visitor-facing changes, and a residual-defect list.

Enforcement in this repo: a SessionStart hook prints this gate and runs the validator self-test, and a
PreToolUse hook on `Agent`/`Task` blocks a dispatch whose prompt has no `ROLE:` line and warns when the
`fable` alias is requested (it may not resolve to the newest Fable).
