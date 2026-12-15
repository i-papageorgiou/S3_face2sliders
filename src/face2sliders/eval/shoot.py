"""Screenshot helper for the in-game calibration (macOS): one key press
per preset, any order.

While it runs, the operator applies the calibration presets in CAS in
whatever order the grid shows them. With the mouse still on the applied
preset, a press of the right Option key captures the game window. CAS
draws the preset under the mouse larger than the rest, with a white
frame. Each calibration thumbnail carries a marker
(``calibrate.label_png``), so the helper finds every marker in the
capture and takes the one drawn clearly larger as the applied preset.
The capture is saved under that preset's number
(``042_EyeInnerCornerHeight_-256.png``) in the same age-and-gender
folder as the manifest, e.g. ``data/tests/test3/young_adult_female``.
Pressing again on the same preset replaces its shot.

A voice says the recognised number and how many presets are left, since
the terminal is hidden while the game runs full screen (``voice=False``:
short sounds instead). When no preset can be picked out (none found, or
none clearly larger), or it is another Sim's preset, nothing is saved
and a low sound plays.

Keys (they work while the game has focus): right Option saves; Ctrl+C in
the terminal stops. Running it again keeps the shots already saved.

A brow style run (``calibrate brows``) shows the same default face in
every shot, so its captures are filed in order instead
(``SequenceSession``, ``run_sequence``): 000 the Sim's own brows, then
one per brow style in the order CAS lists them. Right Command makes the
next press replace the last shot.

The capture is the game window alone, without its shadow or the mouse
pointer; in full-screen mode that is the whole screen, still only the
game. Every shot of a run must have the size of the first, since the
crop step uses one box for all. A capture taken before the game finished
drawing the frame (black from some column to the right edge) is taken
again, a few times; if it stays partly drawn, nothing is saved and a low
sound plays.

macOS asks once for two permissions for the app the command runs in
(Terminal, iTerm or VS Code): Input Monitoring, to hear the keys while
the game has focus, and Screen Recording, to capture the game window.
Both are in System Settings → Privacy & Security, and take effect only
after that app is quit and opened again. Accessibility is not needed.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from face2sliders.eval.calibrate import (
    CAMERA_MOVED,
    CROP_FILE,
    MANIFEST,
    MARKER_DICT,
    brow_shot,
    load_manifest,
    marker_id,
    marker_shot,
    undrawn_from,
)

GAME_PROCESS = "The Sims 3"  # the game's process name on the Mac
SAVED_SOUND = "/System/Library/Sounds/Tink.aiff"
PROBLEM_SOUND = "/System/Library/Sounds/Basso.aiff"
# The hovered preset must be drawn at least this much larger (side
# length) than the next largest marker. In test 2's capture the chosen
# thumbnail is about 10% larger than the rest.
ENLARGED = 1.05
# Captures of a partly drawn frame are taken again this many times, this
# far apart (seconds).
REDRAW_TRIES = 5
REDRAW_WAIT = 0.25

# Lists the on-screen app windows (layer 0) as JSON: id, owner and
# bounds. Window titles would need Screen Recording permission; the
# owner name does not.
_LIST_WINDOWS = (
    "\n"
    'ObjC.import("CoreGraphics");\n'
    "var info = ObjC.castRefToObject($.CGWindowListCopyWindowInfo(\n"
    "    $.kCGWindowListOptionOnScreenOnly | "
    "$.kCGWindowListExcludeDesktopElements, 0));\n"
    "JSON.stringify(ObjC.deepUnwrap(info).filter(w => "
    "w.kCGWindowLayer === 0).map(w => ({\n"
    "    id: w.kCGWindowNumber, owner: w.kCGWindowOwnerName, "
    "bounds: w.kCGWindowBounds})));\n"
)

# The app the command runs in, which macOS asks the permissions for, by
# $TERM_PROGRAM.
HOST_APPS = {
    "vscode": "Visual Studio Code",
    "Apple_Terminal": "Terminal",
    "iTerm.app": "iTerm",
}


class ShootError(RuntimeError):
    """Something the operator should hear about; ``spoken`` is the short
    version for the voice.
    """

    def __init__(
        self,
        message: str,
        spoken: str = "problem, see the terminal",
    ):
        """Set the terminal message and spoken summary."""
        super().__init__(message)
        self.spoken = spoken


def host_app() -> str:
    """Return the app that hosts the screenshot command."""
    return HOST_APPS.get(
        os.environ.get("TERM_PROGRAM", ""),
        "the app this command runs in",
    )


# The game window
@dataclass
class Window:
    """Identify a window and record its dimensions in screen points."""

    id: int
    owner: str
    width: float  # points
    height: float


def list_windows() -> list[Window]:
    """List on-screen app windows with their owners and dimensions."""
    out = subprocess.run(
        ["osascript", "-l", "JavaScript", "-e", _LIST_WINDOWS],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [
        Window(
            w["id"],
            w.get("owner", ""),
            w["bounds"]["Width"],
            w["bounds"]["Height"],
        )
        for w in json.loads(out or "[]")
    ]


def find_window(windows: list[Window], owner: str = GAME_PROCESS) -> Window:
    """The largest on-screen window of ``owner`` (the game may also show
    small helper windows).
    """
    mine = [w for w in windows if w.owner == owner]
    if not mine:
        raise ShootError(
            f"No window of {owner!r} on screen. Start the game and open CAS.",
            "no game window",
        )
    return max(mine, key=lambda w: w.width * w.height)


def capture_window(window_id: int, path: Path) -> tuple[int, int]:
    """Saves the window, without shadow or pointer, as PNG; returns its
    size in pixels.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        shot = Path(tmp) / "shot.png"
        done = subprocess.run(
            [
                "screencapture",
                "-x",
                "-o",
                "-t",
                "png",
                f"-l{window_id}",
                str(shot),
            ],
            capture_output=True,
            text=True,
        )
        if done.returncode or not shot.is_file():
            raise ShootError(
                f"The screenshot failed. Allow Screen Recording for "
                f"{host_app()} in System "
                f"Settings → Privacy & Security, then quit it (Cmd+Q) and "
                f"open it again. "
                f"({done.stderr.strip()})",
                "screenshot failed",
            )
        shot.replace(path)
    with Image.open(path) as im:
        return im.size


