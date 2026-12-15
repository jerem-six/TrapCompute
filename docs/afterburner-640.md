# Afterburner 640 — NPU scheduling benchmark at 640×640

Afterburner 640 is a separate benchmark harness. It does not replace TrapCompute v0.1 or the SDK. It measures how many 640×640 YOLOv5 inferences the Orange Pi 4 Pro NPU completes on a fixed schedule across four logical streams, with CPU post-processing overlapped with NPU execution.

> **Scope.** These runs use preprocessed local fixtures that are resident in NPU memory before timing starts. They include no camera, network, RTSP or H.264 decoding, and no per-frame input upload. They are **not** a live-video or network-to-detection result. The end-to-end figure remains v0.1's **52.003 FPS** over four RTSP/H.264 feeds, and Mission V's one-hour **52.006 FPS** at 4.850 W ([Mission V](mission-v.md)). No power was measured for Afterburner 640.

## Results

Two runs on December 14, 2026. Board: Orange Pi 4 Pro, 4 GB, Allwinner A733, active cooling. Software: Armbian community 26.11 (Ubuntu 26.04), kernel 6.6.98-vendor-sun60iw2, VIPLite driver 2.0.3.2-AW-2024-08-30.

| Metric | YOLOv5s | YOLOv5n |
| --- | ---: | ---: |
| Input | 640×640 RGB, UINT8 | 640×640 RGB, UINT8 |
| Logical streams × scheduled rate | 4 × 15 FPS | 4 × 35 FPS |
| Aggregate scheduled rate | **60 FPS** | **140 FPS** |
| Scheduled duration | 60 s | 60 s |
| Unique frame records (none skipped) | 3,600 | 8,400 |
| Frames whose detections match the reference | 3,600 / 3,600 | 8,400 / 8,400 |
| Scheduling-to-completion P50 | 18.39 ms | 9.50 ms |
| Scheduling-to-completion P95 | 19.04 ms | 10.31 ms |
| Scheduling-to-completion P99 / max | 19.25 / 20.19 ms | 10.58 / 11.25 ms |
| Mean blocked in `vip_wait_network` per frame | 15.99 ms | 6.60 ms |
| Mean CPU decode + NMS per frame (CPU6) | 2.17 ms | 2.74 ms |
| NPU clock, sampled every second | 1,116 MHz throughout | 1,116 MHz throughout |
| Highest thermal-zone reading | 53.26 °C | 50.90 °C |

Percentiles use nearest rank over all frames from all four streams. Latency runs from a frame's scheduled release time to the moment its detections are written, so it covers any wait for the NPU, the inference, output handoff, and CPU decode and NMS. "Thermal zone" is the highest of the five SoC zones (cpub, cpul, ddr, gpu and npu), read once per second.

Every scheduled frame was delivered on every stream. The scheduler is built to skip to a stream's newest released frame when it falls behind, and the sequence numbers show it never did. **These are the two rates tested, not a maximum.** Higher scheduled rates are not part of this evidence. In the YOLOv5s run, the scheduling thread spent 15.99 ms of each 16.67 ms frame interval waiting on the NPU, which suggests little headroom at 60 FPS. That inference was not measured directly.

## How the harness works

The source is in [`afterburner-640/src/`](../afterburner-640/src/). `direct-runner-overlap.cpp` holds the shared VIPLite runner, decode and NMS. `dual-zero-640.cpp` adds the four-stream scheduler and the overlapped pipeline. `dual-zero-nano.cpp` is the same file with the per-stream rate cap raised from 20 to 35 FPS.

**Setup (untimed).** The harness loads the `.nb` network and checks for one 640×640×3 UINT8 input and three YOLO heads (strides 8, 16 and 32, 3 anchors × 85 channels). Each of the 88 fixtures is converted with NEON from interleaved RGB into the network's planar layout. Each one then runs once to record a hash of its detections, and is copied into its own NPU input buffer, which is flushed and kept resident. Fixtures are split into four groups of 22, one per logical stream, and each stream cycles through its group.

