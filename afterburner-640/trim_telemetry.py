"""Reduce the private board telemetry log to the published, privacy-reviewed fields.

Usage: python -B trim_telemetry.py telemetry.jsonl telemetry-public.jsonl

Kept: sample timestamps, thermal zones, CPU and devfreq clocks, cooling-device
states, load average and the aggregate and per-CPU time counters from /proc/stat.
Dropped: memory, disk and network counters (device and interface identifiers),
the rest of /proc/stat, and the pressure fields, which were empty because PSI
is disabled on the board. The unredacted log stays in the private archive.
"""

import json
import sys


def cpu_lines(stat):
    return [line for line in (stat or "").splitlines() if line.startswith("cpu")]


def main():
    source, target = sys.argv[1], sys.argv[2]
    with open(source, encoding="utf-8") as src, open(target, "w", encoding="utf-8", newline="\n") as out:
        for line in src:
            row = json.loads(line)
            kept = {
                "utc_ns": row["utc_ns"],
                "monotonic_ns": row["monotonic_ns"],
                "thermal": row["thermal"],
                "cpu_frequencies": {k.split("/")[-3]: v for k, v in sorted(row["cpu_frequencies"].items())},
                "devfreq": {k.split("/")[-2]: v for k, v in sorted(row["devfreq"].items())},
                "cooling_states": {k.split("/")[-2]: v for k, v in sorted(row["cooling_states"].items())},
                "load": row["load"],
                "cpu_stat": cpu_lines(row["cpu_stat"]),
            }
            out.write(json.dumps(kept, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