# Which preset is applied
@dataclass
class Marker:
    """Record a detected thumbnail marker's number, size and centre."""

    number: int
    side: float  # mean side length in the capture, px
    center: tuple[float, float]


def find_markers(image: np.ndarray) -> list[Marker]:
    """Every thumbnail marker in an RGB or grey capture."""
    grey = (
        image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    )
    detector = cv2.aruco.ArucoDetector(
        cv2.aruco.getPredefinedDictionary(MARKER_DICT),
        cv2.aruco.DetectorParameters(),
    )
    corners, ids, _ = detector.detectMarkers(grey)
    if ids is None:
        return []
    out = []
    for quad, number in zip(corners, ids.ravel(), strict=True):
        q = quad.reshape(4, 2)
        side = float(np.linalg.norm(q - np.roll(q, 1, axis=0), axis=1).mean())
        out.append(Marker(int(number), side, tuple(q.mean(0))))
    return out


def chosen(markers: list[Marker], enlarged: float = ENLARGED) -> Marker:
    """The marker drawn clearly larger than every other one: the preset
    under the mouse.
    """
    if not markers:
        raise ShootError(
            "No preset thumbnail found. Open the Head & Ears presets and keep "
            "the mouse on the "
            "applied preset.",
            "no preset found",
        )
    ranked = sorted(markers, key=lambda m: -m.side)
    if len(ranked) == 1:
        raise ShootError(
            "Only one preset thumbnail found, so it can't be told apart as "
            "the enlarged one. "
            "Scroll so that more presets show.",
            "only one preset visible",
        )
    if ranked[0].side < enlarged * ranked[1].side:
        raise ShootError(
            f"No preset is drawn larger than the rest (largest "
            f"{ranked[0].side:.0f} px, next "
            f"{ranked[1].side:.0f} px). Keep the mouse on the applied preset.",
            "can't tell which preset",
        )
    return ranked[0]


