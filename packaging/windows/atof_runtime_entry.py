"""PyInstaller entry point for the self-contained ATOF Windows runtime."""
import os
import sys


def main():
    os.environ.setdefault("ATOF_ANALYTICS_ENABLED", "1")
    from atof.runtime import main as runtime_main
    return runtime_main(sys.argv[1:] or ["serve"])


if __name__ == "__main__":
    raise SystemExit(main())