**Zero-copy pipeline.** During timing no input bytes are copied. Launching a frame only binds the resident input buffer for its fixture with `vip_set_input`. There are two output slots, each a set of three head buffers. The main thread triggers frame N+1 on the NPU (`vip_trigger_network`) as soon as frame N completes. It then invalidates frame N's output cache, maps its three output buffers and passes the mapped pointers to the CPU worker through a two-entry queue. The worker is pinned to CPU core 6. It decodes the quantized heads directly from mapped NPU memory, without copying, applies the confidence threshold and NMS, and writes the frame record. So the NPU runs one frame while the CPU decodes the previous one.

**Buffer ownership.** A slot is marked busy when it is handed to the worker, and only the worker clears it, after its detections are written. Before reusing a slot, the main thread waits until it is no longer busy, unmaps its previous output mapping, and then rebinds it. One slot is always either on the NPU or with the worker, never both. The profile shows the cost: mean handoff 0.019 ms (YOLOv5s) and 0.011 ms (YOLOv5n), with slot and queue waits under 3 µs per frame.

**Post-processing.** Each head is dequantized with the scale and zero point the runtime reports (logged in `board.stderr`). The decode uses the standard YOLOv5 sigmoid formulation and anchors. It drops candidates whose objectness logit is below log(0.4/0.6), keeps those whose objectness × class probability is ≥ 0.4, and applies class-agnostic NMS at IoU 0.45. All 80 COCO classes are decoded.

**Self-checks.** Before writing a frame, the worker compares its detection hash with the one recorded at setup for that fixture, and stops on any mismatch. Each second, the harness stops if the NPU clock reads anything other than 1,116,000,000 Hz, if any thermal zone is unreadable, or if any zone reaches 75 °C. At the end it requires every submitted frame to have been delivered. Neither run hit a stop.

**Model differences.** Both models use the same harness, the same input contract and the same decode. Only the network differs. `yolov5s-640.nb` is 5,560,400 bytes and `yolov5n-640.nb` is 1,634,128 bytes. Both report quantized UINT8 outputs, with slightly different per-head quantization parameters (see `board.stderr`). The smaller network takes 6.60 ms of NPU wait per frame against 15.99 ms, which accounts for the higher sustained schedule. CPU post-processing is a little slower for YOLOv5n (2.74 ms against 2.17 ms), probably because it produces more pre-NMS candidates. That has not been measured. Neither model's accuracy was evaluated against labeled data.

## NPU clock and thermal configuration

Both runs used the NPU at **1,116 MHz**, the highest frequency the vendor kernel's devfreq table offers (492, 852 and 1,116 MHz). TrapCompute v0.1 and Mission V ran at the stock **852 MHz**, so these results are not clock-for-clock comparable with them. After the runs, the board reported the devfreq `performance` governor at `/sys/class/devfreq/3600000.npu/`. The exact command used to set the clock before the archived runs was not recorded. Instead, the harness checks `cur_freq` once per second and refuses to continue unless it reads 1,116,000,000 Hz. Cooling was active, and the stop threshold is 75 °C. The highest readings were 53.26 °C and 50.90 °C.

## Validation of detections

The reference TSVs (`refs640/` and `refs640n/`) were produced separately with `reference640`, a build of `direct-runner-overlap.cpp` run in `--corpus` mode. That mode pushes each fixture through the ordinary copy-and-flush input path one at a time, then writes `NNN-detections.tsv`. Comparing every frame in `frames.jsonl` with the TSV for its fixture gives **identical class lists and identical printed values for all 3,600 and 8,400 frames**, across all 88 fixtures and 15,230 and 26,404 detections. Comparing the YOLOv5n frames with the YOLOv5s references fails on 7,179 frames, which confirms the check tells the two models apart.

This shows that the overlapped, resident-buffer pipeline gives the same results as one-at-a-time inference on the same NPU and model. It is **not** an accuracy evaluation, and it does not compare against a floating-point YOLOv5.

## Reproduction

### What you need

