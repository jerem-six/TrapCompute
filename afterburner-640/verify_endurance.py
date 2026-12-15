"""Recompute the Operation Half Million one-hour results from the v0.3 evidence package.

Usage:
  python -B afterburner-640/verify_endurance.py PATH/TO/trapcompute-half-million-evidence
  python -B afterburner-640/verify_endurance.py PATH --print   (print measured values as JSON)

Checks the package checksums, then recomputes frame integrity, skipped frames,
deadline misses, latency percentiles, heat-soak windows, NPU clock, thermal
readings, the CPU6 frequency observation and monitored DC input power. It
compares each value with endurance-results.json. Standard library only.
"""

from datetime import datetime
from hashlib import sha256
import csv
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
RUN = "endurance-20261214-223409"
POWER = "TrapI4-power-20261214-223230.csv"
SYNC = "TrapI4-clock-sync-20261214-223409.csv"


def require(condition, message):
    if not condition:
        raise SystemExit(f"Verification failed: {message}")


def nearest_rank(values, q):
    return values[max(0, math.ceil(q * len(values)) - 1)]


def check_manifest(root):
    names = set()
    for line in (root / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1)
        path = (root / name).resolve()
        require(path.is_relative_to(root.resolve()) and name not in names, f"manifest path {name}")
        h = sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        require(h.hexdigest() == digest, f"checksum {name}")
        names.add(name)
    files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p.name != "SHA256SUMS"}
    require(files == names, "package manifest coverage")
    return len(names)


def mmss(seconds):
    return f"{int(seconds // 60)}:{seconds % 60:06.3f}"


def frames(run):
    refs = {}
    for path in (run / "refs640n").glob("*-detections.tsv"):
        rows = path.read_text(encoding="utf-8").splitlines()[1:]
        refs[int(path.name.split("-")[0])] = [
            [int(r[0])] + [float(x) for x in r[1:]] for r in (row.split("\t") for row in rows) if r[0]
        ]
    require(len(refs) == 88, "reference count")
    start = done = None
    seen = set()
    duplicates = mismatches = 0
    records = []
    with open(run / "frames.jsonl", encoding="utf-8") as f:
        for line in f:
            if not line.startswith("{"):
                continue  # VIPLite version banner
            o = json.loads(line)
            if o["type"] == "start":
                start = o
                continue
            if o["type"] == "done":
                done = o
                continue
            key = (o["stream"], o["sequence"])
            duplicates += key in seen
            seen.add(key)
            ref = refs[o["fixture"]]
            got = o["detections"]
            if len(got) != len(ref) or any(a[0] != b[0] or a[1:] != b[1:] for a, b in zip(got, ref)):
                mismatches += 1
            records.append((o["scheduled_ns"], (o["completed_ns"] - o["scheduled_ns"]) / 1e6))
    require(start and done and done["delivered"] == len(records), "start/done records")
    streams, rate, seconds = start["streams"], start["per_stream_fps"], start["seconds"]
    total_rate = streams * rate
    scheduled = total_rate * seconds
    skipped = []
    for s in range(streams):
        have = {q for (st, q) in seen if st == s}
        for q in range(rate * seconds):
            if q not in have:
                due = ((q * streams + s) * 10**9 + total_rate - 1) // total_rate
                skipped.append(due / 1e9)
    deadline_ms = 1000 / rate
    late = sorted(t / 1e9 for t, lat in records if lat > deadline_ms)
    incidents = []
    for t in late:
        if incidents and t - incidents[-1][1] < 1.0:
            incidents[-1][1] = t
            incidents[-1][2] += 1
        else:
            incidents.append([t, t, 1])
    latency = sorted(lat for _, lat in records)

    def window(a, b):
        w = sorted(lat for t, lat in records if a * 1e9 <= t < b * 1e9)
        return {"frames": len(w), "p50_ms": round(nearest_rank(w, 0.5), 3),
                "p95_ms": round(nearest_rank(w, 0.95), 3), "p99_ms": round(nearest_rank(w, 0.99), 3)}

    return seconds, {
        "streams": streams,
        "per_stream_fps": rate,
        "scheduled_seconds": seconds,
        "scheduled_frames": scheduled,
        "delivered_frames": len(records),
        "delivered_fps": round(len(records) / seconds, 4),
        "duplicate_frames": duplicates,
        "detection_mismatches": mismatches,
        "skipped_frames": len(skipped),
        "skipped_window": [mmss(min(skipped)), mmss(max(skipped))] if skipped else [],
        "deadline_ms": round(deadline_ms, 2),
        "deadline_misses": len(late),
        "deadline_miss_incidents": [{"start": mmss(a), "frames": n} for a, _, n in incidents],
        "delivery_rate_pct": round(100 * len(records) / scheduled, 4),
        "on_time_rate_pct": round(100 * (len(records) - len(late)) / scheduled, 4),
        "p50_ms": round(nearest_rank(latency, 0.50), 3),
        "p95_ms": round(nearest_rank(latency, 0.95), 3),
        "p99_ms": round(nearest_rank(latency, 0.99), 3),
        "max_ms": round(latency[-1], 3),
        "first_5_min": window(0, 300),
        "final_5_min": window(seconds - 300, seconds),
    }


