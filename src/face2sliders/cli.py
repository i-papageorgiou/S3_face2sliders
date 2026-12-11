"""Command-line entry point."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np

from face2sliders import __version__
from face2sliders import conversion_fit as defaults
from face2sliders.config import load_config

AGE_GENDERS = defaults.AGE_GENDERS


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
    out = (
        args.output
        or config.data_dir / "faces" / f"{args.photo.stem}.face.json"
    )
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
    obj = c.export_obj(
        out / f"{args.age_gender}.obj",
        head,
        basis.base[basis.valid],
    )
    bones = sum(s.kind == "bones" for s in sliders)
    print(
        f"{len({s.slider for s in sliders})} EA sliders ({len(sliders)} "
        "directions: "
        f"{bones} bone-driven, {len(sliders) - bones} morphs)"
    )
    print(
        f"Landmarks on the head: {basis.valid.sum()} of {len(basis.valid)}, "
        "median snap distance "
        f"{float(np.nanmedian(lmap.distance)) * 1000:.1f} mm"
    )
    print(
        f"Wrote {npz}\nWrote {obj} (open it to check the landmark placement)",
    )
    return 0


def _cmd_fit(args: argparse.Namespace) -> int:
    from face2sliders.conversion_fit.pipeline import fit_basis_path, fit_face
    from face2sliders.export.fpe_xml import face_parts, write_preset
    from face2sliders.export.package import write_preset_package
    from face2sliders.export.result import write_result
    from face2sliders.slider_basis import load_basis

    config = load_config(args.config)
    # A saved digest skips the landmarker. For a photo, run it first.
    if args.face.name.endswith(".json"):
        face = json.loads(args.face.read_text())
    else:
        from face2sliders.face_digestion.landmarks import load_landmarker
        from face2sliders.face_digestion.main import digest

        with load_landmarker(config.landmarker_model) as landmarker:
            face = digest(args.face, landmarker).to_dict()
    if not face["ok"]:
        print(f"Not usable: {args.face}", file=sys.stderr)
        for problem in face["problems"]:
            print(f"  - {problem['message']}", file=sys.stderr)
        return 1

    basis = load_basis(args.basis or fit_basis_path(config, args.age_gender))
    if basis.flat and args.strategy == "offset":
        print(
            "The offset strategy needs a mesh basis; "
            "a game basis has no depth.",
            file=sys.stderr,
        )
        return 1
    if args.camera and not basis.flat:
        print(
            "--camera needs a game basis (`calibrate build`).",
            file=sys.stderr,
        )
        return 1
    if args.tilt and not basis.flat:
        print(
            "--tilt needs a game basis (`calibrate build`).",
            file=sys.stderr,
        )
        return 1
    out, result = fit_face(
        face,
        args.face.name,
        basis,
        config,
        strategy=args.strategy,
        l1=args.l1,
        l2=args.l2,
        holdout=args.holdout,
        depth_weight=args.depth_weight,
        balance=args.balance,
        min_effect=args.min_effect,
        strength=args.strength,
        cap=None if args.cap is None else args.cap / 256,
        camera=args.camera,
        tilt_deg=args.tilt,
    )
    write_result(out, args.output)
    # Name the preset after the photo, e.g. "f2s_example1" for
    # "example1.face.json". The name sets the in-game ID, so a later run
    # on the same photo replaces the earlier preset.
    preset_name = f"f2s_{args.face.name.split('.')[0]}"
    # Include unused face parts at zero so the preset resets the face.
    reset = face_parts(basis)
    if args.fpe_xml:
        write_preset(out, preset_name, args.fpe_xml, reset)
    if args.package:
        write_preset_package(out, preset_name, args.package, reset)

    summary = (
        f"{len(out['sliders'])} sliders; landmark error "
        f"{result.rms_start:.2f} mm → "
        f"{result.rms_fit:.2f} mm"
    )
    if result.rms_holdout is not None:
        summary += f" (held-out landmarks: {result.rms_holdout:.2f} mm)"
    if found := out["fit"].get("camera"):
        summary += (
            "\nPhoto against the game's camera: chin raised relative to the "
            "game's view "
            f"{found['up_deg']:+.1f}°, turned right "
            f"{found['right_deg']:+.1f}°, closeness "
            f"{found['closeness']:+.2f}"
        )
    for path in (args.output, args.fpe_xml, args.package):
        if path:
            summary += f"\nWrote {path}"
    print(summary, file=sys.stderr)
    return 0


def _cmd_calibrate_presets(args: argparse.Namespace) -> int:
    from face2sliders.conversion_fit.pipeline import basis_path
    from face2sliders.eval.calibrate import (
        MANIFEST,
        PRESETS_DIR,
        tag,
        write_presets,
    )
    from face2sliders.slider_basis import load_basis

    config = load_config(args.config)
    paths = {ag: basis_path(config, ag) for ag in args.age_gender}
    if lacking := [ag for ag, path in paths.items() if not path.is_file()]:
        for ag in lacking:
            print(
                f"No basis for {ag}: "
                f"run `face2sliders convert --age-gender {ag}`",
                file=sys.stderr,
            )
        return 1
    for ag, path in paths.items():
        folder, shots = write_presets(
            load_basis(path),
            args.output,
            args.value,
        )
        kinds = {
            k: sum(s.kind == k for s in shots)
            for k in ("default", "full", "half")
        }
        print(
            f"{ag} ({tag(ag)}): {len(shots)} presets ({kinds['default']} "
            "default, "
            f"{kinds['full']} full strength, {kinds['half']} half strength) "
            "in "
            f"{folder / PRESETS_DIR}; manifest {folder / MANIFEST}",
            file=sys.stderr,
        )
    print(
        "One age and gender at a time: copy its presets into Mods\\Packages, "
        "and in CAS, with a "
        "Sim of that age and gender (Head & Ears, camera unchanged), apply "
        "each preset and save "
        "a screenshot named by its number, e.g. 001.png. Each thumbnail names "
        "the Sim it is for.",
        file=sys.stderr,
    )
    return 0


def _cmd_calibrate_fit_test(args: argparse.Namespace) -> int:
    import shutil

    from face2sliders.conversion_fit.pipeline import (
        basis_path,
        fit_basis_path,
        fit_face,
        game_basis_path,
    )
    from face2sliders.eval.calibrate import CROP_FILE, FIT_TEST, write_fit_test
    from face2sliders.slider_basis import load_basis

    config = load_config(args.config)
    face = json.loads(args.face.read_text())
    if not face.get("ok"):
        print(f"Not usable: {args.face}", file=sys.stderr)
        return 1
    mesh_path = basis_path(config, args.age_gender)
    game_path = fit_basis_path(
        config,
        args.age_gender,
    )  # the game basis `fit` uses, if built
    if game_path == mesh_path:
        game_path = game_basis_path(
            config,
            args.age_gender,
        )  # not built: report it missing
    paths = {"mesh": mesh_path, "game": game_path}
    if lacking := [str(p) for p in paths.values() if not p.is_file()]:
        print(f"Missing slider basis: {', '.join(lacking)}", file=sys.stderr)
        return 1
    bases = {kind: load_basis(path) for kind, path in paths.items()}
    photo = args.face.name.split(".")[0]
    fits = {}
    for label, (kind, options) in FIT_TEST.items():
        fits[label], _ = fit_face(face, photo, bases[kind], config, **options)
    out_dir = args.output / args.age_gender
    calibration = (
        args.calibration
        or config.data_dir / "tests" / "test3" / args.age_gender
    )
    shots = write_fit_test(
        fits,
        bases["mesh"],
        out_dir,
        args.output.name,
        calibration,
    )
    if (calibration / CROP_FILE).is_file():
        shutil.copy(
            calibration / CROP_FILE,
            out_dir / CROP_FILE,
        )  # crop like the calibration
    else:
        print(
            f"No crop box in {calibration}: crop will frame the default shot",
            file=sys.stderr,
        )
    for shot in shots:
        if shot["kind"] == "default":
            print(
                f"{shot['id']}  {shot['name']} "
                "(calibration preset, already in the game)",
            )
        else:
            fit = shot["fit"]
            print(
                f"{shot['id']}  {shot['name']}: {shot['sliders']} sliders, "
                f"{fit['basis']} basis, "
                f"{len(fit['below_noise'])} halves below noise"
            )
    print(
        f"Wrote {out_dir}; "
        f"copy {out_dir / 'presets'}/*.package into Mods\\Packages",
        file=sys.stderr,
    )
    return 0


def _cmd_calibrate_shoot(args: argparse.Namespace) -> int:
    from contextlib import ExitStack

    from face2sliders.eval.calibrate import (
        BROW_TEST,
        camera_difference,
        load_manifest,
    )
    from face2sliders.eval.shoot import (
        SequenceSession,
        Session,
        run,
        run_sequence,
    )

    out_dir = args.output or args.test_dir
    brows = load_manifest(args.test_dir).get("test") == BROW_TEST
    session = (SequenceSession if brows else Session)(args.test_dir, out_dir)
    if not session.remaining():
        print(
            f"Every preset already has a screenshot in {out_dir}.",
            file=sys.stderr,
        )
        return 0
    with ExitStack() as stack:
        check_camera = None
        if "calibration" in load_manifest(
            args.test_dir,
        ):  # a fit test (test 4)
            from face2sliders.face_digestion.landmarks import load_landmarker
            from face2sliders.face_digestion.main import digest

            landmarker = []  # loaded at the first default shot

            def check_camera(path: Path) -> float | None:
                if not landmarker:
                    config = load_config(args.config)
                    landmarker.append(
                        stack.enter_context(
                            load_landmarker(config.landmarker_model),
                        ),
                    )
                return camera_difference(
                    path,
                    args.test_dir,
                    lambda png: digest(png, landmarker[0]).to_dict(),
                )

        if brows:
            saved = run_sequence(
                session,
                voice=not args.no_voice,
                check_camera=check_camera,
            )
            print(f"{saved} screenshots saved in {out_dir}", file=sys.stderr)
            return 0
        saved = run(
            session,
            voice=not args.no_voice,
            check_camera=check_camera,
        )
    left = session.remaining()
    print(
        f"{saved} screenshots saved in {out_dir}; {len(left)} left",
        file=sys.stderr,
    )
    if left:
        print(f"Still to shoot: {', '.join(left)}", file=sys.stderr)
    return 0


def _cmd_calibrate_brows(args: argparse.Namespace) -> int:
    import shutil

    from face2sliders.eval.calibrate import (
        CROP_FILE,
        LANDMARKS_DIR,
        write_brow_test,
    )

    config = load_config(args.config)
    calibration = (
        args.calibration
        or config.data_dir / "tests" / "test3" / args.age_gender
    )
    if not (calibration / LANDMARKS_DIR / "000.face.json").is_file():
        print(f"No calibration default shot in {calibration}", file=sys.stderr)
        return 1
    out_dir = args.output / args.age_gender
    write_brow_test(args.age_gender, out_dir, calibration)
    shutil.copy(
        calibration / CROP_FILE,
        out_dir / CROP_FILE,
    )  # crop like the calibration
    print(
        f"Wrote {out_dir}. In CAS, with the calibration Sim and camera, apply "
        "the calibration's "
        f"default face preset (f2s_cal_..._000_default), then run\n"
        f"  uv run face2sliders calibrate shoot {out_dir}\n"
        "Shot 000: the Sim's own brows. Then each brow style in the order CAS "
        "lists them.",
        file=sys.stderr,
    )
    return 0


def _cmd_calibrate_brows_build(args: argparse.Namespace) -> int:
    from face2sliders.conversion_fit.pipeline import basis_path
    from face2sliders.eval.calibrate import (
        build_brow_styles,
        camera_difference,
        format_brow_checks,
        load_manifest,
    )
    from face2sliders.eval.shoot import file_name
    from face2sliders.face_digestion.landmarks import load_landmarker
    from face2sliders.face_digestion.main import digest
    from face2sliders.slider_basis import load_basis
    from face2sliders.slider_basis.brow_styles import (
        brow_styles_path,
        save_brow_styles,
    )

    config = load_config(args.config)
    manifest = load_manifest(args.test_dir)
    age_gender = manifest["age_gender"]
    styles, checks = build_brow_styles(
        load_basis(basis_path(config, age_gender)),
        args.test_dir,
    )
    if not checks:
        print(
            "No brow style shots with landmarks: run `calibrate crop` first",
            file=sys.stderr,
        )
        return 1
    own = next(s for s in manifest["shots"] if s["kind"] == "default")
    shot = args.test_dir / file_name(own)
    with load_landmarker(config.landmarker_model) as landmarker:
        difference = camera_difference(
            shot, args.test_dir, lambda png: digest(png, landmarker).to_dict()
        )
    out = save_brow_styles(
        styles,
        brow_styles_path(config.data_dir, age_gender),
    )
    print(format_brow_checks(checks, difference))
    print(
        f"\n{len(checks)} brow styles measured; wrote {out}",
        file=sys.stderr,
    )
    return 0


def _cmd_calibrate_validation(args: argparse.Namespace) -> int:
    from face2sliders.eval.validation import (
        SETS,
        find_photo,
        fit_version,
        load_bases,
        write_validation,
    )
    from face2sliders.face_digestion.landmarks import load_landmarker
    from face2sliders.face_digestion.main import digest

    config = load_config(args.config)
    faces, photos = {}, {}
    with load_landmarker(config.landmarker_model) as landmarker:
        for path in args.faces:
            name = path.name.removesuffix(".face.json").rsplit(".", 1)[0]
            if path.name.endswith(".face.json"):
                face = json.loads(path.read_text())
                photo = find_photo(path)
            else:
                face, photo = digest(path, landmarker).to_dict(), path
            if not face.get("ok"):
                print(f"Not usable: {path}", file=sys.stderr)
                return 1
            if photo is None:
                print(
                    f"No photo beside {path}: pass the image instead",
                    file=sys.stderr,
                )
                return 1
            faces[name], photos[name] = face, photo
    versions = SETS[args.set]
    bases = load_bases(config, args.age_gender)
    if "raw" not in bases:
        print(
            f"No in-game data for {args.age_gender}: run `calibrate build`",
            file=sys.stderr,
        )
        return 1
    if (
        any(o.get("data") == "cleaned" for o in versions.values())
        and "cleaned" not in bases
    ):
        print(
            f"No cleaned in-game data for {args.age_gender}: "
            "run `calibrate build`",
            file=sys.stderr,
        )
        return 1
    fits = {
        name: {
            v: fit_version(face, name, bases, config, o)
            for v, o in versions.items()
        }
        for name, face in faces.items()
    }
    out_dir = args.output / args.age_gender
    calibration = (
        args.calibration
        or config.data_dir / "tests" / "test3" / args.age_gender
    )
    # predicted.json uses one basis for all versions (PREDICTED_NOTE).
    try:
        shots = write_validation(
            fits,
            faces,
            photos,
            bases.get("cleaned", bases["raw"]),
            out_dir,
            args.output.name,
            calibration,
            # Use a different letter order for each set by default.
            seed=args.set - 1 if args.seed is None else args.seed,
        )
    except ValueError as e:  # a folder with ranks in it
        print(e, file=sys.stderr)
        return 1
    print(
        f"{len(faces)} faces × {len(versions)} versions = {len(shots) - 1} "
        "presets, plus the "
        f"default face (000), in {out_dir / 'presets'}. Versions are hidden "
        "behind letters; "
        f"the key is {out_dir / 'key.json'}.\n"
        f"First take every earlier validation preset for {args.age_gender} "
        "Sims out of "
        "Mods\\Packages (any f2s_validation... file, from an earlier run of "
        "this one too): "
        "they carry the same thumbnail codes, so the screenshot helper would "
        "confuse them.\n"
        "Copy the presets into Mods\\Packages, then: "
        f"uv run face2sliders calibrate shoot {out_dir}",
        file=sys.stderr,
    )
    return 0


def _cmd_calibrate_validation_sheets(args: argparse.Namespace) -> int:
    from face2sliders.eval.validation import rating_sheets

    sheets, ratings = rating_sheets(args.test_dir)
    for path in sheets:
        print(path)
    print(
        f"Rank each face's shots in {ratings} (1 = most like the person).",
        file=sys.stderr,
    )
    return 0


def _cmd_calibrate_validation_score(args: argparse.Namespace) -> int:
    from face2sliders.eval.calibrate import load_manifest
    from face2sliders.eval.validation import format_score, score

    scores = score(args.test_dir)
    if not scores:
        print(
            f"No ranks in {args.test_dir / 'ratings.csv'} yet",
            file=sys.stderr,
        )
        return 1
    print(format_score(scores, load_manifest(args.test_dir)["age_gender"]))
    return 0


def _cmd_calibrate_crop(args: argparse.Namespace) -> int:
    from face2sliders.eval.calibrate import LANDMARKS_DIR, crop_and_digest
    from face2sliders.face_digestion.landmarks import load_landmarker
    from face2sliders.face_digestion.main import digest

    config = load_config(args.config)
    test_dir = args.test_dir or args.screenshots
    from face2sliders.eval.calibrate import load_manifest
    from face2sliders.eval.validation import crop_validation

    defaults = {}
    with load_landmarker(config.landmarker_model) as landmarker:
        try:
            if (
                "faces" in load_manifest(test_dir) and not args.box
            ):  # a validation test
                report, defaults = crop_validation(
                    args.screenshots,
                    test_dir,
                    lambda png: digest(png, landmarker).to_dict(),
                )
            else:
                report = crop_and_digest(
                    args.screenshots,
                    test_dir,
                    lambda png: digest(png, landmarker).to_dict(),
                    box=tuple(args.box) if args.box else None,
                )
        except (FileNotFoundError, ValueError) as e:
            print(e, file=sys.stderr)
            return 1
    if defaults:
        print(
            f"Each face's own default shot: {', '.join(defaults)}",
            file=sys.stderr,
        )
    left, top, right, bottom = report.box
    print(
        f"Crop box {report.box} ({right - left} × {bottom - top} px); "
        f"landmarks in {test_dir / LANDMARKS_DIR}",
        file=sys.stderr,
    )
    if report.missing:
        print(
            f"No screenshot for shots: {', '.join(report.missing)}",
            file=sys.stderr,
        )
    if report.half_drawn:
        print(
            "Partly drawn, black over the face (retake them): "
            f"{', '.join(report.half_drawn)}",
            file=sys.stderr,
        )
    if report.unusable:
        print(
            f"No face found in shots: {', '.join(report.unusable)}",
            file=sys.stderr,
        )
    if report.other_size:
        print(
            "Different size from the default shot (retake them): "
            f"{', '.join(report.other_size)}",
            file=sys.stderr,
        )
    if report.at_edge:
        print(
            "Face touches the crop edge in shots: "
            f"{', '.join(report.at_edge)}. Widen the box with "
            "--box and run again.",
            file=sys.stderr,
        )
    return 0


def _cmd_calibrate_build(args: argparse.Namespace) -> int:
    from itertools import combinations

    from face2sliders.conversion_fit.pipeline import (
        basis_path,
        game_basis_path,
        raw_game_basis_path,
    )
    from face2sliders.eval.calibrate import (
        REPORT,
        build_game_basis,
        calibration_dirs,
        clean_basis,
        compare_bases,
        format_checks,
        format_difference,
        load_manifest,
        nudged_points,
        write_report,
    )
    from face2sliders.face_digestion.landmarks import load_landmarker
    from face2sliders.face_digestion.main import digest
    from face2sliders.slider_basis import (
        canonical_face,
        load_basis,
        save_basis,
    )

    config = load_config(args.config)
    canonical, triangles = canonical_face(config.landmarker_model)
    mesh, game = {}, {}
    with load_landmarker(config.landmarker_model) as landmarker:
        for folder in calibration_dirs(args.test_dir):
            age_gender = load_manifest(folder)["age_gender"]
            mesh[age_gender] = load_basis(basis_path(config, age_gender))
            try:
                raw, checks, missing = build_game_basis(
                    mesh[age_gender],
                    folder,
                )
                print(
                    f"{age_gender}: detecting the cropped shots again…",
                    file=sys.stderr,
                )
                points = nudged_points(
                    folder,
                    lambda png: digest(png, landmarker).to_dict(),
                )
                averaged, _, unaveraged = build_game_basis(
                    mesh[age_gender],
                    folder,
                    points,
                )
            except FileNotFoundError as e:
                print(f"{age_gender}: skipped ({e})", file=sys.stderr)
                continue
            game[age_gender] = raw
            raw_out = save_basis(raw, raw_game_basis_path(config, age_gender))
            cleaned = clean_basis(
                averaged,
                canonical,
                triangles,
                base=raw.base,
            )
            out = save_basis(cleaned, game_basis_path(config, age_gender))
            report = write_report(checks, folder / REPORT)
            print(
                f"== {age_gender}: in game vs the mesh model, "
                "least alike first\n",
            )
            print(format_checks(checks))
            print(
                f"\n{len(checks)} slider halves measured; wrote {raw_out} (as "
                "measured, what `fit` "
                f"uses), {out} (cleaned) and {report}",
                file=sys.stderr,
            )
            if missing:
                print(
                    "Not measured (left at 0 in the fit): "
                    f"{', '.join(missing)}",
                    file=sys.stderr,
                )
            if lost := sorted(set(unaveraged) - set(missing)):
                print(
                    f"Not in the cleaned data (left at 0): {', '.join(lost)}",
                    file=sys.stderr,
                )
    if not game:
        print(
            f"No calibration with landmarks found in {args.test_dir}",
            file=sys.stderr,
        )
        return 1
    for a, b in combinations(sorted(game), 2):
        print(f"\n== {a} vs {b}")
        print(
            "In game:\n" + format_difference(compare_bases(game[a], game[b])),
        )
        print(
            "Mesh model:\n"
            + format_difference(compare_bases(mesh[a], mesh[b])),
        )
    return 0


def _cmd_calibrate_round_trip(args: argparse.Namespace) -> int:
    from face2sliders.eval.calibrate import calibration_dirs, load_manifest
    from face2sliders.eval.round_trip import format_trips, round_trip
    from face2sliders.eval.validation import load_bases

    config = load_config(args.config)
    shown = 0
    for folder in calibration_dirs(args.test_dir):
        age_gender = load_manifest(folder)["age_gender"]
        bases = load_bases(config, age_gender)
        if "raw" not in bases:
            print(
                f"No in-game data for {age_gender}: run `calibrate build`",
                file=sys.stderr,
            )
            continue
        if "cleaned" not in bases:
            print(
                f"No cleaned in-game data for {age_gender} (run `calibrate "
                "build`): "
                "old settings only",
                file=sys.stderr,
            )
        trips = round_trip(folder, bases, config)
        if not trips:
            print(
                f"No shots of known values with landmarks in {folder}",
                file=sys.stderr,
            )
            continue
        print(f"== {age_gender}: {folder}\n\n{format_trips(trips)}\n")
        shown += 1
    return 0 if shown else 1


def _cmd_serve(args: argparse.Namespace) -> int:
    import webbrowser

    from face2sliders.face_digestion.landmarks import load_landmarker
    from face2sliders.face_digestion.server import make_server

    config = load_config(args.config)
    with load_landmarker(config.landmarker_model) as landmarker:
        server = make_server(landmarker, args.port, config=config)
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
    """Parse command-line arguments and run the selected command."""
    parser = argparse.ArgumentParser(prog="face2sliders", description=__doc__)
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="path to config TOML (default: config.local.toml)",
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser(
        "config",
        help="print the resolved configuration",
    ).set_defaults(func=_cmd_config)

    digest = sub.add_parser(
        "digest",
        help="check a portrait and save its face landmarks as JSON",
    )
    digest.add_argument("photo", type=Path)
    digest.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="output JSON path",
    )
    digest.set_defaults(func=_cmd_digest)

    convert = sub.add_parser(
        "convert",
        help="build the EA slider basis at the face landmarks",
    )
    convert.add_argument(
        "--age-gender",
        default="young_adult_female",
        choices=AGE_GENDERS,
    )
    convert.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="output folder (default: data/basis)",
    )
    convert.set_defaults(func=_cmd_convert)

    fit = sub.add_parser(
        "fit",
        help="fit slider values to a photo and write the JSON result",
    )
    fit.add_argument(
        "face",
        type=Path,
        help="a photo, or a .face.json saved by `digest`",
    )
    fit.add_argument(
        "--age-gender",
        default=defaults.AGE_GENDER,
        choices=AGE_GENDERS,
    )
    fit.add_argument(
        "--basis",
        type=Path,
        default=None,
        help="default: data/basis/<age-gender>.game.raw.npz, measured in game "
        "(`calibrate "
        "build`), when it exists, else .game.npz, else <age-gender>.npz, from "
        "the 3D head model; "
        "after `calibrate build`, .game.npz holds the cleaned game data",
    )
    fit.add_argument(
        "--camera",
        action="store_true",
        help="also solve for the photo's head turn, camera distance and 2D "
        "line-up, so they "
        "aren't read as face shape (needs a game basis)",
    )
    fit.add_argument(
        "--strategy",
        default=defaults.STRATEGY,
        choices=["raw", "offset"],
        help="raw: match the face shape directly; offset: apply the face's "
        "difference "
        "from an average human face to the Sim head",
    )
    fit.add_argument(
        "--l1",
        type=float,
        default=defaults.L1,
        help="sparsity penalty (mm² per weight)",
    )
    fit.add_argument(
        "--l2",
        type=float,
        default=defaults.L2,
        help="smoothness penalty (mm² per weight²)",
    )
    fit.add_argument(
        "--holdout",
        type=float,
        default=defaults.HOLDOUT,
        help="share of landmarks hidden from the fit, 0–1",
    )
    fit.add_argument(
        "--depth-weight",
        type=float,
        default=None,
        help="how much depth differences count, 0–1 (default "
        f"{defaults.DEPTH_WEIGHT}; "
        "0 for a game basis)",
    )
    fit.add_argument(
        "--balance",
        action=argparse.BooleanOptionalAction,
        default=defaults.BALANCE,
        help="give the face outline, eyes, brows, nose and lips equal weight",
    )
    fit.add_argument(
        "--min-effect",
        type=float,
        default=None,
        help="leave out slider halves moving the face less than this, mm "
        "(default "
        f"{defaults.NOISE_MM} for a game basis: its measurement noise; 0 for "
        "a mesh basis); "
        f"{defaults.NOISE_MM_CLEANED} suits the cleaned game basis",
    )
    fit.add_argument(
        "--strength",
        type=float,
        default=None,
        help="multiply every fitted slider value by this (default: 0.5 for "
        "young adult female "
        "and male; 1 otherwise)",
    )
    fit.add_argument(
        "--tilt",
        type=float,
        default=defaults.TILT_DEG,
        help="tip the photo's head nose-down by this many degrees before "
        "fitting, towards the "
        "game's view (needs a game basis; default 0)",
    )
    fit.add_argument(
        "--cap",
        type=int,
        default=None,
        help="keep every slider within ±this MasterController value, "
        "e.g. 128 (default: none)",
    )
    fit.add_argument(
        "-o",
        "--out",
        dest="output",
        type=Path,
        default=None,
        help="output JSON",
    )
    fit.add_argument(
        "--fpe-xml",
        type=Path,
        default=None,
        help="also write a Face Preset Editor XML preset",
    )
    fit.add_argument(
        "--package",
        type=Path,
        default=None,
        help="also write a ready face preset .package (named f2s_<photo "
        "name>); "
        "copy it into Mods\\Packages",
    )
    fit.set_defaults(func=_cmd_fit)

    calibrate = sub.add_parser(
        "calibrate",
        help="measure each slider in game (test 3)",
    )
    cal = calibrate.add_subparsers(dest="step", required=True)
    presets = cal.add_parser(
        "presets",
        help="one preset per slider half, per age and gender, plus a manifest",
    )
    presets.add_argument(
        "--age-gender",
        nargs="+",
        default=list(defaults.CALIBRATED),
        choices=AGE_GENDERS,
        help="default: young adult female and male, each in its own folder",
    )
    presets.add_argument(
        "--value",
        type=int,
        default=256,
        help="MasterController value of each preset",
    )
    presets.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="test folder",
    )
    presets.set_defaults(func=_cmd_calibrate_presets)

    fit_test = cal.add_parser(
        "fit-test",
        help="presets of one photo fitted several ways, to shoot in game like "
        "a calibration "
        "(test 4)",
    )
    fit_test.add_argument(
        "face",
        type=Path,
        help=".face.json of the photo (from `digest`)",
    )
    fit_test.add_argument(
        "--age-gender",
        default=defaults.AGE_GENDER,
        choices=AGE_GENDERS,
    )
    fit_test.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="test folder, e.g. data/tests/test4",
    )
    fit_test.add_argument(
        "--calibration",
        type=Path,
        default=None,
        help="calibration folder whose crop box to reuse "
        "(default: data/tests/test3/<age-gender>)",
    )
    fit_test.set_defaults(func=_cmd_calibrate_fit_test)

    shoot = cal.add_parser(
        "shoot",
        help="save a game window screenshot per preset at a key press, "
        "recognising the preset "
        "under the mouse (macOS)",
    )
    shoot.add_argument(
        "test_dir",
        type=Path,
        help="the age-and-gender folder holding manifest.json",
    )
    shoot.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="where to save the screenshots (default: test_dir)",
    )
    shoot.add_argument(
        "--no-voice",
        action="store_true",
        help="a short sound instead of the spoken number",
    )
    shoot.set_defaults(func=_cmd_calibrate_shoot)

    validation = cal.add_parser(
        "validation",
        help="presets of several faces, each fitted several ways, under "
        "hidden letters, for a "
        "blind by-eye rating",
    )
    validation.add_argument(
        "faces",
        type=Path,
        nargs="+",
        help="photos, or .face.json files with the photo beside",
    )
    validation.add_argument(
        "--set",
        type=int,
        default=1,
        choices=[1, 2, 3],
        help="1: full, ¾, ½ strength and capped at ±128 (default); 2: round "
        "1's half strength "
        "against camera terms at penalties 15 and 30, on the game data as "
        "measured and cleaned, "
        "and their 2D line-up alone at 15; 3: half strength with the photo "
        "tipped nose-down by "
        "0, 3, 6 and 9 degrees",
    )
    validation.add_argument(
        "--seed",
        type=int,
        default=None,
        help="shuffles the hidden letters; give a new number to keep a rerun "
        "blind when an earlier "
        "key has been seen (default: set by --set)",
    )
    validation.add_argument(
        "--age-gender",
        default=defaults.AGE_GENDER,
        choices=AGE_GENDERS,
    )
    validation.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="test folder, e.g. data/tests/validation1",
    )
    validation.add_argument(
        "--calibration",
        type=Path,
        default=None,
        help="calibration folder (default: data/tests/test3/<age-gender>)",
    )
    validation.set_defaults(func=_cmd_calibrate_validation)
    sheets = cal.add_parser(
        "validation-sheets",
        help="one picture per face (photo, then shots A–D, then the photo "
        "over each) and "
        "ratings.csv",
    )
    sheets.add_argument(
        "test_dir",
        type=Path,
        help="the validation's age-and-gender folder",
    )
    sheets.set_defaults(func=_cmd_calibrate_validation_sheets)
    scoring = cal.add_parser(
        "validation-score",
        help="unblind ratings.csv and total the ranks",
    )
    scoring.add_argument(
        "test_dir",
        type=Path,
        help="the validation's age-and-gender folder",
    )
    scoring.set_defaults(func=_cmd_calibrate_validation_score)

    brows = cal.add_parser(
        "brows",
        help="set up a brow style run: "
        "the default face shot with each brow style",
    )
    brows.add_argument(
        "--age-gender",
        default=defaults.AGE_GENDER,
        choices=AGE_GENDERS,
    )
    brows.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="test folder, e.g. data/tests/brows",
    )
    brows.add_argument(
        "--calibration",
        type=Path,
        default=None,
        help="calibration folder (default: data/tests/test3/<age-gender>)",
    )
    brows.set_defaults(func=_cmd_calibrate_brows)

    brows_build = cal.add_parser(
        "brows-build",
        help="measure each brow style's landmark move (after shoot and crop)",
    )
    brows_build.add_argument(
        "test_dir",
        type=Path,
        help="the brow run's age-and-gender folder",
    )
    brows_build.set_defaults(func=_cmd_calibrate_brows_build)

    crop = cal.add_parser(
        "crop",
        help="crop one Sim's CAS screenshots and save their landmarks",
    )
    crop.add_argument(
        "screenshots",
        type=Path,
        help="folder of screenshots named 000.png, …",
    )
    crop.add_argument(
        "test_dir",
        type=Path,
        nargs="?",
        help="the age-and-gender folder holding manifest.json "
        "(default: the screenshots folder)",
    )
    crop.add_argument(
        "--box",
        type=int,
        nargs=4,
        metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"),
        help="crop box in screenshot pixels (default: around the face in the "
        "default shot, "
        "framed like test 2, then kept in crop_box.json)",
    )
    crop.set_defaults(func=_cmd_calibrate_crop)

    build = cal.add_parser(
        "build",
        help="turn the landmarks into game bases (as measured and cleaned) "
        "per age and gender, "
        "and compare them",
    )
    build.add_argument(
        "test_dir",
        type=Path,
        help="test folder, or one age-and-gender folder in it",
    )
    build.set_defaults(func=_cmd_calibrate_build)

    trip = cal.add_parser(
        "round-trip",
        help="fit game screenshots of known slider values, old and new "
        "settings, and report "
        "how much is recovered",
    )
    trip.add_argument(
        "test_dir",
        type=Path,
        help="test folder, or one age-and-gender folder in it",
    )
    trip.set_defaults(func=_cmd_calibrate_round_trip)

    serve = sub.add_parser(
        "serve",
        help="run the CAS Studio page with live photo analysis",
    )
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument(
        "--no-browser",
        action="store_true",
        help="don't open the page",
    )
    serve.set_defaults(func=_cmd_serve)

    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
