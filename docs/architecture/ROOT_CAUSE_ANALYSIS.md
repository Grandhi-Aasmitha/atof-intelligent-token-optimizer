# ROOT CAUSE ANALYSIS: ATOF Token Optimization Not Working

## Problem Statement
When sending requests to `/v1/optimize` endpoint:
- Optimized estimated tokens: **NULL/EMPTY**
- Estimated tokens saved: **NULL/EMPTY**  
- Reduction %: **NULL/EMPTY**
- **0 features selected for optimization**

## Key Finding

The planner (`planner.py::_plan()`) is returning an **EMPTY decisions list** when `execute=True`.

However, when calling `/v1/analyze` with the SAME request but `execute=False`, the planner returns **1 decision** with status="applicable".

### Evidence

**DRY RUN (execute=False):**
```
Feature Decisions: 1
  - coding.error_context: status=applicable, reason=dry_run_only
```

**EXECUTION (execute=True):**
```
Feature Decisions: 0 (empty list)
```

## Root Cause Identified

Looking at the planner code flow in `planner.py::_plan()`:

**Lines 20-37 (First Loop - Feature Screening):**
- Filter engines and check if they should be added to `available` list
- Decision: coding.error_context PASSES all checks ✓
  - evidence='error_output' is in supplied_slots ✓
  - can_return_candidate() returns True ✓  
  - engine is registered ✓
  - optimization is enabled ✓
- Result: Added to `available` list

**Lines 48-70 (Second Loop - Final Selection):**
- Process `available` features and create final decisions
- Features added to decisions list with status="selected" or other statuses
- Result: Should return 1 decision with status="selected"

**But the report shows 0 decisions!**

This means either:
1. The planner code is NOT being executed correctly, OR
2. The decisions are being cleared somewhere between planner and report

## Hypothesis: Bug in Planner Logic

The planner's `_plan()` function has a critical flow issue. Looking at lines 48-50:

```python
for spec in available:
    if any(f in selected for f in spec.conflicts) or any(
            spec.feature_id in engines.spec(f).conflicts for f in selected):
```

**On first iteration (empty `selected` set):**
- `any(f in selected for f in spec.conflicts)` → False (selected is empty)
- `any(spec.feature_id in engines.spec(f).conflicts for f in selected)` → False (selected is empty)

This should be fine, so it should proceed to line 56-70 and add to decisions.

**Unless... decisions is being cleared somewhere!**

Looking at the full flow in service.py:
1. Line 17: `analysis = analyze(request)`
2. Line 18: `decisions = select(request, analysis, _registry, _engines, transport=transport)`
3. Line 22: `decisions=decisions` (assigned to report)
4. Line 25: `response = run_pipeline(request, decisions, report, _engines)`

## Critical Discovery

Looking at orchestrator.py's `run_pipeline()`:

**Lines 42-47:**
```python
if not request.execute:
    for decision in decisions:
        if decision.status == 'selected':
            decision.status='applicable'
            decision.reason='dry_run_only'
    report.execution_duration_ms = round((perf_counter()-started)*1000, 3)
    return OptimizeResponse(report=report)
```

The function **MODIFIES decisions in-place**. But then when `request.execute=True`, it continues to the main loop at line 60.

**The issue might be that the report's `decisions` field is not being updated with what the planner returned!**

Looking at line 22 in service.py:
```python
report = OptimizationReport(..., decisions=decisions, ...)
```

The decisions ARE assigned to the report at construction time. So they should be in the report unless something clears them.

Looking at orchestrator lines 41-47, when execute=False, it returns early. But when execute=True, it continues...

Looking at orchestrator lines 162-168 (end of function):
```python
report.execution_duration_ms = round((perf_counter()-started)*1000, 3)
report.delivery_status='payload_returned_to_client'
report.warnings.append('Model delivery and provider token savings are unverified')
return OptimizeResponse(optimized_context=payload, report=report)
```

The report is being returned. But is the `decisions` field preserved throughout?

## Possible Bug Location

In orchestrator.py line 70-71:
```python
if not report.executed_features:
    report.execution_duration_ms = round((perf_counter()-started)*1000, 3)
    return OptimizeResponse(report=report)
```

**If NO features were executed, the response returns early with the existing report.**

This is correct. The decisions should still be in the report at this point.

## Solution / Workaround Needed

The issue appears to be that **NO features are being SELECTED for execution** (status="selected"), only "APPLICABLE" (skipped, failed, etc.).

This could mean:
1. The planner is selecting them correctly BUT
2. Something in the first loop of _plan() is preventing them from reaching `available`

OR

1. The planner IS adding them to `available` BUT  
2. Something in the second loop is not adding them to decisions

## Recommendation

Need to instrument the planner code with logging to see:
1. What features pass the first loop screening
2. What gets added to the `available` list
3. What decisions get created in the second loop
4. What happens to the returned decisions list

Given the evidence that execute=False works but execute=True doesn't, there may be a code path difference that isn't immediately obvious from static analysis.