# Where the shots go
def file_name(shot: dict) -> str:
    """``001_FaceHeight_+256.png``; ``000_default.png`` for the default
    face. The crop step reads the number at the start.
    """
    if shot.get("kind") == "fit":
        return f"{shot['id']}_{shot['label']}.png"
    if shot.get("kind") == "brow":
        return f"{shot['id']}_brow.png"
    if shot["slider"] is None:
        return f"{shot['id']}_default.png"
    return f"{shot['id']}_{shot['slider']}_{shot['masterController']:+d}.png"


def describe(shot: dict) -> str:
    """Describe the preset or brow style for a screenshot."""
    if shot.get("kind") == "fit":
        return f"{shot['id']} fit {shot['label']}"
    if shot.get("kind") == "brow":
        return f"{shot['id']} {shot['label']} (in CAS list order)"
    if shot["slider"] is None:
        return f"{shot['id']} default face (every slider at 0)"
    return f"{shot['id']} {shot['slider']} {shot['masterController']:+d}"


class Session:
    """One age and gender's shots: which presets have one, and filing
    new captures.
    """

    def __init__(self, test_dir: Path, out_dir: Path):
        """Load the calibration manifest and restore saved shots."""
        manifest = load_manifest(test_dir)
        self.age_gender: str = manifest["age_gender"]
        self.shots: dict[str, dict] = {s["id"]: s for s in manifest["shots"]}
        # Marker number → shot: a fit test's manifest gives each shot's
        # marker.
        self.by_marker = {
            s.get("marker", marker_id(self.age_gender, s["id"])): s
            for s in manifest["shots"]
        }
        self.out_dir = out_dir
        # A validation test's per-face default shots: a new 000 capture
        # must not replace them.
        self.face_defaults = {
            f"000_{name}" for name in manifest.get("faces", {})
        }
        # Size every shot should have: the first one already saved, else
        # the first taken.
        self.size: tuple[int, int] | None = None
        # Saved shots the game hadn't finished drawing over the face:
        # still to take, in the order they were first taken (their
        # files' times), which is the order in the CAS grid.
        self.half_drawn: dict[str, float] = {}
        crop = test_dir / CROP_FILE
        face_right = (
            json.loads(crop.read_text())["box"][2] if crop.is_file() else None
        )
        for path in self._saved():
            try:
                with Image.open(path) as im:
                    self.size = self.size or im.size
                    undrawn = undrawn_from(np.asarray(im.convert("L")))
            except OSError:  # not a readable image; try the next
                continue
            if undrawn is not None and (
                face_right is None or undrawn < face_right
            ):
                self.half_drawn[path.name[:3]] = path.stat().st_mtime

    def _saved(self) -> list[Path]:
        # Numbered files only: the folder can hold other pictures too.
        pattern = "[0-9][0-9][0-9]*.png"
        return (
            sorted(self.out_dir.glob(pattern)) if self.out_dir.is_dir() else []
        )

    def have(self) -> set[str]:
        """Return the shot IDs whose captures are complete."""
        return ({p.name[:3] for p in self._saved()} & set(self.shots)) - set(
            self.half_drawn,
        )

    def remaining(self) -> list[str]:
        """Shots still to take: retakes in the order first taken, then
        new ones by number.
        """
        have = self.have()
        retakes = sorted(self.half_drawn, key=self.half_drawn.get)
        return retakes + [
            sid for sid in self.shots if sid not in have and sid not in retakes
        ]

    def identify(self, image: np.ndarray) -> dict:
        """The shot of the preset enlarged in a capture; ``ShootError``
        when there is none.
        """
        marker = chosen(find_markers(image))
        if marker.number in self.by_marker:
            return self.by_marker[marker.number]
        found = marker_shot(marker.number)
        if found is None:
            raise ShootError(
                f"Marker {marker.number} is not a calibration preset.",
                "unknown",
            )
        age_gender, sid = found
        if age_gender != self.age_gender:
            raise ShootError(
                f"That is a {age_gender} preset ({sid}); this run is for "
                f"{self.age_gender}.",
                "wrong Sim's preset",
            )
        raise ShootError(
            f"This run has no preset with marker {marker.number}.",
            "unknown",
        )

    def keep(
        self,
        capture: Path,
        size: tuple[int, int],
        shot: dict,
    ) -> tuple[Path, bool]:
        """Files a capture under its shot, replacing an older one;
        returns (path, retaken).
        """
        if self.size is None:
            self.size = size
        elif size != self.size:
            raise ShootError(
                f"This capture is {size[0]} × {size[1]} px, the saved ones "
                f"{self.size[0]} × "
                f"{self.size[1]}. Put the game back as it was (full screen or "
                f"not) and press "
                "again.",
                "wrong size",
            )
        self.out_dir.mkdir(parents=True, exist_ok=True)
        old = [
            p
            for p in self.out_dir.glob(f"{shot['id']}_*.png")
            if p.stem not in self.face_defaults
        ]
        for path in old:
            path.unlink()
        path = self.out_dir / file_name(shot)
        capture.replace(path)
        self.half_drawn.pop(shot["id"], None)
        return path, bool(old)


