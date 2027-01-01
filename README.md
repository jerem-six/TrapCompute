# TrapCompute

## V4.1.4 — use public YOLOv5s models on all three boards

**Download V4.1.4:** [Board engine, ARM64 .deb](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.4/trapcompute-engine_4.1.4_arm64.deb) · [Windows installer, unchanged from 4.1.3](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.4/TrapCompute-V4.1.3-Windows-Installer.zip) · [Checksums](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.4/SHA256SUMS) · [All release files](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.4)

**Models are not included, but you can now get one yourself.** Follow the [model guide](v4.1.4/README.md):

| Board | Radxa's ready-made model | Model you convert |
| --- | ---: | ---: |
| Orange Pi 4 Pro | 42.74 FPS | 56.21 FPS |
| Orange Pi Zero 3W | 44.43 FPS | 54.90 FPS |
| Cool Pi 4B | — | 82.03 FPS |

These are short tests on the board: 96 JPEGs after 32 warm-up frames, including decode, inference, drawing and JPEG encoding. They exclude the network and are not sustained ratings. The boards also need a compatible vendor runtime, supplied separately.

**Mixed licensing.** The A733 workers, launchers and Windows client are MIT. The Debian package also contains a proprietary Rockchip worker that is free for noncommercial use. Commercial use and redistribution of its proprietary portions require separate written permission.

[Model guide and installation](v4.1.4/README.md) · [Release notes](v4.1.4/RELEASE-NOTES.md) · [Asset manifest](v4.1.4/ASSETS.json) · [Distribution terms](REDISTRIBUTION.md)

## V4.1.3 Dual1 — Allwinner A733 and Rockchip RK3588S

**Download V4.1.3:** [Board engine, ARM64 .deb](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.3/trapcompute-engine_4.1.3_arm64.deb) · [Windows installer](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.3/TrapCompute-V4.1.3-Windows-Installer.zip) · [Checksums](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.3/SHA256SUMS) · [All release files](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.3)

