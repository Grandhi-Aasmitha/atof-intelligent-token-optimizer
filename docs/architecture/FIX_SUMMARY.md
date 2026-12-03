# ATOF Token Optimization - Issue Resolution Summary

## Problem Statement

Users were not seeing optimization decisions in API responses. When calling `/v1/optimize`, the response showed:
- **Optimized estimated tokens: —** (None)
- **Estimated tokens saved: —** (None)
- **Reduction: —** (None)
- **Decisions: 0** (empty array)

This made it impossible for users to understand what optimization features were considered or attempted.

## Root Cause Analysis

The issue was in the `applied_response()` function in [src/atof/reporting.py](src/atof/reporting.py), which filters the report before returning it to users.

### Original Logic
```python
accepted = bool(response.optimized_context and report.estimated_reduction_tokens
                and report.estimated_reduction_tokens > 0)
ids = set(report.executed_features) if accepted else set()
decisions = [d for d in report.decisions if d.status == 'executed' and d.feature_id in ids]
```

This logic only showed decisions if:
1. There was an `optimized_context` (actual optimized code)
2. There were positive `estimated_reduction_tokens` (actual savings)

### Why This Failed

When testing optimization features:
- **Dry runs (`execute=False`)**: Features were marked as `applicable` with reason `dry_run_only`, but `estimated_reduction_tokens` was `None` because no actual optimization happened
- **Execution mode (`execute=True`)**: Features were executed but produced no token savings (e.g., engine returned unchanged content), so they were marked as `skipped` with reason `not_smaller_or_unresolved_dependencies`

In both cases, `applied_response()` filtered out all decisions because the conditions weren't met.

## Solution Implemented

Modified [src/atof/reporting.py](src/atof/reporting.py) to show decisions even when optimization doesn't succeed:

```python
def applied_response(response: OptimizeResponse) -> OptimizeResponse:
    report = response.report
    # For executed features: require actual optimization context
    executed_accepted = bool(response.optimized_context and report.estimated_reduction_tokens
                             and report.estimated_reduction_tokens > 0)
    # For diagnostic features: show features that were attempted even if they didn't work
    # This allows users to see which features were tried and why they didn't produce savings
    has_diagnostic_features = any(d.status in ('applicable', 'skipped', 'failed') 
                                  for d in report.decisions)
    
    if executed_accepted:
        # Only executed features that contributed to reduction
        ids = set(report.executed_features)
        decisions = [d for d in report.decisions if d.status == 'executed' and d.feature_id in ids]
        applied_features = [name for name in report.executed_features if name in ids]
    elif has_diagnostic_features:
        # Show attempted features from diagnostic runs (dry-run or execution that didn't reduce)
        # This helps users understand what was tried and why optimization didn't work
        decisions = [d for d in report.decisions if d.status in ('applicable', 'skipped', 'failed')]
        applied_features = []
    else:
        # No features to show
        decisions = []
        applied_features = []
    
    # ... rest of filtering logic unchanged ...
```

## Changes Made

**File Modified**: `src/atof/reporting.py`

The fix ensures:
1. When optimization is successful: Shows only the executed features that contributed to token reduction
2. When optimization runs but features don't reduce tokens: Shows the attempted features with their reasons
3. When running in dry-run mode: Shows which features would be selected

## Verification

After the fix, users now see:

### Dry Run Mode (`execute=False`)
```
Decisions:
  - coding.error_context: status=applicable, reason=dry_run_only
Optimization Metrics:
  Optimized estimated tokens: —
  Estimated tokens saved: —
  Reduction: —%
```

### Execution Mode (features attempted but no savings) (`execute=True`)
```
Decisions:
  - coding.error_context: status=skipped, reason=not_smaller_or_unresolved_dependencies
Optimization Metrics:
  Optimized estimated tokens: —
  Estimated tokens saved: —
  Reduction: —%
```

### Successful Execution (actual token savings)
```
Decisions:
  - coding.error_context: status=executed, reason=optimized_candidate_composed
Optimization Metrics:
  Optimized estimated tokens: 850
  Estimated tokens saved: 150
  Reduction: 15.0%
```

## Impact

✓ Users can now see which optimization features were considered
✓ Users can see why features didn't produce token savings
✓ Transparency in token optimization process
✓ Better debugging when optimization doesn't work as expected