class SequenceSession(Session):
    """A brow style run: captures are filed in order, not by marker, and
    added to the manifest.

    The next capture is a partly drawn shot to retake if there is one,
    else the last shot again after ``again()``, else a new shot numbered
    after the last.
    """

    def __init__(self, test_dir: Path, out_dir: Path):
        """Start a brow-style capture sequence from the manifest."""
        super().__init__(test_dir, out_dir)
        self.test_dir = test_dir
        self.replace_last = False

    def last(self) -> dict | None:
        """Return the last shot in the sequence, if present."""
        return self.shots[max(self.shots)] if self.shots else None

    def again(self) -> None:
        """Schedule the last shot to be captured again."""
        self.replace_last = self.last() is not None

    def next_shot(self) -> dict:
        """Select the next retake or new shot in sequence."""
        if self.half_drawn:
            sid = min(self.half_drawn, key=self.half_drawn.get)
            return self.shots.get(sid) or brow_shot(self.age_gender, int(sid))
        if self.replace_last:
            return self.last()
        return brow_shot(self.age_gender, len(self.shots))

    def remaining(self) -> list[str]:
        """Return the ID of the next shot in this open-ended run."""
        return [self.next_shot()["id"]]  # never done: Ctrl+C ends the run

    def identify(self, image: np.ndarray) -> dict:
        """Assign the capture to the next shot in sequence."""
        return self.next_shot()

    def keep(
        self,
        capture: Path,
        size: tuple[int, int],
        shot: dict,
    ) -> tuple[Path, bool]:
        """Save the capture and add new shots to the manifest."""
        path, retaken = super().keep(capture, size, shot)
        if shot["id"] not in self.shots:
            self.shots[shot["id"]] = shot
            manifest = load_manifest(self.test_dir)
            manifest["shots"] = list(self.shots.values())
            (self.test_dir / MANIFEST).write_text(
                json.dumps(manifest, indent=2) + "\n",
            )
        self.replace_last = False
        return path, retaken


def spoken(
    shot: dict,
    retaken: bool,
    left: int,
    next_id: str | None = None,
) -> str:
    """What the voice says after a save, e.g. "74 again, 23 to go, next
    31".
    """
    number = int(shot["id"])
    if left == 0:
        return f"{number}, all done"
    text = f"{number}{' again' if retaken else ''}, {left} to go"
    return f"{text}, next {int(next_id)}" if next_id else text


