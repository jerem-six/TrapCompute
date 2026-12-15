# Operation Half Million — one-hour Afterburner endurance run

On December 14–15, 2026, the [Afterburner 640](afterburner-640.md) harness ran YOLOv5n on four logical streams at 35 FPS each for **3,600 seconds**. It delivered **503,995 of 504,000 scheduled frames (139.9986 FPS)**. Every delivered frame's detections matched the reference output. Monitored DC input averaged **4.570 W**.

The run **did not meet** its strict acceptance criteria. **5 frames were skipped** and **23 delivered frames missed their deadline**, in two brief incidents. Both are reported in full below.

> **Scope.** Like the v0.2 runs, this uses preprocessed local fixtures held in NPU memory. It includes no camera, RTSP, H.264 decoding, network path or per-frame input upload, so it is **not** a live-video or network-to-detection result. The NPU ran at **1,116 MHz**, the highest frequency the vendor devfreq table offers. v0.1 and Mission V ran at the stock 852 MHz. This is a single run, analyzed by the project and not independently reproduced. 140 FPS is the rate tested, not a measured maximum.

## Summary

| Metric | Result |
| --- | ---: |
| Model / input | YOLOv5n, 640×640 RGB UINT8 |
| Schedule | 4 streams × 35 FPS × 3,600 s |
| Scheduled / delivered frames | 504,000 / 503,995 |
| Delivered rate | 139.9986 FPS (99.9990% of scheduled) |
| Detection mismatches against the reference | 0 |
| Duplicate frames | 0 |
| Skipped frames | **5** |
| Deadline misses (> 28.57 ms) | **23** |
| On time (delivered within deadline ÷ scheduled) | 99.9944% |
| Scheduling-to-completion P50 / P95 / P99 | 9.584 / 10.343 / 10.622 ms |
| Maximum latency | 56.918 ms |
| NPU clock, 3,601 guard + 3,600 telemetry samples | 1,116 MHz in every sample |
| Highest thermal guard reading | 53.072 °C (stop threshold 75 °C) |
| Average monitored DC input | 4.570 W |
| Monitored DC input energy, 3,600 s | 4.570 Wh |
| Frames per joule / energy per frame | 30.64 / 32.64 mJ |

Percentiles use nearest rank over all delivered frames from all four streams. Latency runs from a frame's scheduled release time to the moment its detections are written.

## Definitions

- **Skipped frame:** a scheduled `(stream, sequence)` pair with no frame record. When the harness falls behind, it moves to a stream's newest released frame, by design, so older ones are skipped.
- **Deadline miss:** a delivered frame whose scheduling-to-completion latency **exceeds 28.57 ms** (1000 ⁄ 35 ms, one per-stream frame period). The harness has no deadline of its own. This threshold was set during analysis. Skipped frames are counted separately and not as deadline misses.

## The two incidents

| Board time | Event | Frames |
| --- | --- | ---: |
| 50:56.929 | Deadline misses (latency up to 29.70 ms) | 4 |
| 52:39.650 | Deadline misses (latency up to 56.918 ms) | 19 |
| 52:39.664–52:39.700 | Skipped frames (stream 0: 1, stream 1: 2, stream 2: 2) | 5 |

Each incident follows the same pattern: latency jumps, then recovers over about 0.1–0.3 s as the backlog clears. Outside these two windows, no frame exceeded 28.57 ms. No detection was wrong during either incident. The NPU clock stayed at 1,116 MHz, and temperatures were normal.

**Cause: not established.** One observation is worth testing. CPU6, the core that runs decode and NMS, uses the `schedutil` governor with a 416 MHz minimum. It read 416 MHz in 3,539 of the 3,600 one-second telemetry samples, and 2,002 MHz in only 10. One of those 10 samples falls about 0.2 s after the 52:39 incident began, while the backlog was still clearing. That fits a short CPU-side stall during a frequency ramp, but it is a **hypothesis, not a confirmed cause**. One-second sampling can't resolve a 36 ms event, and the kernel's pressure-stall information (PSI) was disabled, so the scheduler pressure fields are empty. The 50:56 incident has no matching frequency change in the samples. Testing the hypothesis needs a separate run with CPU6 pinned, which has not been done.

## Heat soak

| Window | Frames | P50 | P95 | P99 |
| --- | ---: | ---: | ---: | ---: |
| First 5 minutes | 42,000 | 9.556 ms | 10.327 ms | 10.618 ms |
| Final 5 minutes | 42,000 | 9.598 ms | 10.350 ms | 10.619 ms |
| Change | | +0.44% | +0.22% | +0.01% |

Highest reading per thermal zone during the hour, from the once-per-second telemetry logger: NPU 52.762 °C, DDR 51.088 °C, CPU little 48.546 °C, GPU 48.422 °C, CPU big 47.926 °C. The harness's own guard, which samples at different instants, peaked at 53.072 °C. No thermal cooling device left state 0.

