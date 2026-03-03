"""Application bootstrap – starts both the UI overlay and the API server."""

from __future__ import annotations

import sys
import threading

import uvicorn


def _run_api_server() -> None:
    """Start the FastAPI server in a background thread."""
    from neonagent.core.logging import setup_logging
    from neonagent.core.settings import settings

    setup_logging()
    uvicorn.run(
        "neonagent.api:app",
        host=settings.host,
        port=settings.port,
        log_level="info",
    )


def start_app() -> None:
    """Entry point: launch API server + overlay UI."""
    from neonagent.core.logging import setup_logging

    setup_logging()

    # Start API server in a daemon thread
    api_thread = threading.Thread(target=_run_api_server, daemon=True, name="api-server")
    api_thread.start()

    # Start the PySide6 overlay on the main thread
    try:
        from PySide6.QtWidgets import QApplication

        from neonagent.ui.overlay import NeonOverlay

        qt_app = QApplication.instance() or QApplication(sys.argv)
        overlay = NeonOverlay()
        overlay.show()
        qt_app.exec()
    except ImportError:
        # If PySide6 is not available, just keep running headless
        import structlog

        log = structlog.get_logger("app")
        log.warning("PySide6 not available; running in headless mode")
        api_thread.join()
