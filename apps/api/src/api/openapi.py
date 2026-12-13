"""Offline OpenAPI spec export for the FastAPI app.

This module provides a CLI entry point that generates openapi.json without
booting a uvicorn server.
"""

from __future__ import annotations

import argparse
import logging
import sys


def main(argv: list[str] | None = None) -> int:
    """Generate openapi.json offline.

    Parameters
    ----------
    argv:
        Command-line arguments. If None, uses sys.argv[1:].

    Returns
    -------
    int
        Exit code (0 for success, 1 for failure).

    """
    # Import inside function to avoid RuntimeWarning about module caching
    # when running `python -m api.openapi`. The circular import was already
    # resolved in api/__init__.py.
    from api.main import openapi  # noqa: PLC0415

    logger = logging.getLogger(__name__)

    parser = argparse.ArgumentParser(
        description="Export OpenAPI spec for the FastAPI app without booting a server.",
    )
    parser.add_argument(
        "output",
        nargs="?",
        default="openapi.json",
        help="Path to write the OpenAPI JSON spec (default: openapi.json)",
    )
    args = parser.parse_args(argv)

    try:
        openapi(args.output)
    except Exception:  # noqa: BLE001
        logger.exception("Failed to export OpenAPI spec")
        return 1
    else:
        logger.info("OpenAPI spec written to %s", args.output)
        return 0


if __name__ == "__main__":
    sys.exit(main())
