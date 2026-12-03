"""Unified capability and activity inventory; never infer connection from labels."""
from .analytics import history, recorded_usage
from .control import snapshot

def status():
    rows=history(200)
    latest=rows["records"]
    usage=recorded_usage(200)
    groups=[
        ("application","Application adapter","SDK dispatch / REST prepare",lambda r:r.get("application_effects") is not None,
         "Owned sender; provider usage depends on sender receipt"),
        ("codex","Codex managed gateway","Approved local Responses forwarding",lambda r:r["agent"]=="codex" and r["transport"]=="owned_adapter",
         "Fresh provenance-correlated tool output only"),
        ("workspace","Workspace adapters","Copilot native hooks / Copilot, Claude and Codex MCP",
         lambda r:bool(r.get("native_event")) or r["transport"] in ("mcp_explicit","vscode_chat_tool"),
         "Host controls acceptance; no unrestricted native interception"),
    ]
    paths=[]
    for ident,name,transport,pred,scope in groups:
        records=[r for r in latest if pred(r) and r["source_kind"] not in ("developer_test","synthetic_test","controlled_validation")]
        item=records[0] if records else None
        paths.append({"id":ident,"name":name,"transport":transport,"scope":scope,
            "recent_records":len(records),"latest_request_id":item["request_id"] if item else None,
            "latest_delivery":item["delivery_status"] if item else None,
            "latest_native_reason":item.get("native_reason") if item else None,
            "provider_usage_records":sum(u["source"]=="codex_gateway_upstream" for u in usage) if ident=="codex" else
                sum(u["source"]=="copilot_host_journal" for u in usage) if ident=="workspace" else
                sum(r.get("application_effects",{}).get("input_tokens") is not None for r in records),
            "live_verified":False})
    return {"paths":paths,"control":snapshot(),"analytics_enabled":rows["enabled"],"provider_savings_verified":False}
