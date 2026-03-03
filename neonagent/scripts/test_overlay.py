"""Dev utility: test overlay UI standalone."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from neonagent.ui.overlay import run_overlay_standalone

if __name__ == "__main__":
    run_overlay_standalone()
