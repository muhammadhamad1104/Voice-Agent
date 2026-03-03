"""Dev utility: run the agent in dry-run (simulation) mode."""

import os
import sys

# Force dry-run
os.environ["DRY_RUN"] = "true"
os.environ.setdefault("LOG_FORMAT", "console")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from neonagent.core.logging import setup_logging

setup_logging()

import uvicorn

from neonagent.core.settings import settings

if __name__ == "__main__":
    print("🔵 NeonAgent – DRY-RUN mode (no real tool execution)")
    print(f"   API: http://{settings.host}:{settings.port}/docs")
    uvicorn.run("neonagent.api:app", host=settings.host, port=settings.port, reload=True)
