#!/usr/bin/env python
"""One command runs the film:  python run.py film"""

import sys

from pipeline.cli import main

if __name__ == "__main__":
    sys.exit(main())
