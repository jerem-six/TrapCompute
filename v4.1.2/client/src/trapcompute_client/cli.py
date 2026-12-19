"""Thin CLI for the validated V4.1 streaming client scripts."""

import argparse
import importlib.util
import os
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
from . import __version__


def main(argv=None):
    parser = argparse.ArgumentParser(prog="trapcompute")
    parser.add_argument("--version", action="version", version=__version__)
    subs = parser.add_subparsers(dest="action", required=True)
    for name, help_text in [
        ("device", "Check the installed board package over SSH without starting inference"),
        ("self-test", "Run the installed board package JPEG inference smoke test over SSH"),
        ("benchmark", "Run the four-batch reference benchmark"),
        ("endurance", "Run the five-minute reference benchmark"),
        ("live", "Run a live RTSP camera client and record local events"),
    ]:
        p = subs.add_parser(name, help=help_text)
        p.add_argument("--target", help="SSH user@host; default: TRAPCOMPUTE_SSH_TARGET")
        if name not in ("device", "self-test"):
            p.add_argument("--model", help="Absolute model path on the board")
            p.add_argument("--init-a", help="Absolute initialization tensor A path on the board")
            p.add_argument("--init-b", help="Absolute initialization tensor B path on the board")
        if name in ("benchmark", "endurance"):
            p.add_argument("--data-dir", help="Local directory containing fixtures/ and reference/")
        if name == "live":
            p.add_argument("--event-dir", help="Private local destination for camera event images and logs")
    args = parser.parse_args(argv)
    target = args.target or os.environ.get("TRAPCOMPUTE_SSH_TARGET")
    if not target or target.startswith("-") or any(c.isspace() for c in target):
        parser.error("Set --target USER@BOARD or TRAPCOMPUTE_SSH_TARGET.")
    if shutil.which("ssh") is None:
        parser.error("An OpenSSH client must be installed and available on PATH.")
    os.environ["TRAPCOMPUTE_SSH_TARGET"] = target

    if args.action in ("device", "self-test"):
        command = ("command -v trapcompute-worker && dpkg-query -W trapcompute-engine"
                   if args.action == "device" else "exec /usr/bin/trapcompute-worker --self-test")
        result = subprocess.run(
            ["ssh", "-T", target, command],
            check=False,
        )
        return result.returncode

    paths = (args.model, args.init_a, args.init_b)
    if any(paths):
        if not all(p and p.startswith("/") for p in paths):
            parser.error("--model, --init-a and --init-b must all be absolute board paths.")
        os.environ["TRAPCOMPUTE_REMOTE_COMMAND"] = (
            "exec /usr/bin/trapcompute-worker --worker " + " ".join(shlex.quote(p) for p in paths)
        )
    if not os.environ.get("TRAPCOMPUTE_REMOTE_COMMAND"):
        os.environ["TRAPCOMPUTE_REMOTE_COMMAND"] = "exec /usr/bin/trapcompute-worker --worker"

    if args.action in ("benchmark", "endurance"):
        if not __debug__:
            parser.error("Reference validation requires Python assertions; do not use -O.")
        value = args.data_dir or os.environ.get("TRAPCOMPUTE_DATA_DIR")
        if not value:
            parser.error("Set --data-dir or TRAPCOMPUTE_DATA_DIR.")
        root = Path(value).expanduser()
        fixtures = sorted((root / "fixtures").glob("*.jpg"))
        if len(fixtures) != 32 or any(
            not (root / "reference" / (p.stem + "-detections.tsv")).is_file()
            for p in fixtures
        ):
            parser.error("Data directory must contain 32 JPEG fixtures and matching reference TSVs.")
        os.environ["TRAPCOMPUTE_DATA_DIR"] = str(root)
    else:
        if not os.environ.get("TRAPCOMPUTE_CAMERA_URL"):
            parser.error("Set TRAPCOMPUTE_CAMERA_URL to your authorized stream.")
        if args.event_dir:
            os.environ["TRAPCOMPUTE_EVENT_DIR"] = args.event_dir
        for dep in ("cv2", "numpy"):
            if importlib.util.find_spec(dep) is None:
                parser.error("Live mode requires OpenCV and NumPy in this Python environment.")

    runpy.run_module("trapcompute_client._" + args.action, run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
