"""Recompute the Afterburner 640 results from the release evidence package.

Usage: python -B afterburner-640/verify_afterburner.py PATH/TO/trapcompute-afterburner-640-evidence

Checks the package checksums, recomputes throughput and scheduling-to-completion
latency from frames.jsonl, compares every frame's detections with the reference
TSV for its fixture, reads NPU clock and thermal telemetry from board.stderr,
and compares everything with results.json. Standard library only.
"""

from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
RUNS = {"yolov5s": ("build.UQYzrh", "refs640"), "yolov5n": ("nano.QxpDoS", "refs640n")}


def require(condition, message):
    if not condition:
        raise SystemExit(f"Verification failed: {message}")


def nearest_rank(values, q):
    return values[max(0, math.ceil(q * len(values)) - 1)]


def check_manifest(root):
    manifest = root / "SHA256SUMS"
    names = set()
    for line in manifest.read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1)
        path = (root / name).resolve()
        require(path.is_relative_to(root.resolve()) and name not in names, f"manifest path {name}")
        require(sha256(path.read_bytes()).hexdigest() == digest, f"checksum {name}")
        names.add(name)
    files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p != manifest}
    require(files == names, "package manifest coverage")
    return len(names)


def load_refs(directory):
    refs = {}
    for path in sorted(directory.glob("*-detections.tsv")):
        rows = path.read_text(encoding="utf-8").splitlines()[1:]
        refs[int(path.name.split("-")[0])] = [
            [int(r[0])] + [float(x) for x in r[1:]] for r in (row.split("\t") for row in rows) if r[0]
        ]
    return refs


def check_run(root, directory, refdir, expected):
    run = root / directory
    start = done = None
    frames = []
    for line in (run / "frames.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.startswith("{"):
            continue  # the runtime prints its version banner on stdout
        record = json.loads(line)
        if record["type"] == "start":
            start = record
        elif record["type"] == "done":
            done = record
        else:
            frames.append(record)
    require(start and done and done["delivered"] == len(frames), f"{directory} start/done records")
    streams, rate, seconds = start["streams"], start["per_stream_fps"], start["seconds"]
    keys = {(f["stream"], f["sequence"]) for f in frames}
    require(len(keys) == len(frames) == streams * rate * seconds, f"{directory} unique frame count")
    for s in range(streams):
        sequences = sorted(f["sequence"] for f in frames if f["stream"] == s)
        require(sequences == list(range(rate * seconds)), f"{directory} stream {s} skipped frames")

    latency = sorted((f["completed_ns"] - f["scheduled_ns"]) / 1e6 for f in frames)
    require(latency[0] > 0, f"{directory} non-positive latency")

    refs = load_refs(run / refdir)
    require(len(refs) == 88, f"{directory} reference count")
    for f in frames:
        ref = refs[f["fixture"]]
        got = f["detections"]
        require(len(got) == len(ref) and all(a[0] == b[0] and a[1:] == b[1:] for a, b in zip(got, ref)),
                f"{directory} detections differ from reference for fixture {f['fixture']}")

    stderr = (run / "board.stderr").read_text(encoding="utf-8")
    telemetry = [(int(hz), int(mc)) for hz, mc in re.findall(r"npu_hz=(\d+) peak_mC=(\d+)", stderr)]
    require(len(telemetry) == seconds + 1, f"{directory} telemetry samples")
    require({hz for hz, _ in telemetry} == {1_116_000_000}, f"{directory} NPU clock")
    profile = dict(re.findall(r"(\w+)=([\d.]+)", stderr.split("ZERO_COPY_PROFILE", 1)[1].splitlines()[0]))
    require(int(profile["frames"]) == len(frames), f"{directory} profile frame count")
    require("STOP:" not in stderr, f"{directory} harness stop")

    measured = {
        "streams": streams,
        "per_stream_fps": rate,
        "scheduled_seconds": seconds,
        "unique_frame_records": len(frames),
        "aggregate_scheduled_fps": len(frames) / seconds,
        "p50_ms": round(nearest_rank(latency, 0.50), 2),
        "p95_ms": round(nearest_rank(latency, 0.95), 2),
        "p99_ms": round(nearest_rank(latency, 0.99), 2),
        "max_ms": round(latency[-1], 2),
        "frames_matching_reference": len(frames),
        "fixtures_exercised": len({f["fixture"] for f in frames}),
        "npu_hz": telemetry[0][0],
        "peak_thermal_zone_c": round(max(mc for _, mc in telemetry) / 1000, 2),
        "mean_npu_wait_ms": round(float(profile["npu_wait_ms"]), 2),
        "mean_cpu6_post_ms": round(float(profile["cpu6_post_ms"]), 2),
    }
    for key, value in expected.items():
        require(measured.get(key) == value, f"{directory} {key}: measured {measured.get(key)}, published {value}")
    return measured


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    root = Path(sys.argv[1])
    published = json.loads((HERE / "results.json").read_text(encoding="ascii"))
    count = check_manifest(root)
    manifest = (HERE / "fixture-sha256-640.txt").read_bytes()
    for name, (directory, refdir) in RUNS.items():
        require((root / directory / "fixture-sha256-640.txt").read_bytes() == manifest, f"{directory} fixture manifest")
        m = check_run(root, directory, refdir, published[name])
        print(f"PASS {name}: {m['unique_frame_records']} frames, {m['aggregate_scheduled_fps']:g} FPS scheduled, "
              f"P50 {m['p50_ms']} ms, P95 {m['p95_ms']} ms, detections match reference on every frame")
    print(f"PASS: {count} package files verified.")


if __name__ == "__main__":
    main()
