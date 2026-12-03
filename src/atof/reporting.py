"""User-facing projection of the internal execution trace.

Only a feature that contributed to the accepted candidate is an applied
feature. The internal trace remains available for explicit diagnostics/tests.
"""
from .core.models import OptimizeResponse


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
    
    ids = {d.feature_id for d in decisions}
    hidden = {d.feature_id for d in report.decisions if d.feature_id not in ids}
    warnings = [w for w in report.warnings if not any(name in w for name in hidden)]
    if any(d.status == 'failed' or d.reason.startswith('fidelity_') for d in report.decisions):
        warnings.append('Some candidate transformations failed or were rejected; original evidence retained.')
    
    projected = report.model_copy(update={
        'decisions': decisions,
        'executed_features': applied_features,
        'executed_feature': applied_features[0] if applied_features else None,
        'engine': report.engine if applied_features else None,
        'stage_results': [s for s in report.stage_results
                          if s.get('feature_id') in ids and s.get('status') == 'executed'],
        'fidelity_checks': [s for s in report.fidelity_checks if s.get('feature_id') in ids],
        'warnings': list(dict.fromkeys(warnings)),
    })
    return response.model_copy(update={'report': projected})
