# Phase 4 — VS Code normal Copilot hook integration (0.13.1)

Install the matching managed Windows runtime and VSIX. Existing IntelliJ
packages are not changed by this phase. Use VS Code's Copilot harness in a
trusted local single-folder workspace. ATOF offers automatic optimization
once; alternatively run "ATOF: Enable Automatic Copilot Optimization".
Confirm the explicit consent dialog. No extra login, manual token, Python
path or port with the managed Windows installation. This hook setup works
independently of an older/conflicting MCP registration. MCP setup remains
separate and optional for authorized source retrieval.

ATOF installs one workspace file .github/hooks/atof-native-local.json with
six documented camelCase events and stable installed runtime script path.
Do not commit this machine-specific file. Review other hook sources for
duplicates and ensure enterprise policy permits execution. Modified/old
files are never overwritten. "ATOF: Remove Automatic Copilot Hooks" removes
only the exact managed entry. Existing legacy hooks need manual review.
Use Agent Customizations > Hooks with Copilot selected; start a new session.
Do not use the deprecated Local harness for this acceptance test.

userPromptSubmitted is observation-only: config-file modifiedPrompt output
is ignored by Copilot. userPromptTransformed can return a reducing candidate
for a recognized diagnostic prompt, preserving the exact user instruction
and a narrowly recognized generated current_datetime wrapper; arbitrary host
attachments or unknown framing are skipped. postToolUse supports recognized
successful terminal error output and all-passing pytest logs, preserving
required diagnostic evidence and existing shell footer. Unsupported tools,
failed results, exact reproduction tasks, sensitive/unknown evidence and
nonreducing candidates are unchanged (arbitrary terminal results cannot
be classified as user exact-reproduction intent without correlation).
No private Copilot APIs, network proxy, credentials or permission override.
The managed hook checks service identity before sending evidence, respects
global OFF and fails open with {} on errors. The common engine and final
delivery gate remain responsible for candidate fidelity and estimates.
No inferred turn IDs: use explicit host identifiers when available.

Normal test prompt (no ATOF mention):
  Analyze the application error in atof-test-error.log and recommend a fix.
  Read it using the terminal without modifying any files.
Create a synthetic log containing 150 identical "heartbeat ok" lines followed
by "RuntimeError: database unavailable". Approve normal Copilot tool use.
If Copilot uses a supported successful terminal result, a postToolUse
replacement can be prepared. Alternatively paste the log directly after
"Analyze the following error log:" and a blank line to exercise transformed
prompt replacement. Use Native Integration Diagnostics and dashboard history.
Expected records: prompt_observed, transformed_prompt_replacement_prepared
or replacement_prepared. Unsupported requests are observed or skipped.
MCP discovery and tool selection are still host-controlled; no promise of
automatic interception of every prompt. Local candidate estimates are not
verified provider token savings or proof that the host consumed the candidate.
Existing tests run real hook processes against simulated host payloads.
Live VS Code acceptance and matched provider usage remain required.

References:
https://docs.github.com/en/copilot/reference/hooks-reference
https://code.visualstudio.com/docs/agent-customization/hooks