- Orange Pi 4 Pro (A733) with the vendor VIPLite runtime installed. On the test board, `libNBGlinker.so` and `libVIPhal.so` are in `/usr/lib/sun60iw2-npu/` and registered with `ldconfig`, and `vip_lite.h` is at `/usr/include/vip_lite.h`. No `LD_LIBRARY_PATH` is needed.
- GCC with C++20 (tested: g++ 15.2.0, Ubuntu 15.2.0-16ubuntu1).
- `yolov5s-640.nb` / `yolov5n-640.nb` and the 88 fixtures. **These are not distributed** (see [Redistribution](../REDISTRIBUTION.md)). Each fixture is a raw 640×640×3 RGB file (1,228,800 bytes), named `000.bin` through `087.bin`. `afterburner-640/fixture-sha256-640.txt` lists the expected hashes. The harness refuses to run with any number other than 88.
- Active cooling.

### Build

The flags used for the archived binaries were not recorded. This command was confirmed to build all three sources on the test board. The output is not byte-identical to the archived binaries.

```bash
g++ -std=c++20 -O2 -o dual-zero-640  dual-zero-640.cpp  -L/usr/lib/sun60iw2-npu -lNBGlinker -pthread
g++ -std=c++20 -O2 -o dual-zero-nano dual-zero-nano.cpp -L/usr/lib/sun60iw2-npu -lNBGlinker -pthread
g++ -std=c++20 -O2 -o reference640   direct-runner-overlap.cpp -L/usr/lib/sun60iw2-npu -lNBGlinker
```

`dual-zero-*.cpp` include `direct-runner-overlap.cpp`, so keep it in the same directory.

### Run

Set the NPU to its top operating point and confirm it reads 1116000000. Then check the fixtures and run.

```bash
echo performance | sudo tee /sys/class/devfreq/3600000.npu/governor
cat /sys/class/devfreq/3600000.npu/cur_freq
sha256sum -c fixture-sha256-640.txt

./dual-zero-640  yolov5s-640.nb fixtures-640 60 15 > frames.jsonl 2> board.stderr
./dual-zero-nano yolov5n-640.nb fixtures-640 60 35 > frames.jsonl 2> board.stderr
```

The arguments are model, fixture directory, seconds (5–600) and per-stream FPS (1–20 for `dual-zero-640`, 1–35 for `dual-zero-nano`). The paths in the fixture manifest are relative (`fixtures-640/NNN.bin`), so run `sha256sum -c` from the directory that contains `fixtures-640/`. Records go to stdout. The VIPLite version banner also appears there, and the verifier skips it. Telemetry and the timing profile go to stderr.

To regenerate the reference TSVs, run `./reference640 --corpus yolov5s-640.nb fixtures-640 refs640` with the output directory already created.

### Verify the published evidence

Download the [evidence package](https://github.com/jerem-six/TrapCompute/releases/download/v0.2/trapcompute-afterburner-640-evidence.zip) (SHA-256 `a0f63c341105266369b869ba4be191bfff58e58b9cd0dacb5bb6045a42dff02e`) and extract it. Then run:

```
python -B afterburner-640/verify_afterburner.py PATH/TO/trapcompute-afterburner-640-evidence
```

The script checks every package checksum. It recomputes frame counts, skipped frames, aggregate scheduled rate, percentiles, clock and thermal readings, and the timing profile. It compares every frame's detections with the reference TSVs and stops on any mismatch with [`results.json`](../afterburner-640/results.json). Copy your own `frames.jsonl` and `board.stderr` into the same layout to check a new run.

## Limitations

- Fixtures only. There is no capture, decode, network or per-frame input transfer, and all 88 inputs stay resident in NPU memory.
- Each model ran once, for 60 seconds. There is no long-duration or repeated-run data.
- No power measurement. The 4.85 W figure belongs to Mission V only.
- The NPU ran at 1,116 MHz, against 852 MHz in v0.1 and Mission V.
- Only the scheduled rates of 60 and 140 FPS were tested. Higher rates and the throughput ceiling were not.
- Detections were checked against the same model's one-at-a-time output on the same NPU. Model accuracy was not evaluated.
- The models, fixtures and the fixture-generation and model-conversion steps are not published. Independent reproduction needs equivalent inputs, which the fixture hashes can confirm, and an independently converted model, whose results will differ from these.
- The exact compiler flags and clock-setting commands for the archived runs were not recorded.
- No independent reproduction has been done.
