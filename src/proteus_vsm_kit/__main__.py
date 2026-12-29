# -*- coding: utf-8 -*-
"""Allow running via `python -m proteus_vsm_kit ...`."""
from __future__ import annotations

import sys

from proteus_vsm_kit.cli import main

if __name__ == "__main__":
    sys.exit(main())