def take(
    session: Session,
    capture: Callable[[Path], tuple[int, int]],
    tries: int = REDRAW_TRIES,
    wait: float = REDRAW_WAIT,
) -> tuple[dict, bool]:
    """Captures, finds the applied preset and files the shot; returns
    (shot, retaken).

    A partly drawn capture is taken again, up to ``tries`` captures in
    all.
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "capture.png"
        for attempt in range(tries):
            if attempt:
                time.sleep(wait)
            size = capture(path)
            with Image.open(path) as im:
                image = np.asarray(im.convert("RGB"))
            if undrawn_from(image) is None:
                break
        else:
            raise ShootError(
                f"The game hadn't finished drawing the picture after {tries} "
                f"tries. "
                "Press the key again.",
                "not drawn, again",
            )
        shot = session.identify(image)
        _, retaken = session.keep(path, size, shot)
    return shot, retaken


# Feedback and keys
def can_listen() -> bool | None:
    """Whether macOS lets this process hear keys typed in other apps
    (Input Monitoring).

    None when it can't be checked. If not allowed, asks macOS to list
    the app in the settings. The key listener only needs this
    permission, not Accessibility, whatever pynput's own "not trusted"
    warning (an Accessibility check) says.
    """
    try:
        import Quartz
    except ImportError:
        return None
    if Quartz.CGPreflightListenEventAccess():
        return True
    Quartz.CGRequestListenEventAccess()
    return False


def _play(sound: str) -> None:
    subprocess.Popen(
        ["afplay", sound],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _speak(text: str) -> None:
    subprocess.Popen(
        ["say", "-r", "230", text],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def camera_message(difference: float) -> tuple[str, str]:
    """(printed, spoken) verdict on a fit test's default shot against
    the calibration's.
    """
    if difference <= CAMERA_MOVED:
        return (
            f"Camera matches the calibration ({difference:.2f}% apart).",
            "camera matches",
        )
    return (
        f"The default face is {difference:.2f}% away from the calibration's: "
        f"the camera has "
        "probably moved. Put it back as in the calibration and shoot 000 "
        "again.",
        "camera moved",
    )


def run(
    session: Session,
    owner: str = GAME_PROCESS,
    say: Callable[[str], None] = print,
    voice: bool = True,
    check_camera: Callable[[Path], float | None] | None = None,
) -> int:
    """Listens for the key until every preset has a shot or Ctrl+C;
    returns the shots saved.

    ``check_camera`` (a fit test) measures a saved default shot against
    the calibration's.
    """
    from pynput import keyboard

    events: queue.Queue[str] = queue.Queue()

    def on_press(key) -> None:
        if key == keyboard.Key.alt_r:
            events.put("save")

    def capture(path: Path) -> tuple[int, int]:
        return capture_window(find_window(list_windows(), owner).id, path)

    say(f"{session.age_gender}: saving to {session.out_dir}")
    say(
        f"{len(session.remaining())} of {len(session.shots)} presets left. "
        f"Apply a preset, keep "
        "the mouse on it, press right Option. Any order; Ctrl+C stops."
    )
    if session.half_drawn:
        order = ", ".join(
            sid for sid in session.remaining() if sid in session.half_drawn
        )
        say(f"To retake (partly drawn), in the order first taken: {order}")
        if voice:
            _speak(
                f"{len(session.half_drawn)} to retake, first "
                f"{int(session.remaining()[0])}",
            )
    if can_listen() is False:
        say(
            f"Keys can't be heard while the game has focus: {host_app()} "
            f"lacks Input Monitoring. "
            "Turn it on in System Settings → Privacy & Security → Input "
            "Monitoring, then quit "
            f"{host_app()} completely (Cmd+Q) and open it again."
        )
    # its Accessibility warning misleads
    logging.getLogger("pynput").setLevel(logging.ERROR)
    saved = 0
    with keyboard.Listener(on_press=on_press):
        try:
            while session.remaining():
                try:
                    events.get(timeout=0.2)
                except queue.Empty:
                    continue
                try:
                    shot, retaken = take(session, capture)
                except ShootError as e:
                    _play(PROBLEM_SOUND)
                    if voice:
                        _speak(e.spoken)
                    say(str(e))
                    continue
                saved += 1
                left = session.remaining()
                again = " (replaced the earlier shot)" if retaken else ""
                say(f"Saved {describe(shot)}{again}; {len(left)} left")
                text = spoken(
                    shot,
                    retaken,
                    len(left),
                    left[0] if left else None,
                )
                if shot["kind"] == "default" and check_camera is not None:
                    try:
                        difference = check_camera(
                            session.out_dir / file_name(shot),
                        )
                    except ValueError as e:
                        difference = None
                        say(f"Camera check skipped: {e}")
                    if difference is not None:
                        printed, said = camera_message(difference)
                        say(printed)
                        text = f"{said}. {text}"
                if voice:
                    _speak(text)
                else:
                    _play(SAVED_SOUND)
        except KeyboardInterrupt:
            say("\nStopped.")
    return saved


def run_sequence(
    session: SequenceSession,
    owner: str = GAME_PROCESS,
    say: Callable[[str], None] = print,
    voice: bool = True,
    check_camera: Callable[[Path], float | None] | None = None,
) -> int:
    """A brow style run: right Option files the next shot, right Command
    makes the next press replace the last one; Ctrl+C stops. Returns
    the shots saved.
    """
    from pynput import keyboard

    events: queue.Queue[str] = queue.Queue()

    def on_press(key) -> None:
        if key == keyboard.Key.alt_r:
            events.put("save")
        elif key == keyboard.Key.cmd_r:
            events.put("again")

    def capture(path: Path) -> tuple[int, int]:
        return capture_window(find_window(list_windows(), owner).id, path)

    say(f"{session.age_gender} brow styles: saving to {session.out_dir}")
    say(
        "Apply the calibration's default face preset (000) once. Shot 000 is "
        "the calibration "
        "Sim's own brows; then pick each brow style in the order CAS lists "
        "them and press right "
        "Option for each. Right Command: the next press replaces the last "
        "shot. Ctrl+C stops."
    )
    say(f"Next: {describe(session.next_shot())}")
    if can_listen() is False:
        say(
            f"Keys can't be heard while the game has focus: {host_app()} "
            f"lacks Input Monitoring. "
            "Turn it on in System Settings → Privacy & Security → Input "
            "Monitoring, then quit "
            f"{host_app()} completely (Cmd+Q) and open it again."
        )
    logging.getLogger("pynput").setLevel(logging.ERROR)
    saved = 0
    with keyboard.Listener(on_press=on_press):
        try:
            while True:
                try:
                    event = events.get(timeout=0.2)
                except queue.Empty:
                    continue
                if event == "again":
                    session.again()
                    last = session.last()
                    if last is not None:
                        say(f"The next press replaces {describe(last)}")
                        if voice:
                            _speak(f"replace {int(last['id'])}")
                    continue
                try:
                    shot, retaken = take(session, capture)
                except ShootError as e:
                    _play(PROBLEM_SOUND)
                    if voice:
                        _speak(e.spoken)
                    say(str(e))
                    continue
                saved += 1
                again = " (replaced the earlier shot)" if retaken else ""
                say(
                    f"Saved {describe(shot)}{again}; next "
                    f"{describe(session.next_shot())}",
                )
                text = (
                    "own brows"
                    if shot["kind"] == "default"
                    else f"brow {int(shot['id'])}"
                )
                text += " again" if retaken else ""
                if shot["kind"] == "default" and check_camera is not None:
                    try:
                        difference = check_camera(
                            session.out_dir / file_name(shot),
                        )
                    except ValueError as e:
                        difference = None
                        say(f"Camera check skipped: {e}")
                    if difference is not None:
                        printed, said = camera_message(difference)
                        say(printed)
                        text = f"{said}. {text}"
                if voice:
                    _speak(text)
                else:
                    _play(SAVED_SOUND)
        except KeyboardInterrupt:
            say("\nStopped.")
    return saved
