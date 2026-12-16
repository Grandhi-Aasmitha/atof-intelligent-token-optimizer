"""Read-only foundation inventory. No source reads, model calls or live claims."""
import json
from .registry import FeatureRegistry
from .engines.registry import EngineRegistry
from .readiness import readiness
from .adapter_policy import inventory

def status():
    registry, engines = FeatureRegistry(), EngineRegistry()
    report = readiness(registry=registry, engines=engines)
    catalog = {f.id for f in registry.all()}
    executable = {e.feature_id for e in engines.capabilities()}
    declared = {f.id for f in registry.all() if f.implemented}
    checks = {
        "catalog_has_48_distinct_features": len(catalog) == 48,
        "engine_catalog_consistent": executable == declared,
        "readiness_covers_catalog": {r["id"] for r in report["features"]} == catalog
            and sum(report["counts"].values()) == len(catalog),
        "adapter_ids_unique": len({a["id"] for a in inventory()}) == len(inventory()),
    }
    return {"schema":"atof-foundation/1","checks":checks,"passed":all(checks.values()),
            "feature_counts":report["counts"],"feature_total":report["total"],
            "engine_ids":sorted(executable),"features":report["features"],
            "adapters":inventory(),"live_copilot_verified":False,
            "provider_savings_verified":False}

def main():
    result = status()
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
