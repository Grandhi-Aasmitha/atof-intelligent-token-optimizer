"""PyInstaller entry point for the self-contained ATOF Windows runtime."""
import os
import sys


def main():
    os.environ.setdefault("ATOF_ANALYTICS_ENABLED", "1")
    args = sys.argv[1:]
    if getattr(sys, "frozen", False) and args and args[0] in {"onboard", "mcp", "hook", "guidance", "agent-onboard", "agent-dispatch"}:
        # CLI help is side-effect free and must remain available before first install.
        if args[0] == "onboard" and any(value in {"-h", "--help"} for value in args[1:]):
            from atof.universal_onboard import main as onboard_main
            return onboard_main(args[1:])
        from pathlib import Path
        from atof.runtime import interpreter, root, read
        try:
            directory = root()
            installed = interpreter(directory)
        except Exception:
            if args[0] == "hook":
                print("{}", flush=True)
                return 0
            raise
        if Path(sys.executable).resolve() != installed.resolve():
            if args[0] == "hook":
                print("{}", flush=True)
                return 0
            raise SystemExit("ATOF operation must use the installed runtime executable")
        if args[0] == "onboard":
            from atof.universal_onboard import main as onboard_main
            return onboard_main(args[1:])
        if args[0] == "guidance":
            from atof.intellij_guidance import main as guidance_main
            return guidance_main(args[1:])
        if args[0] == "agent-dispatch":
            from atof.agent_dispatch import main as dispatch_main
            return dispatch_main(args[1:])
        if args[0] == "agent-onboard":
            from atof.agent_onboard import main as agent_onboard_main
            return agent_onboard_main(args[1:])
        try:
            config = read(directory)
        except Exception:
            if args[0] == "hook":
                print("{}", flush=True)
                return 0
            raise
        if not config or not config["autostart"]:
            if args[0] == "hook":
                print("{}", flush=True)
                return 0
            return 1
        if args[0] == "mcp":
            from atof.runtime import probe
            if not probe(config):
                return 1
            from atof.universal_bridge import main as bridge_main
            return bridge_main(args[1:])
        from atof.runtime import probe
        if not probe(config):
            print("{}", flush=True)
            return 0
        from atof.native_hook import emitted, main as hook_main
        try:
            result = hook_main(args[1] if len(args) > 1 else "")
        except Exception:
            result = {}
        import json
        print(json.dumps(result), flush=True)
        if result:
            emitted()
        return 0
    from atof.runtime import main as runtime_main
    return runtime_main(args or ["serve"])


if __name__ == "__main__":
    raise SystemExit(main())