## Power: monitored DC input

An ESP32-S3 and INA219 sampled the board's DC input about once per second. The log holds 3,988 consecutive samples, with a largest gap of 1.006 s. Five clock exchanges before the run and five after it give the board-to-workstation offset. The lowest round-trip exchange on each side is used, interpolated linearly across the run, to place the board's exact 3,600-second benchmark window on the power log. Energy uses trapezoidal integration over that window, interpolated at its edges.

| Measurement | Result |
| --- | ---: |
| Samples in window | 3,600 |
| Average / energy | 4.570 W / 4.570 Wh |
| ESP32 cumulative counter over the same window | 4.570 Wh |
| Peak / P95 sample | 6.555 W / 5.251 W |
| Average / minimum voltage | 4.949 V / 4.840 V |
| Average / peak current | 0.923 A / 1.321 A |
| Before the harness started (136 samples) | mean 3.075 W, median 2.935 W |
| After the harness ended (244 samples) | mean 2.894 W |

The idle figures are given as measured. No single "idle baseline" is claimed. These are **monitored DC input** figures for the board's supply path. They are not AC wall power, and the cooler was not metered separately.

The 4.570 W figure must **not** be compared with Mission V's 4.850 W as an efficiency gain. Mission V included H.264 decoding, RTSP ingest and network delivery at 852 MHz. This run includes none of those, at 1,116 MHz.

## Harness and evidence

The harness is [`afterburner-640/src/dual-zero-endurance.cpp`](../afterburner-640/src/dual-zero-endurance.cpp). It differs from the v0.2 `dual-zero-nano.cpp` in only two ways: it accepts durations up to 3,600 s, and it logs `benchmark_start_utc_ns`. Its out-of-range error message still says "5–600 seconds". The board-built binary that ran has SHA-256 `1855cc40b024f875838b29031718a2844bd1d1bd075328a57c1aa1974a28d362`. The shared runner, the fixture manifest and the 88 YOLOv5n reference TSVs are identical to v0.2. Command:

```bash
./dual-zero-endurance yolov5n-640.nb fixtures-640 3600 35 > frames.jsonl 2> board.stderr
```

The [evidence package](https://github.com/jerem-six/TrapCompute/releases/tag/v0.3) contains the source, binary, raw `frames.jsonl`, `board.stderr`, reduced telemetry, power and clock-sync CSVs, reference TSVs and checksums. `PACKAGE.md` in the package lists its differences from the private archive. The models and fixtures are not redistributed, as in v0.2.

**Telemetry privacy.** The board logged memory, disk and network counters alongside thermal and clock data. The published `telemetry-public.jsonl` keeps timestamps, thermal zones, CPU and devfreq clocks, cooling states, load average and CPU time counters. [`afterburner-640/trim_telemetry.py`](../afterburner-640/trim_telemetry.py) produces it from the original. The unredacted log stays private, and its SHA-256 is recorded in `PACKAGE.md`.

### Verify

Extract the package. Then, from a TrapCompute checkout, run:

```
python -B afterburner-640/verify_endurance.py PATH/TO/trapcompute-half-million-evidence
```

The script checks all package checksums. It recomputes every value in [`endurance-results.json`](../afterburner-640/endurance-results.json): frame integrity against the reference TSVs, skipped frames, deadline misses, percentiles, heat-soak windows, clock and thermal readings, the CPU6 counts, and the power integration including clock sync. It stops on any difference. Add `--print` to see the recomputed values.

## Acceptance

| Criterion | Result |
| --- | --- |
| One uninterrupted hour | Pass |
| 140 FPS nominal schedule | Sustained: 139.9986 FPS delivered |
| Detection correctness | Pass: 0 mismatches in 503,995 frames |
| Thermal stability | Pass: peak 53.072 °C, NPU at 1,116 MHz throughout |
| Power telemetry | Pass: 3,600 window samples, integration matches the device counter |
| Zero skipped frames | **Fail: 5** |
| Zero deadline misses | **Fail: 23** |
| Archive and executable checksums | Pass |

## Limitations

- Fixture-based. No capture, decode, network or per-frame input transfer.
- One run. No repeat or independent reproduction.
- NPU at 1,116 MHz, against the stock 852 MHz in v0.1 and Mission V.
- The cause of the two incidents is unknown. The CPU6 governor link is a hypothesis.
- Model accuracy was not evaluated. Detections were compared with the same model's one-at-a-time output on the same NPU.
- Power is monitored DC input on one supply path. It is not AC wall power and excludes separate cooler metering.
- The models and fixtures are not published, so others can't rerun the benchmark from the package alone.
