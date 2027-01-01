# Changelog

## V4.1.4 — public YOLOv5s models

- Added support for models users obtain themselves: Radxa's ready-made A733 file, or a local A733 or RK3588S conversion installed with `--custom`. See the [model guide](v4.1.4/README.md). No models are included.
- Added a separate A733 companion worker for Radxa's file, with [source](v4.1.4/engine/vision-worker-radxa.cpp). The existing A733 and RK3588S workers and the Windows client are byte-identical to V4.1.3.
- Changed A733 behaviour: one worker, check or model installation at a time, custom models must be installed before use, and extra engine commands are no longer passed through. See the [release notes](v4.1.4/RELEASE-NOTES.md).

## V4.1.3 Dual1 — A733 and RK3588S

- Added Cool Pi 4B support to the ARM64 engine alongside the A733 workers. The Windows client uses the existing TCV4 protocol over SSH.
- Documented [board compatibility and verification](v4.1.3/README.md), including the limits of the earlier throughput result and emulated checks.
- Kept models and runtimes external. Each board requires an exact compiled model that has no verified public download. The [worker terms](v4.1.3/LICENSE-RK3588S.txt) apply only to new proprietary portions. V4.1.2 and existing MIT grants are unchanged.

## V4.1.2 — two-board packaging

- Added a dual-board ARM64 Debian engine package, `4.1.2+external1`, and a Windows/Python client installer. Both boards passed package installation-state, model checksum, compatibility and inference/render smoke tests. The Zero 3W APT run reported a write error after setup; package state was confirmed clean and subsequent provisioning and smoke test passed.
- Compiled models and vendor runtimes remain external; one-time local model provisioning checks the expected SHA-256. No firmware, clocks or network settings are changed.
- Prior V4.1 performance figures remain separate from the stock installation and smoke-test claims.

## V4.1 — 2026-12-18 (Afterburner Streaming Edition)

- Added native persistent JPEG worker, streaming adapters, direct SSH reference and endurance clients, and a live camera example in `v4.1/`.
- Five independent short runs averaged 65.301 warm FPS; five-minute test validated 19,168/19,168 frames at 64.884 warm FPS (63.84 FPS session wall rate). See [results and limitations](v4.1/README.md).
- Public configuration uses operator-supplied paths and destinations. The inference source is unchanged; physical-hardware qualification applies to the private original, not a fresh run of the sanitized package.
- No firmware, driver, model, runtime, private image fixtures, or camera recordings are included. Earlier benchmark source and evidence are preserved.

## v0.3 — 2026-12-15

- Added Operation Half Million, a one-hour Afterburner endurance run with YOLOv5n at 640×640, 4 × 35 FPS and an NPU clock of 1,116 MHz. 503,995 of 504,000 scheduled frames were delivered (139.9986 FPS), with 0 detection mismatches. Latency was P50 9.584 ms and P99 10.622 ms. Monitored DC input averaged 4.570 W. See [docs/half-million.md](docs/half-million.md).
- Reported the run's failures: 5 skipped frames and 23 deadline misses, where a deadline miss is scheduling-to-completion latency over 28.57 ms. They occurred in two incidents, at 50:56 and 52:39. The cause is not established, and the CPU6 `schedutil` observation is documented as a hypothesis.
- Added `afterburner-640/src/dual-zero-endurance.cpp`, which differs from v0.2 only in a 3,600 s duration cap and a start timestamp. Also added `verify_endurance.py`, `endurance-results.json` and `trim_telemetry.py`.
- Published the raw evidence as a v0.3 release asset, with telemetry reduced to privacy-reviewed fields. The unredacted telemetry stays private, and the models and fixtures are not redistributed.
- v0.1, v0.2 and Mission V files and evidence are unchanged.

## v0.2 — 2026-12-14

- Added the Afterburner 640 NPU scheduling benchmark as a separate harness: four logical streams over resident preprocessed 640×640 fixtures, a zero-copy output handoff, and CPU decode on core 6 overlapped with NPU execution. Source is in `afterburner-640/src/`. See [docs/afterburner-640.md](docs/afterburner-640.md).
- Recorded two 60-second runs at an NPU clock of 1,116 MHz. YOLOv5s: 60 FPS scheduled and delivered, latency P50 18.39 ms and P95 19.04 ms. YOLOv5n: 140 FPS scheduled and delivered, latency P50 9.50 ms and P95 10.31 ms. All frames matched the reference detections.
- Published the raw evidence as a v0.2 release asset: frame logs, board telemetry, reference TSVs, binaries, sources and checksums. The models and fixtures are not redistributed.
- Added `afterburner-640/verify_afterburner.py` and `afterburner-640/results.json` for offline recomputation.
- The v0.1 SDK, its 52.003 FPS end-to-end result and the Mission V results are unchanged. Afterburner 640 includes no RTSP, H.264 decoding, network path or power measurement.

## v0.1 — 2026-12-13

- First release. The TrapCompute SDK runs four-feed RTSP/H.264 detection on the Orange Pi 4 Pro with a 52.003 FPS 600-second endurance result. Mission V (one hour, 52.006 FPS, 4.850 W DC input) was added after the release.
