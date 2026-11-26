#!/usr/bin/env python
"""One command runs the film:  python run.py film"""

import sys

# The narration is Amharic; a Windows console is cp1252 by default and would
# crash on the first print of a script line. Reconfigure once, at the entry point.
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

from pipeline.cli import main

if __name__ == "__main__":
    sys.exit(main())
