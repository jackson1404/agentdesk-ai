# AgentDesk AI — repository engineering guidelines

Apply these principles to all future changes, not only the ticket workflow.

- Keep behavior and milestones explicit. Preserve existing interfaces, data, and
  tested business behavior unless the change explicitly requires a migration.
- Keep modules focused and dependencies one-directional. Share stable contracts
  and helpers instead of duplicating data parsing, validation or provider logic.
  Prefer simple, typed functions and composition over unnecessary abstraction.
- Use LLMs for language understanding and draft generation, not authorization,
  arithmetic, database access, or business decisions. Treat model outputs as
  untrusted; validate bounded structured output and ground entities in trusted
  records. Require explicit customer approval for mutating operations.
- Keep mock fixtures deterministic and clearly separate from live inference.
  Do not gate correctly interpreted natural language on fixed English keywords
  in live mode. Fail closed on invalid output, uncertainty, or missing inputs.
- Preserve task-based provider routing. Avoid extra LLM calls and avoid automatic
  paid fallback; log provider/stage outcomes without secrets or unnecessary PII.
- Design for efficient I/O, bounded queries, timeouts, and safe retries. Avoid
  premature optimization; measure latency and resource use before claiming gains.
- Add regression, boundary, and failure-path tests for behavior changes.
  Run the full backend and frontend tests and production build before publishing.
  Do not claim live provider or browser verification when it was not run.
- Keep secrets out of the repo and frontend, and use only synthetic demo data.
  Do not treat the current demo customer's IDs as production authentication.
- Update documentation and roadmap for meaningful architectural changes.
  Keep commits focused and reviewable; do not refactor unrelated working code
  just for style. Disclose residual risks and deferred work in the PR.
