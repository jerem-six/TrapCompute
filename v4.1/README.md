# TrapCompute V4.1 — Afterburner Streaming Edition

An Orange Pi 4 Pro (A733, 4 GB) acts as a network-attached vision accelerator. A client sends JPEG images over a persistent, authenticated SSH connection and receives detection metadata and annotated JPEGs. A single resident NPU network uses two input/output slots; the worker overlaps preprocessing, inference and postprocessing. Each result is transmitted as soon as it is ready instead of buffering the whole response.

## Measured results (2026-12-18)

| Path | Throughput |
| --- | ---: |
| Original HTTP, warm mean | 43.987 FPS |
| Afterburner HTTP, warm mean | 53.519 FPS |
| Direct SSH streaming, five short runs, mean of warm means | 65.301 FPS |
| Direct SSH streaming, best individual batch | 66.161 FPS |
| Direct SSH streaming, five-minute test, warm transfer/inference rate | 64.884 FPS |
| Five-minute test, total frames / elapsed test time | 63.84 FPS |

Five short runs each validated 128/128 network frames against the same per-image detections, with repeated JPEG output agreement (640/640 total). The five-minute run validated 19,168/19,168 frames in 300.27 seconds; the lowest warm batch was 48.277 FPS. The reported warm rate excludes client-side reference checking between batches; the total-session rate includes it. These are operator-reported lab measurements from repeated 32-image JPEG batches, not independent reproduction or a guaranteed minimum rate.

The workload is the original 640×640, 80-class, UINT8 planar-RGB TrapLab-Vision640-S-A733 model, with JPEG decoding, letterboxing, inference, decoding/NMS, annotation and JPEG quality 95 encoding. Model SHA-256: `7eb5013c482fd28047a34de2ba1c9b1f639fbcafc079f5ae5867b338c9c5d6ac`.

Network results used the experimental 1188 MHz NPU / 890 mV rail, 800 MHz NSI, 600 MHz MBUS operating point. A separate short local benchmark at 900 MHz NSI reached 70.775 FPS; this is not a network measurement. A 900 MHz MBUS experiment failed to boot and was rejected. The release does not install clock changes or modify firmware. The five-minute test does not establish overnight or production stability.

Live demonstration: an existing 15 FPS H.264 camera restream was decoded on the client, resized to 1280×720, encoded to JPEG, and submitted in two-frame batches; annotated JPEGs and detection events were returned. The camera's frame rate is distinct from synthetic corpus throughput. The model can misclassify objects and is not a dedicated deer or smoke detector.

## Source layout

- `engine/vision-worker-stream.cpp`: original native worker and legacy benchmark entrypoints.
- `sdk/`: optional Linux Unix-socket HTTP adapter and persistent worker interfaces. The legacy HTTP server still requires the separately supplied Mission III/V35 adapter, runtime and private feed profiles. It is not the 65 FPS direct SSH path.
- `clients/`: direct-stream reference test, five-minute test and live camera example.

## Build and run

On the A733 board, obtain authorized VIPLite headers/runtime libraries, OpenCV 4 development headers/libraries, an AArch64 C++17 compiler and the compatible model and two initialization tensors. No model, vendor SDK, vendor library, image corpus or private camera configuration is redistributed here. Use your own input/reference corpus of 32 JPEGs paired with per-image detection TSVs. See [redistribution boundaries](../REDISTRIBUTION.md).

Example board build (adjust paths for your authorized runtime installation):

```sh
g++ -O3 -std=c++17 -pthread -I/usr/include/opencv4 \
  engine/vision-worker-stream.cpp -o vision-worker-stream \
  -L/usr/lib/sun60iw2-npu -Wl,-rpath,/usr/lib/sun60iw2-npu \
  -lNBGlinker -lVIPhal -lopencv_imgcodecs -lopencv_imgproc -lopencv_core
```

Verify the resulting binary against your installed runtime and grant only the normal NPU device access required for your account. Use one worker on the NPU at a time; stop any other inference job before starting another. Keep SSH host-key verification enabled and the worker on a trusted, authenticated connection; the direct worker is not intended as a public service for arbitrary uploads.

Example client settings (PowerShell; replace placeholders with your own authorized paths):

```powershell
$env:TRAPCOMPUTE_SSH_TARGET = 'USER@BOARD'
$env:TRAPCOMPUTE_REMOTE_COMMAND = 'exec /path/to/vision-worker-stream --worker /path/to/model.nb /path/to/init-a.bin /path/to/init-b.bin'
$env:TRAPCOMPUTE_DATA_DIR = 'C:\path\to\corpus'
python clients/test_direct_stream.py
python clients/test_endurance.py
```

The data directory must contain `fixtures/*.jpg` (exactly 32 files) and `reference/<image-stem>-detections.tsv` (header: class, confidence, x, y, w, h). The SSH command is supplied by the operator, not by a network request.

For a local webcam/RTSP relay demonstration, install OpenCV and NumPy for your client, set `TRAPCOMPUTE_CAMERA_URL` to an authorized RTSP stream, optionally set `TRAPCOMPUTE_EVENT_DIR` to a private local directory, and run `python clients/live_deer_events.py`. Press Q to stop. The client writes event JPEGs and JSONL locally; protect those recordings and do not add them to a public repository.

## Worker wire format

After initialization, the worker emits the four bytes `TCV4`. Requests consist of a little-endian unsigned 32-bit frame count (1–32), followed by each JPEG's little-endian 32-bit byte length and bytes. A zero count requests shutdown. The response starts with the count and then sends, per frame, a length-prefixed UTF-8 JSON metadata object and a length-prefixed annotated JPEG. Send and receive concurrently to avoid pipe backpressure. The metadata includes the original decoded image dimensions, letterbox geometry, frame index, and detection boxes in 640×640 letterbox coordinates.

The public copy replaces lab-specific addresses, local dataset paths and remote launch paths with environment settings. Core inference code is unchanged. Python syntax and manifest integrity were checked before publishing; the sanitized package has not been re-run on physical NPU hardware.
