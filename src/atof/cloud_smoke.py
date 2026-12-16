"""One-command synthetic cloud smoke test. No paid calls or retained evidence."""
import argparse
import json
import os
import re
import time
from urllib.parse import urlsplit
import httpx

TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def origin(value, *, allow_loopback_http=False):
    u = urlsplit(value)
    local = allow_loopback_http and u.scheme == "http" and u.hostname in ("127.0.0.1", "::1")
    if (not (u.scheme == "https" or local) or not u.hostname or u.username or u.password
        or u.path not in ("", "/") or u.query or u.fragment):
        raise ValueError("Approved HTTPS origin required")
    return value.rstrip("/")


def check(http, token, *, retries=1, delay=3):
    if not TOKEN.fullmatch(token or ""):
        raise ValueError("Approved smoke credential required")
    auth = {"Authorization": "Bearer " + token}
    checks = {}
    for attempt in range(retries):
        try:
            health = http.get("/health")
            ready = http.get("/ready")
            if health.status_code == 200 and ready.status_code == 200:
                break
        except httpx.HTTPError:
            pass
        if attempt+1 < retries:
            time.sleep(delay)
    else:
        raise ValueError("Health or readiness unavailable")
    checks["health"] = health.json().get("scope") == "cloud_candidate_only"
    checks["ready"] = ready.json().get("status") == "ready"
    checks["unauthenticated_denied"] = http.get("/v1/features").status_code == 401
    catalog = http.get("/v1/features", headers=auth)
    catalog.raise_for_status()
    checks["feature_catalog"] = catalog.json().get("count") == 48
    caps = http.get("/v1/cloud/capabilities", headers=auth)
    caps.raise_for_status()
    checks["api_contract"] = caps.json().get("api_version") == "atof-cloud/1"
    body = {"task":"Analyze the application error", "context":"heartbeat ok\n"*150+"RuntimeError: database unavailable",
            "context_type":"error_output", "ide":"api", "authorized":True}
    denied = http.post("/v1/optimize", headers=auth, json={**body,"authorized":False})
    checks["explicit_authorization"] = denied.status_code == 403
    plan = http.post("/v1/detect", headers=auth, json=body)
    plan.raise_for_status()
    checks["feature_detection"] = "coding.error_context" in plan.json()["selected_features"] and plan.json()["executed"] is False
    result = http.post("/v1/optimize", headers=auth, json=body)
    result.raise_for_status()
    r = result.json()
    checks["candidate_fidelity"] = (r["status"]=="candidate_prepared" and r["fidelity_status"]=="passed"
        and r["executed_features"]==["coding.error_context"] and "RuntimeError: database unavailable" in (r["optimized_context"] or ""))
    paired = http.post("/v1/compare", headers=auth, json=body)
    paired.raise_for_status()
    p = paired.json()
    a,b = p["off"],p["on"]
    checks["on_off_reduction"] = (not a["executed_features"] and b["executed_features"]==["coding.error_context"]
        and a["original_estimated_tokens"]==b["original_estimated_tokens"]
        and a["optimized_estimated_tokens"]==a["original_estimated_tokens"]
        and p["estimated_tokens_saved"]==a["optimized_estimated_tokens"]-b["optimized_estimated_tokens"]>0)
    checks["measurement_boundary"] = all(x["measurement_level"]==1 and x["provider_savings_verified"] is False
        and x["model_consumption_verified"] is False and x["actual_provider_tokens_saved"] is None for x in (p,r))
    checks["no_model_calls"] = p["model_calls"]==0
    checks["local_mcp_not_exposed"] = http.get("/dashboard",headers=auth).status_code==404 and http.get("/mcp",headers=auth).status_code==404
    return {"status":"PASS" if all(checks.values()) else "FAIL","checks":checks,
        "original_estimated_tokens":a["original_estimated_tokens"],"optimized_estimated_tokens":b["optimized_estimated_tokens"],
        "estimated_tokens_saved":p["estimated_tokens_saved"],"measurement_level":1,
        "provider_savings_verified":False,"actual_provider_tokens_saved":None,
        "scope":"synthetic remote API checks; not live Copilot or provider usage"}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--allow-loopback-http",action="store_true",help="Only for local container CI")
    parser.add_argument("--wait",type=int,default=1,choices=range(1,61),metavar="1..60")
    args=parser.parse_args(argv)
    try:
        url=origin(args.url,allow_loopback_http=args.allow_loopback_http)
        with httpx.Client(base_url=url,timeout=15,follow_redirects=False,trust_env=False) as http:
            report=check(http,os.environ.get("ATOF_SMOKE_TOKEN"),retries=args.wait)
        print(json.dumps(report,indent=2))
        return 0 if report["status"]=="PASS" else 1
    except (OSError,ValueError,KeyError,TypeError,httpx.HTTPError):
        print(json.dumps({"status":"FAIL","detail":"Check approved HTTPS connectivity, credentials and API readiness.",
                          "provider_savings_verified":False}))
        return 1

if __name__=="__main__":
    raise SystemExit(main())
