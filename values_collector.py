#!/usr/bin/env python3
"""Retired unsafe legacy collector. Kept only as a fail-closed entry point."""
import sys

def main():
    print("Legacy collector retired: use python3 scraper.py for verified values.json.", file=sys.stderr)
    return 2

if __name__ == "__main__":
    raise SystemExit(main())