def board(run, seconds):
    stderr = (run / "board.stderr").read_text(encoding="utf-8")
    require("STOP:" not in stderr, "harness stop")
    guard = [(int(hz), int(mc)) for hz, mc in re.findall(r"npu_hz=(\d+) peak_mC=(\d+)", stderr)]
    start_ns = int(re.search(r"benchmark_start_utc_ns=(\d+)", stderr).group(1))
    rows = [json.loads(line) for line in (run / "telemetry-public.jsonl").read_text(encoding="utf-8").splitlines()]
    inside = [r for r in rows if start_ns <= r["utc_ns"] <= start_ns + seconds * 10**9]
    zones = {}
    for r in inside:
        for zone, milli in r["thermal"].items():
            zones[zone] = max(zones.get(zone, 0), int(milli))
    cpu6 = [r["cpu_frequencies"]["cpu6"] for r in inside]
    return start_ns, {
        "guard_samples": len(guard),
        "guard_samples_at_1116_mhz": sum(hz == 1_116_000_000 for hz, _ in guard),
        "guard_peak_c": round(max(mc for _, mc in guard) / 1000, 3),
        "telemetry_samples": len(inside),
        "telemetry_npu_samples_at_1116_mhz": sum(r["devfreq"]["3600000.npu"] == "1116000000" for r in inside),
        "telemetry_peak_c_by_zone": {z: round(v / 1000, 3) for z, v in sorted(zones.items())},
        "cooling_devices_active_samples": sum(any(v != "0" for v in r["cooling_states"].values()) for r in inside),
        "cpu6_samples_at_416_mhz": sum(f == "416000" for f in cpu6),
        "cpu6_samples_at_2002_mhz": sum(f == "2002000" for f in cpu6),
    }


