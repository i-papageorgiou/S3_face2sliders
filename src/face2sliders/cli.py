"""Command-line entry point."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path

import numpy as np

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


def _cmd_digest(args: argparse.Namespace) -> int:
    from face2sliders.face_digestion.landmarks import load_landmarker
    from face2sliders.face_digestion.main import digest, save_digest

    config = load_config(args.config)
    with load_landmarker(config.landmarker_model) as landmarker:
        result = digest(args.photo, landmarker)
    out = args.output or config.data_dir / "faces" / f"{args.photo.stem}.face.json"
    save_digest(result, out)
    print(f"{'OK' if result.ok else 'Not usable'}: wrote {out}")
    for problem in result.problems:
        print(f"  - {problem.message}")
    return 0 if result.ok else 1


def _cmd_convert(args: argparse.Namespace) -> int:
    from face2sliders import slider_basis as c

    config = load_config(args.config)
    pkgs = c.PackageSet(c.find_packages(config))
    head = c.load_head(pkgs, args.age_gender)
    sliders = c.load_sliders(pkgs, head)
    canonical, _ = c.canonical_face(config.landmarker_model)
    lmap = c.landmark_map(head, canonical)
    basis = c.slider_basis(head, sliders, lmap)

    out = args.output or config.data_dir / "basis"
    npz = c.save_basis(basis, out / f"{args.age_gender}.npz")
    obj = c.export_obj(out / f"{args.age_gender}.obj", head, basis.base[basis.valid])
    bones = sum(s.kind == "bones" for s in sliders)
    print(
        f"{len({s.slider for s in sliders})} EA sliders ({len(sliders)} directions: "
        f"{bones} bone-driven, {len(sliders) - bones} morphs)"
    )
    print(
        f"Landmarks on the head: {basis.valid.sum()} of {len(basis.valid)}, "
        f"median snap distance {float(np.nanmedian(lmap.distance)) * 1000:.1f} mm"
    )
    print(f"Wrote {npz}\nWrote {obj} (open it to check the landmark placement)")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    import webbrowser

    from face2sliders.face_digestion.landmarks import load_landmarker
    from face2sliders.face_digestion.server import make_server

    config = load_config(args.config)
    with load_landmarker(config.landmarker_model) as landmarker:
        server = make_server(landmarker, args.port)
        url = f"http://127.0.0.1:{args.port}/cas-studio.html"
        print(f"CAS Studio running at {url} (Ctrl+C to stop)")
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="face2sliders", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--config", type=Path, default=None, help="path to config TOML (default: config.local.toml)"
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("config", help="print the resolved configuration").set_defaults(func=_cmd_config)

    digest = sub.add_parser("digest", help="check a portrait and save its face landmarks as JSON")
    digest.add_argument("photo", type=Path)
    digest.add_argument("-o", "--output", type=Path, default=None, help="output JSON path")
    digest.set_defaults(func=_cmd_digest)

    convert = sub.add_parser("convert", help="build the EA slider basis at the face landmarks")
    convert.add_argument(
        "--age-gender",
        default="young_adult_female",
        choices=["young_adult_female", "adult_female", "young_adult_male", "adult_male"],
    )
    convert.add_argument(
        "-o", "--output", type=Path, default=None, help="output folder (default: data/basis)"
    )
    convert.set_defaults(func=_cmd_convert)

    serve = sub.add_parser("serve", help="run the CAS Studio page with live photo analysis")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--no-browser", action="store_true", help="don't open the page")
    serve.set_defaults(func=_cmd_serve)

    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
