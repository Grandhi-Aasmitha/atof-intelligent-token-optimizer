# FINAL ROOT CAUSE SUMMARY

## The Issue
When calling `/v1/optimize`, token optimization shows:
- Optimized estimated tokens: NULL
- Tokens saved: NULL
- Reduction %: NULL
- Features used: 0

## Root Cause Found

There are actually TWO issues:

### Issue #1: No features are being SELECTED for execution
- The planner should select coding.error_context for execution
- But the planner is returning an EMPTY decisions list when execute=True
- When execute=False (dry run), it correctly returns 1 decision with status="applicable"

### Issue #2: applied_response() hides planning decisions
- The `/v1/optimize` endpoint wraps the response with `applied_response()`
- `applied_response()` filters decisions to only show "applied" features
- If no optimization happened (optimized_context=None), it clears the decisions list
- This makes it impossible to debug why optimization didn't happen

## Why Features Aren't Being Selected

The planner code looks correct. The analyzer correctly detects error_output. The  planning logic should work.

**But something is preventing features from being selected when execute=True.**

Possible causes:
1. The planner code takes a different code path in execute mode (but we checked and it doesn't)
2. The analyzer is returning different results (needs investigation)
3. The request is being modified before reaching the planner (needs investigation)
4. There's a subtle logic error in the planner that only manifests with real data

## Impact

- `/v1/analyze` (dry run): Shows full planning trace - **this works**
- `/v1/optimize` (execute): Hides all details because optimization fails - **this doesn't work**

## Recommendation

To see the actual planning decisions and why features aren't selected:
- Call `/v1/analyze` endpoint instead of `/v1/optimize`
- It shows the same planning logic without executing
- It doesn't hide the decisions with applied_response()

## Next Steps to Fix

1. Add logging to planner.py _plan() function to see which features pass screening
2. Check if there's a missing condition in the first loop that filters out error_context
3. Verify the request object being passed to planner hasn't been modified
4. Check if there's a code path difference between /v1/analyze and /v1/optimize calls
