"""Convenience entry so you can run ingestion from the repo root:

    python worker/run_ingest.py [--reset]
"""

import sys

from app.ingest import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
