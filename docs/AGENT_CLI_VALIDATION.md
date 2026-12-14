# Explicit synthetic CLI validation

This opt-in command is a test of the owned adapter, not automatic native chat
interception. Install an approved native Codex or Claude executable on PATH,
authenticate using the host's usual process, and use a supported explicit model
ID. On Windows this preview accepts native .exe files, not shell wrappers.

In either IDE select Validate Codex or Claude Dispatch (Synthetic A/B), choose
the agent, model, and order. Enable both global and agent policy first.
Confirm two model requests (quota may be consumed). The OFF arm uses the
per-request flag, not a persisted policy change; the ON arm respects current
policy. The test sends a fixed synthetic diagnostic, not selected source files.
Codex runs in read-only sandbox mode in a temporary directory; Claude uses
plan mode and disables tools. Host configuration and organization restrictions
are retained. Do not use the preview where headless agent execution is not
approved. Failures are never retried automatically.

Read the ATOF Validation Console (VS Code) or the dialog/idea.log (IntelliJ).
Compare both orderings under the same model and host configuration, inspect
quality and input/output/cache counts, and repeat before drawing conclusions.
A host-reported token difference can be negative. Unknown counts remain null.
These are host totals, not independent proof of model input or billing.
The test requires both answers to contain the exact expected JSON result.
No user prompt, answer or CLI stderr is persisted by the comparison code.

Live authenticated acceptance is required before a team rollout. The CI tests
use fake host outputs and do not make paid model requests.