**V4.1.3 cannot use the public models above. Models are not included, and this is not a ready-to-run install.** The software needs the exact compiled model for your board, which you must already have and be permitted to use. No verified public download for either model exists. Without that file, inference will not run. [Check the required models](v4.1.3/README.md#identify-your-model) before installing.

Dual1 uses one Windows client for Orange Pi 4 Pro, the previously tested Orange Pi Zero 3W configuration and Cool Pi 4B. It also needs a compatible vendor runtime, supplied separately. [V4.1.2 for A733](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.2) remains available.

**Mixed licensing.** Existing MIT permissions remain intact. The combined Debian package contains a proprietary Rockchip worker with free noncommercial use. Commercial use and redistribution of the proprietary portions require separate written permission.

[Compatibility, setup and test results](v4.1.3/README.md) · [Release notes](v4.1.3/RELEASE-NOTES.md) · [Asset manifest](v4.1.3/ASSETS.json) · [Distribution terms](REDISTRIBUTION.md)

## V4.1.2 — two-board installer

[Public packaging instructions and qualification status](v4.1.2/README.md) · [Redistribution boundaries](REDISTRIBUTION.md)

The public external-model engine package (`4.1.2+external1`) passed installed-command compatibility and synthetic JPEG inference/render smoke tests on both Orange Pi 4 Pro and Orange Pi Zero 3W. Compiled models and vendor runtimes are provisioned separately. Check [GitHub Releases](https://github.com/jerem-six/TrapCompute/releases) for the downloadable public assets. Performance figures below refer to prior measured experimental configurations.

## V4.1 — Afterburner Streaming Edition (2026-12-18)

**65.301 FPS mean warm JPEG-to-JPEG network throughput** across five independent short runs; a separate five-minute direct SSH streaming test validated 19,168/19,168 frames at 64.884 warm FPS (63.84 FPS including intervening client verification). Original 640×640 Vision640-S model, annotated JPEG output at quality 95, no model or workload reduction. Experimental hardware configuration; not overnight qualification.

[Source, setup, protocol and benchmark limitations](v4.1/README.md) · [Reported aggregate results](v4.1/results.json)

## Broke Boys Need Boards Too

[![Buy me a chip on Ko-fi](https://img.shields.io/badge/Buy%20me%20a%20chip-Ko--fi-FF5E5B?logo=kofi&logoColor=white)](https://ko-fi.com/jeremsix)

Support is entirely optional. If this project saved you time or helped you build something, a tip helps fund new single-board computers, testing equipment, NPU research and independent hardware validation at TrapLab.

## Historical v0.1 SDK and Afterburner results

TrapCompute lets an application submit four-feed object detection jobs to an Orange Pi 4 Pro A733 board. The SDK exposes a private SSH-forwarded endpoint. The board decodes the H.264 feeds and keeps one native V35 model resident for each job. J6 receives detection metadata.

The historical 15-second SDK integration job streamed **795 records** across four feeds. A separate 600-second endurance run delivered **52.003 FPS** with zero backend drops and zero reconnects. Both ran inference on the board at the stock 852 MHz NPU clock. The sanitized aggregates retain these measurements. The runs do not establish camera-capture performance, hard real-time behavior, or model accuracy equivalence.

## Mission V endurance and power

TrapI4 sustained **52.006 FPS for one hour** with **187,220 detections**, zero backend drops or reconnects, and **4.850 Wh measured DC input energy**. [Mission V results and Passive Pass comparison](docs/mission-v.md)

## Afterburner 640: NPU scheduling benchmark

Afterburner 640 is a separate harness. It measures the NPU on fixed four-stream schedules using preprocessed 640×640 fixtures held in NPU memory, with a zero-copy output handoff and CPU decode overlapped with inference. It does not replace the end-to-end results above. It has no RTSP, no H.264 decoding, no network path and no power measurement.

| Benchmark | Input path | Model | NPU clock | Aggregate FPS | Latency P50 / P95 | Power |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| v0.1 endurance (600 s) | 4 × RTSP/H.264, decoded on board | V35 | 852 MHz | 52.003 delivered | — | — |
| Mission V (3,600 s) | 4 × RTSP/H.264, decoded on board | V35 | 852 MHz | 52.006 delivered | 44–53 ms P50 per feed, ingress to detection | 4.850 W DC |
| Afterburner 640 (60 s) | 4 × resident local fixtures | YOLOv5s | 1,116 MHz | 60 scheduled, all delivered | 18.39 / 19.04 ms, schedule to detection | not measured |
| Afterburner 640 (60 s) | 4 × resident local fixtures | YOLOv5n | 1,116 MHz | 140 scheduled, all delivered | 9.50 / 10.31 ms, schedule to detection | not measured |
| Half Million (3,600 s) | 4 × resident local fixtures | YOLOv5n | 1,116 MHz | 139.9986 delivered (503,995 of 504,000) | 9.584 / 10.343 ms, schedule to detection | 4.570 W monitored DC input |

In every Afterburner run, every delivered frame's detections matched the one-at-a-time reference output. The figures are the rates tested, not maximums. The one-hour run skipped 5 frames and had 23 deadline misses (latency over 28.57 ms) in two brief incidents, so it did not meet its zero-exception criteria. Its power figure covers a fixture-only workload, so it can't be compared directly with Mission V. [Operation Half Million results](docs/half-million.md) · [Evidence package (v0.3 release)](https://github.com/jerem-six/TrapCompute/releases/tag/v0.3) [Design, results, limitations and reproduction](docs/afterburner-640.md) · [Evidence package (v0.2 release)](https://github.com/jerem-six/TrapCompute/releases/tag/v0.2)

## Run a demo with synthetic inputs

Use Python 3.10+ and an existing Mission III board adapter and V35 runtime. The board adapter directory needs `rtsp-four-live.py`, `rtsp-ingest.py`, and four private `feed-1.json` through `feed-4.json` profiles for your synthetic endpoints. Keep those profiles outside the release. The runtime directory needs the authorized appliance executable, model, initialization fixtures and loader. [Redistribution boundaries](REDISTRIBUTION.md)

Configure an operator-controlled RTSP relay to accept four H.264 publishers and let the board read them. Map the four private board profiles to the four synthetic paths. Run this once in each of four publisher terminals, changing the feed number from 1 through 4. Replace the relay placeholder with your relay address.

```powershell
$feed = 1
$relayAddress = 'REPLACE_WITH_YOUR_RELAY_ADDRESS'
$hue = 70 * $feed
ffmpeg -re -f lavfi -i "testsrc2=size=640x640:rate=13,hue=h=$hue" -an -pix_fmt yuv420p -c:v libx264 -preset ultrafast -tune zerolatency -g 26 -bf 0 -rtsp_transport tcp -f rtsp "rtsp://${relayAddress}:8554/synthetic$feed"
```

Copy `sdk/trapcompute_server.py` to a private owned directory on the board and run it with `--adapter` and `--runtime` pointing to the deployed directories. Forward local loopback port 18141 to the board's `api.sock`, substituting your account, address and absolute socket path.

```text
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18141:/ABSOLUTE/PATH/api.sock USER@BOARD
```

From J6, run `python -B sdk/demo.py --seconds 15`. The demo uses only the SDK for discovery, capacity, submission and result retrieval. It writes detection JSONL to stdout and progress to stderr. The separate demo ZIP contains the client, demo and quick start.

## HTTP contract

| Request | Purpose |
| --- | --- |
| `GET /v1/device` | Discover the supported workload and configured profile. |
| `GET /v1/capacity` | Read the single SDK job slot and active job ID. |
| `POST /v1/jobs` | Submit `{"workload":"v35.rtsp.h264","profile":"j6-four","seconds":15}`. Valid duration is 10–120 seconds. |
| `GET /v1/jobs/{id}` | Check job state and per-feed record counts. |
| `GET /v1/jobs/{id}/results?cursor=0&limit=128` | Page available detection records using the returned cursor. |

Run `python -B verify.py` from this directory to verify the checksums and reconcile the sanitized counts offline. To recompute the Afterburner 640 results from the release evidence, run `python -B afterburner-640/verify_afterburner.py PATH/TO/trapcompute-afterburner-640-evidence`. For the one-hour run, use `afterburner-640/verify_endurance.py` with the v0.3 package. See the [changelog](CHANGELOG.md).

## License

The original source and documentation in this repository retain their [MIT licence](LICENSE). The [redistribution policy](REDISTRIBUTION.md) explains the separate terms for the Rockchip binary in V4.1.3 and V4.1.4 and third-party materials.
