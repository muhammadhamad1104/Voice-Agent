"""NeonAgent entry-point."""

from __future__ import annotations


def main() -> None:
    """Launch NeonAgent (UI + local API server)."""
    # Import here to keep startup fast when used as library
    from neonagent.app import start_app

    start_app()


if __name__ == "__main__":
    main()
