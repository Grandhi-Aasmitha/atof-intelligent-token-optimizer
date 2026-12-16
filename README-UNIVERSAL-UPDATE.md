# ATOF Universal implementation overlay (Copilot-first)

This update adds the source files and setup/test/docs templates from the universal overlay to the existing ATOF checkout. Base commit `1006ee3de41178eb710893bbf913a0ac482715d5`. Do not replace the existing project or delete the older adapters. See `docs/UNIVERSAL_COPILOT.md` for exact setup, limitations, authentication, live acceptance and ADO rollout. No actual IDE or enterprise GitLab configuration is changed by this commit.

Local test command (from extracted overlay only): `PYTHONPATH=src python -m pytest -q tests/test_universal_http.py tests/test_universal_existing_engine.py`. On the complete repository, install `.[dev]` and run the full regression instead. The controlled engine is a test double, not evidence of actual token optimization. The actual-engine regression must not be skipped in release CI.
