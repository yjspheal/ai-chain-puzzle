#!/usr/bin/env python3
"""Compatibility wrapper for scripts/fetch_genrank.py.

The GenRank.com API v2 client now lives in scripts/fetch_genrank.py.
This file only forwards the old command names:

  python3 scripts/fetch_data.py all          -> python3 scripts/fetch_genrank.py refresh
  python3 scripts/fetch_data.py categories   -> python3 scripts/fetch_genrank.py snapshot
  python3 scripts/fetch_data.py runs         -> python3 scripts/fetch_genrank.py runs

The API key is read from the GENRANK_API_KEY environment variable only.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fetch_genrank  # noqa: E402

if __name__ == "__main__":
    args = sys.argv[1:]
    cmd = args[0] if args else "all"
    if cmd == "runs":
        sys.argv = [sys.argv[0], "runs"]
    elif cmd == "all":
        sys.argv = [sys.argv[0], "refresh"]
    elif cmd in ("categories", "questions", "rankings", "results", "snapshot"):
        sys.argv = [sys.argv[0], "snapshot"]
    else:
        sys.argv = [sys.argv[0], cmd]
    sys.exit(fetch_genrank.main(sys.argv[1:]))
