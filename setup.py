"""Compatibility entry point for users who prefer ``python setup.py``."""

from scripts.setup import main


if __name__ == "__main__":
    raise SystemExit(main())
