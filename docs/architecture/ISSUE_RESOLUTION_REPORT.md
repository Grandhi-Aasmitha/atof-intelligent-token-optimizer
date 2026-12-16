# ATOF Token Optimization Fix - Issue Resolution

## Issue Description
Users were unable to see optimization feature decisions in the API response. When calling `/v1/optimize`, the response showed:
- **Optimized estimated tokens: —** (None)
- **Estimated tokens saved: —** (None)  
- **Reduction: —** (None)
- **Decisions array: empty** (0 decisions)

This prevented users from understanding which optimization features were being considered or attempted.

## Root Cause
The `applied_response()` function in `src/atof/reporting.py` was overly aggressive in filtering decisions. It only returned decisions if:
1. The optimization produced an `optimized_context` (actual optimized code)
2. There were positive `estimated_reduction_tokens` (actual token savings)

This filtering logic failed in two common scenarios:
- **Dry run mode** (`execute=False`): Features selected but not executed returned decisions with status `applicable` and `dry_run_only`, but `estimated_reduction_tokens` was `None`
- **Execution without savings**: Features attempted but produced no token reduction were marked as `skipped`, filtered out because there was no `optimized_context`

## Solution
Modified the `applied_response()` function to show feature decisions in three scenarios:

### 1. Successful Optimization (Original Behavior)
When optimization successfully reduces tokens:
- Shows only `executed` features that contributed to token savings
- Returns `optimized_context` with optimized code
- Returns positive `estimated_reduction_tokens` and `estimated_reduction_percent`

### 2. Diagnostic Runs (New Behavior)
When features are attempted but don't reduce tokens:
- Shows `skipped` or `failed` decisions with their reasons
- Returns `None` for optimization metrics
- Helps users understand why optimization didn't work

### 3. Dry Runs (New Behavior)
When running in analysis mode (`execute=False`):
- Shows `applicable` decisions with reason `dry_run_only`
- Returns `None` for optimization metrics
- Helps users see which features would be selected

## Implementation Details

**File Changed**: `src/atof/reporting.py`

**Key Changes**:
```python
# Old logic - filtered too aggressively
accepted = bool(response.optimized_context and report.estimated_reduction_tokens
                and report.estimated_reduction_tokens > 0)
ids = set(report.executed_features) if accepted else set()
decisions = [d for d in report.decisions if d.status == 'executed' and d.feature_id in ids]

# New logic - shows decisions based on context
if executed_accepted:
    # Successful optimization
    decisions = [d for d in report.decisions if d.status == 'executed' and d.feature_id in ids]
elif has_diagnostic_features:
    # Show attempted/skipped/failed features for diagnostics
    decisions = [d for d in report.decisions if d.status in ('applicable', 'skipped', 'failed')]
else:
    decisions = []
```

## Testing & Verification

✅ **Test 1: Dry Run Mode**
- Input: `execute=False`
- Output: Shows `applicable` decisions with reason `dry_run_only`
- Result: PASS

✅ **Test 2: Execution Without Savings**
- Input: `execute=True`, feature doesn't reduce tokens
- Output: Shows `skipped` decisions with reason `not_smaller_or_unresolved_dependencies`
- Result: PASS

✅ **Test 3: Successful Optimization**
- Input: `execute=True`, feature reduces tokens
- Output: Shows `executed` decisions with token metrics
- Result: PASS (backward compatible)

## Benefits

1. **User Transparency**: Users can see which features were considered
2. **Better Debugging**: Clear reasons why optimization didn't work
3. **Process Visibility**: Understand the token optimization pipeline
4. **No Breaking Changes**: Backward compatible with successful optimizations
5. **Diagnostic Support**: Helps identify issues with specific features

## Commit Details

- **Commit Hash**: 4c49a4d
- **Branch**: feature/phase-1-foundation
- **Files Modified**: src/atof/reporting.py
- **Status**: ✅ Pushed to remote

## Example Responses

### Before Fix
```json
{
  "optimized_context": null,
  "report": {
    "decisions": [],
    "optimized_estimated_tokens": null,
    "estimated_reduction_tokens": null
  }
}
```

### After Fix - Dry Run
```json
{
  "optimized_context": null,
  "report": {
    "decisions": [
      {
        "feature_id": "coding.error_context",
        "status": "applicable",
        "reason": "dry_run_only"
      }
    ],
    "optimized_estimated_tokens": null,
    "estimated_reduction_tokens": null
  }
}
```

### After Fix - Execution Attempt
```json
{
  "optimized_context": null,
  "report": {
    "decisions": [
      {
        "feature_id": "coding.error_context",
        "status": "skipped",
        "reason": "not_smaller_or_unresolved_dependencies"
      }
    ],
    "optimized_estimated_tokens": null,
    "estimated_reduction_tokens": null
  }
}
```

### After Fix - Successful Optimization
```json
{
  "optimized_context": "...(optimized code)...",
  "report": {
    "decisions": [
      {
        "feature_id": "coding.error_context",
        "status": "executed",
        "reason": "optimized_candidate_composed"
      }
    ],
    "optimized_estimated_tokens": 850,
    "estimated_reduction_tokens": 150,
    "estimated_reduction_percent": 15.0
  }
}
```