def power(root, run, start_ns, seconds, delivered):
    sync = list(csv.DictReader(open(root / SYNC, encoding="utf-8")))
    start_ms = start_ns / 1e6
    end_ms = start_ms + seconds * 1000
    # Offset = board clock minus host clock, from the lowest round-trip exchange before and after the run,
    # interpolated linearly across the run.
    pick = lambda rows: min(rows, key=lambda r: float(r["rtt_ms"]))
    a = pick([r for r in sync if float(r["board_utc_ms"]) < start_ms])
    b = pick([r for r in sync if float(r["board_utc_ms"]) > end_ms])
    (b0, o0), (b1, o1) = [(float(r["board_utc_ms"]), float(r["estimated_offset_ms"])) for r in (a, b)]
    to_host = lambda board_ms: (board_ms - (o0 + (o1 - o0) * (board_ms - b0) / (b1 - b0))) / 1000
    ws, we = to_host(start_ms), to_host(end_ms)
    process_start = int((run / "process-start-utc-ns.txt").read_text().strip()) / 1e6
    process_end = int((run / "process-end-utc-ns.txt").read_text().strip()) / 1e6

    samples = []
    for r in csv.DictReader(open(root / POWER, encoding="utf-8")):
        seq, volts, amps, watts, _mean, _peak, wh = r["esp32_raw"].split(",")
        samples.append((datetime.fromisoformat(r["host_utc"]).timestamp(), int(seq),
                        float(volts), float(amps), float(watts), float(wh)))
    require(all(b[1] - a[1] == 1 for a, b in zip(samples, samples[1:])), "power sample sequence")

    def at(t, i):
        for a, b in zip(samples, samples[1:]):
            if a[0] <= t <= b[0]:
                return a[i] + (b[i] - a[i]) * (t - a[0]) / (b[0] - a[0])
        raise SystemExit("Verification failed: window outside power log")

    points = [(ws, at(ws, 4))] + [(s[0], s[4]) for s in samples if ws < s[0] < we] + [(we, at(we, 4))]
    joules = sum((q[0] - p[0]) * (p[1] + q[1]) / 2 for p, q in zip(points, points[1:]))
    inside = [s for s in samples if ws <= s[0] <= we]
    watts = sorted(s[4] for s in inside)
    before = [s[4] for s in samples if s[0] < to_host(process_start) - 2]
    after = [s[4] for s in samples if s[0] > to_host(process_end) + 5]
    median = lambda v: sorted(v)[len(v) // 2] if len(v) % 2 else sum(sorted(v)[len(v) // 2 - 1:len(v) // 2 + 1]) / 2
    return {
        "power_samples": len(samples),
        "max_sample_gap_s": round(max(q[0] - p[0] for p, q in zip(samples, samples[1:])), 3),
        "window_samples": len(inside),
        "average_dc_input_w": round(joules / (we - ws), 3),
        "dc_input_energy_wh": round(joules / 3600, 3),
        "esp32_counter_wh": round(at(we, 5) - at(ws, 5), 3),
        "peak_sample_w": watts[-1],
        "p95_sample_w": nearest_rank(watts, 0.95),
        "average_v": round(sum(s[2] for s in inside) / len(inside), 3),
        "minimum_v": min(s[2] for s in inside),
        "average_a": round(sum(s[3] for s in inside) / len(inside), 3),
        "peak_a": max(s[3] for s in inside),
        "frames_per_joule": round(delivered / joules, 2),
        "millijoules_per_frame": round(1000 * joules / delivered, 2),
        "idle_before_samples": len(before),
        "idle_before_mean_w": round(sum(before) / len(before), 3),
        "idle_before_median_w": round(median(before), 3),
        "idle_after_samples": len(after),
        "idle_after_mean_w": round(sum(after) / len(after), 3),
    }


def main():
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    root = Path(sys.argv[1])
    run = root / RUN
    count = check_manifest(root)
    require((run / "fixture-sha256-640.txt").read_bytes() == (HERE / "fixture-sha256-640.txt").read_bytes(),
            "fixture manifest")
    seconds, measured = frames(run)
    start_ns, board_values = board(run, seconds)
    measured.update(board_values)
    measured.update(power(root, run, start_ns, seconds, measured["delivered_frames"]))
    if sys.argv[2:] == ["--print"]:
        print(json.dumps(measured, indent=2))
        return
    published = json.loads((HERE / "endurance-results.json").read_text(encoding="ascii"))
    require(published.keys() == measured.keys(), "result fields")
    for key, value in published.items():
        require(measured[key] == value, f"{key}: measured {measured[key]}, published {value}")
    print(f"PASS: {count} package files; {measured['delivered_frames']} of {measured['scheduled_frames']} frames, "
          f"{measured['skipped_frames']} skipped, {measured['deadline_misses']} deadline misses, "
          f"0 detection mismatches; {measured['average_dc_input_w']} W monitored DC input.")


if __name__ == "__main__":
    main()
