#!/usr/bin/env python3
# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""
DRONE SHOW  -  turn your photo into a night-sky drone light show.

This launcher is kept for backwards compatibility; the engine lives in the ``droneshow``
package. All previous options still work:

    python drone_show.py                    # plays live; uses the newest photo in this folder
    python drone_show.py --photo me.jpg     # pick a specific photo
    python drone_show.py --export show.mp4  # render a video file (1080x1920) instead
    python drone_show.py --help             # all options
"""
import sys

from droneshow.cli import main

if __name__ == "__main__":
    sys.exit(main())
