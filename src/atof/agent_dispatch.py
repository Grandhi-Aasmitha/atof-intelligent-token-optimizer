"""Explicit synthetic CLI A/B experiment. No private endpoints or project input."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from .adapters import AgentAdapter
from .delivery import policy_enabled
from .models import OptimizeRequest
from .runtime import root, private, interpreter, read, probe

MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}")
TASK = ("Analyze only the supplied synthetic diagnostic log. Identify the exception type "
        "and retry limit. Return only a JSON object with keys exception and retry_limit. "
        "Do not use tools, access files, or modify anything.")
EVIDENCE = "heartbeat ok\n" * 150 + "RuntimeError: database unavailable; retry limit=3"


def integer(value):
    return value if type(value) is int and value >= 0 else None


def quality(answer):
    try:
        obj = json.loads(answer)
        return (isinstance(obj, dict) and set(obj) == {"exception", "retry_limit"}
                and obj["exception"] == "RuntimeError"
                and type(obj["retry_limit"]) is int and obj["retry_limit"] == 3)
    except (TypeError, ValueError):
        return False


def parse_host(agent, output):
    if len(output.encode("utf-8")) > 2_000_000:
        raise ValueError("Host response exceeds validation limit")
    if agent == "codex":
        events = [json.loads(line) for line in output.splitlines() if line.strip()]
        if any(not isinstance(e, dict) or e.get("type") in ("turn.failed", "error") for e in events):
            raise ValueError("Host reported failure")
        turns = [e for e in events if e.get("type") == "turn.completed"]
        if len(turns) != 1:
            raise ValueError("Expected one completed turn")
        messages = [e["item"].get("text") for e in events
                    if e.get("type") == "item.completed"
                    and isinstance(e.get("item"), dict) and e["item"].get("type") == "agent_message"]
        u = turns[0].get("usage")
        if not isinstance(u, dict):
            u = {}
        incoming, cached = integer(u.get("input_tokens")), integer(u.get("cached_input_tokens"))
        return {"input_tokens": incoming, "cache_read_input_tokens": cached,
                "cache_creation_input_tokens": None, "output_tokens": integer(u.get("output_tokens")),
                "quality_passed": bool(messages and quality(messages[-1])),
                "actual_model": None, "usage_source": "codex_cli_turn_completed"}
    if agent != "claude":
        raise ValueError("Unsupported agent")
    result = json.loads(output)
    if not isinstance(result, dict) or result.get("type") != "result" or result.get("subtype") != "success" or result.get("is_error") is not False:
        raise ValueError("Host did not return successful result")
    u = result.get("usage")
    if not isinstance(u, dict):
        u = {}
    base = integer(u.get("input_tokens"))
    cached = integer(u.get("cache_read_input_tokens"))
    written = integer(u.get("cache_creation_input_tokens"))
    models = result.get("modelUsage")
    actual = next(iter(models)) if isinstance(models, dict) and len(models) == 1 else None
    if not isinstance(actual, str) or not MODEL.fullmatch(actual):
        actual = None
    return {"input_tokens": base + cached + written if None not in (base, cached, written) else None,
            "cache_read_input_tokens": cached, "cache_creation_input_tokens": written,
            "output_tokens": integer(u.get("output_tokens")), "quality_passed": quality(result.get("result")),
            "actual_model": actual, "usage_source": "claude_cli_result"}


def command(agent, model):
    if agent not in ("codex", "claude") or not MODEL.fullmatch(model):
        raise ValueError("Select a supported agent and valid explicit model ID")
    executable = shutil.which(agent)
    if not executable or not Path(executable).is_absolute() or (os.name == "nt" and Path(executable).suffix.lower() != ".exe"):
        raise ValueError("Approved native CLI executable must be installed on PATH")
    if agent == "codex":
        return [executable, "exec", "--json", "--ephemeral", "--sandbox", "read-only",
                "--skip-git-repo-check", "--model", model, "-"]
    return [executable, "-p", "--output-format", "json", "--permission-mode", "plan",
            "--tools", "", "--disallowedTools", "mcp__*", "--max-turns", "1",
            "--no-session-persistence", "--no-chrome", "--model", model]


def send(agent, args, prompt):
    # Current host authentication and managed policies are retained. No shell,
    # no project files or credentials supplied; only a synthetic input.
    with tempfile.TemporaryDirectory(prefix="atof-synthetic-") as cwd:
        p = subprocess.run(args, input=prompt, text=True, encoding="utf-8", errors="strict",
                           cwd=cwd, capture_output=True, timeout=180, shell=False)
        if p.returncode:
            raise RuntimeError("CLI failed; no automatic retry")
        return parse_host(agent, p.stdout)


def compare(agent, model, sender, *, authorized=False, order="AB"):
    if authorized is not True:
        raise PermissionError("Explicit authorization for two live synthetic requests required")
    if agent not in ("codex", "claude") or not MODEL.fullmatch(model) or order not in ("AB", "BA"):
        raise ValueError("Invalid experiment")
    if not policy_enabled(agent):
        raise ValueError("Global and selected agent optimization must be ON for comparison")
    adapter = AgentAdapter(agent + "_cli_owned")
    arms = {}
    for arm in order:
        if not policy_enabled(agent):
            break
        req = OptimizeRequest(task=TASK, error_output=EVIDENCE, agent=agent,
                              optimization_enabled=(arm == "B"))
        def deliver(prompt):
            return {"usage": sender(prompt), "submitted_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest()}
        r = adapter.dispatch(req, deliver, authorized=True, persist=False)
        answer = r.get("answer")
        report = r["report"]
        arms[arm] = {"host_response_returned": answer is not None,
                     "submitted_sha256": answer["submitted_sha256"] if answer else None,
                     "host_usage": answer["usage"] if answer else None,
                     "original_prompt_estimate": r.get("original_prompt_estimate"),
                     "submitted_prompt_estimate": r.get("prepared_prompt_estimate"),
                     "executed_features": report["executed_features"], "policy": report["control_policy"],
                     "fidelity_status": report["fidelity_status"]}
        if answer is None:
            break
    off, on = arms.get("A", {}), arms.get("B", {})
    a, b = off.get("host_usage") or {}, on.get("host_usage") or {}
    matched = (off.get("host_response_returned") and on.get("host_response_returned")
               and not off.get("executed_features") and bool(on.get("executed_features"))
               and on.get("policy") == "enabled" and on.get("fidelity_status") == "passed"
               and off.get("submitted_sha256") != on.get("submitted_sha256")
               and a.get("quality_passed") is True and b.get("quality_passed") is True)
    # Requested model equality is not independent proof of the actual model.
    model_confirmed = bool(a.get("actual_model") and a.get("actual_model") == b.get("actual_model"))
    before, after = a.get("input_tokens"), b.get("input_tokens")
    delta = before - after if matched and before is not None and after is not None else None
    return {"schema": "atof-agent-cli-validation/1", "agent": agent, "requested_model": model,
            "actual_model_match_confirmed_by_host": model_confirmed, "order": order,
            "off": off or None, "on": on or None, "synthetic_quality_and_delivery_passed": bool(matched),
            "observed_host_input_token_difference": delta,
            "observed_input_reduction_percent": round(100 * delta / before, 2) if delta is not None and before else None,
            "provider_savings_verified": False, "model_consumption_independently_verified": False,
            "note": "Host turn totals, not billed savings. Cache, host framing, model routing and tool behavior may differ. No native chat interception."}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--agent", choices=["codex", "claude"], required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--order", choices=["AB", "BA"], default="AB")
    p.add_argument("--confirm", action="store_true")
    a = p.parse_args(argv)
    try:
        if not a.confirm:
            raise PermissionError("Explicit consent required")
        directory = root()
        private(directory)
        config = read(directory)
        if Path(sys.executable).resolve() != interpreter(directory).resolve() or not config or not config["autostart"] or not probe(config):
            raise ValueError("Use the healthy installed managed runtime")
        args = command(a.agent, a.model)
        print(json.dumps(compare(a.agent, a.model, lambda prompt: send(a.agent, args, prompt),
                                 authorized=True, order=a.order)), flush=True)
        return 0
    except Exception as e:
        # Avoid host stderr, prompts, credentials or arbitrary paths in reports.
        print(json.dumps({"schema": "atof-agent-cli-validation/1", "agent": a.agent,
                          "status": "blocked_or_failed", "error_type": type(e).__name__,
                          "provider_savings_verified": False}), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
