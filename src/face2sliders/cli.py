"""Command-line entry point."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path

from face2sliders import __version__
from face2sliders.config import load_config


def _cmd_config(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    for key, value in asdict(config).items():
        exists = ""
        if isinstance(value, Path):
            exists = "  (found)" if value.exists() else "  (missing)"
        print(f"{key:28} {value}{exists}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="face2sliders", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--config", type=Path, default=None, help="path to config TOML (default: config.local.toml)"
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("config", help="print the resolved configuration").set_defaults(func=_cmd_config)

    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
