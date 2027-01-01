# TrapCompute 4.1.4 | Public YOLOv5s models

**Download:** [Board engine, ARM64 .deb](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.4/trapcompute-engine_4.1.4_arm64.deb) · [Windows installer, unchanged from 4.1.3](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.4/TrapCompute-V4.1.3-Windows-Installer.zip) · [Checksums](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.4/SHA256SUMS) · [All release files](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.4)

Download your own model from the vendor or convert it locally. No weights, SDKs, runtimes or photographs are included. Use only models and tools you trust and have permission to use. See the vendor terms and the package notices before use.

## Choose a route

| ARM64 board | Simple Radxa download | Faster A733 conversion | Rockchip conversion |
|---|---:|---:|---:|
| Orange Pi 4 Pro | 42.74 FPS | 56.21 FPS | — |
| Orange Pi Zero 3W | 44.43 FPS | 54.90 FPS | — |
| Cool Pi 4B | — | — | 82.03 FPS |

Short board-local TCV4 runs on the tested binaries. Each used 32 warm-up JPEGs, then 3 × 32 measured frames including decode, resize, inference, detection processing, rendering and JPEG encoding. SSH and model loading were excluded. Times were 2.25 s / 1.71 s on 4 Pro, 2.16 s / 1.75 s on Zero 3W and 1.17 s on Cool Pi. Performance varies. For detection agreement against 94 full-precision ONNX detections on the same 32 images, the simple route matched 78, missed 16 and added 18 on each board. Both converted A733 runs matched 79, missed 15 and added 8. Cool Pi matched 88, missed 6 and added 3. Match equal classes one-to-one per frame in descending IoU order at IoU ≥ 0.50.

**Start on an x86-64 Linux host** with Bash, curl, GNU tar, sha256sum and an empty working folder per board family. For WSL, use Linux storage. Use a separate shell for each block if your interactive shell exits on an error. The board needs a working vendor NPU stack, permission to access it, ARM64 glibc 2.41+, libstdc++6, Python 3.9+, coreutils and OpenCV 4.10 shared libraries. The Orange Pi boards use VIPLite in `/usr/lib/sun60iw2-npu` (4 Pro) or `/opt/yolov5/lib` (Zero 3W). Use a supported board image. A matching SoC name alone is insufficient.

### A733 · Simple download

Run this for either A733 route. It verifies the [Radxa archive](https://dl.radxa.com/cubie/allwinner-model-zoo.tar.gz) and the extracted ready-made model. Stop on any checksum failure.

```bash
set -eu
curl -fL --retry 2 https://dl.radxa.com/cubie/allwinner-model-zoo.tar.gz -o zoo.tar.gz
echo 'f209bbcbc1222c52035ff0ea9796b9de6cdb96598a1c5cf7aaec2a20ab2673a5  zoo.tar.gz' | sha256sum -c -
z=awnpu_model_zoo-v0.9.0-20260116-83a67d4b
tar -xOf zoo.tar.gz "$z/examples/yolov5/model/yolov5s_rt_uint8_a733.nb" > radxa.nb
echo '63a261fcf92b00467c89089541383f4032d5f9f64a2bda5b9e3baa9036faa698  radxa.nb' | sha256sum -c -
```

For the simple route, transfer `radxa.nb` to the board and skip to installation. Its exact hash selects the companion.

### A733 · Faster conversion

In the same folder, use [Radxa's A733 ACUITY setup](https://docs.radxa.com/en/cubie/a7s/app-dev/npu-dev/cubie-acuity-env) to obtain the [Allwinner archive](https://netstorage.allwinnertech.com:5001/sharing/Mh23BhPHq) and load `ubuntu-npu:v2.0.10.2` into Docker. The full 2.9 GB tool download was not tested. Anonymous partial reads verified the nested image archive. Conversion used an already installed copy of that tag. Docker must be usable by your account.

The following changes only `ADD_PREPROC_NODE` in the vendor configuration. It uses the shipped COCO list and the documented 12 iterations. Run once per fresh folder. The vendor scripts can print `pushd` and `popd` errors even after successful stages. We check the generated files after each stage. If the block exits unsuccessfully, stop. A nonempty file and a local digest are preliminary checks. Different conversions can produce different bytes.

```bash
set -eu
mkdir result
docker run --rm --pull=never --network none --read-only \
  --tmpfs /tmp:exec,size=4g --tmpfs /workspace:exec,size=6g \
  --tmpfs /root/.cache:size=1g --cap-drop ALL --security-opt no-new-privileges \
  -v "$PWD/zoo.tar.gz:/zoo.tar.gz:ro" -i \
  ubuntu-npu:v2.0.10.2 bash -c 'exec 3>&1; exec 1>&2; bash -ic "$(cat)"' \
  > result/planar.nb <<'BUILD'
set -eu
cd /workspace
z=awnpu_model_zoo-v0.9.0-20260116-83a67d4b
tar --no-same-owner -xzf /zoo.tar.gz --strip-components=1 "$z/examples/yolov5/convert_model" \
  "$z/examples/dataset/coco_12" "$z/scripts_model_convert"
mkdir examples/yolov5/model
cd examples/yolov5/convert_model
grep -q "^ADD_PREPROC_NODE = True" config_yml.py
sed -i "s/^ADD_PREPROC_NODE = True/ADD_PREPROC_NODE = False/" config_yml.py
grep -q "^ADD_PREPROC_NODE = False" config_yml.py
bash convert_model_env.sh
bash pegasus_import.sh yolov5s_rt || test "$?" = 1
for ext in .json .data _inputmeta.yml _postprocess_file.yml; do
  test -s "yolov5s_rt$ext"
done
grep -q "add_preproc_node: false" yolov5s_rt_inputmeta.yml
bash pegasus_quantize.sh yolov5s_rt uint8 12 || test "$?" = 1
test -s yolov5s_rt_uint8.quantize
bash pegasus_export_ovx_nbg.sh yolov5s_rt uint8 a733 || test "$?" = 1
test -s ../model/yolov5s_rt_uint8_a733.nb
cat ../model/yolov5s_rt_uint8_a733.nb >&3
BUILD
test -s result/planar.nb
sha256sum result/planar.nb
```

Transfer `result/planar.nb` to the board as `planar.nb`. Confirm the SHA-256 you printed against `sha256sum planar.nb` there. Complete the inference check below.

### Cool Pi 4B · Public conversion

Use Python 3.12, [uv](https://docs.astral.sh/uv/getting-started/installation/), Linux graphics libraries for OpenCV and a **new** folder containing [convert-rk3588.py](convert-rk3588.py). This uses [Ultralytics YOLOv5 v6.0](https://github.com/ultralytics/yolov5/releases/tag/v6.0), [Rockchip Toolkit2 2.3.2](https://github.com/airockchip/rknn-toolkit2/tree/v2.3.2), [Rockchip's public settings](https://github.com/airockchip/rknn_model_zoo/blob/837db8e992815ff8647eadb709f07067f4bc3a71/examples/yolov5/python/convert.py) and its [20-image subset](https://github.com/airockchip/rknn_model_zoo/blob/837db8e992815ff8647eadb709f07067f4bc3a71/datasets/COCO/coco_subset_20.txt). The script cuts the graph at raw heads 349, 497 and 645.

```bash
set -eu
uv venv --python 3.12 .venv
uv pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.4.0+cpu'
curl -fL --retry 2 'https://raw.githubusercontent.com/airockchip/rknn-toolkit2/v2.3.2/rknn-toolkit2/packages/x86_64/rknn_toolkit2-2.3.2-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl' -o 'rknn_toolkit2-2.3.2-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl'
uv pip install ./rknn_toolkit2-2.3.2-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl \
  'onnx==1.16.2' 'onnxruntime==1.20.1' 'opencv-python==4.10.0.84' 'numpy==1.26.4'
curl -fL --retry 2 'https://github.com/ultralytics/yolov5/releases/download/v6.0/yolov5s.onnx' -o yolov5s.onnx
base=https://raw.githubusercontent.com/airockchip/rknn_model_zoo/837db8e992815ff8647eadb709f07067f4bc3a71/datasets/COCO
curl -fL --retry 2 "$base/coco_subset_20.txt" -o coco_subset_20.txt
echo '291aae7a22566fd2efd902ebb668e3077ac9e23d3c00dd5fb416714ed9cbc0db  coco_subset_20.txt' | sha256sum -c -
mkdir subset
while read -r image || [ -n "$image" ]; do
  curl -fsSL --retry 2 "$base/$image" -o "$image"
done < coco_subset_20.txt
.venv/bin/python convert-rk3588.py
curl -fL --retry 2 'https://raw.githubusercontent.com/airockchip/rknn-toolkit2/v2.3.2/rknpu2/runtime/Linux/librknn_api/aarch64/librknnrt.so' -o librknnrt.so
echo 'd31fc19c85b85f6091b2bd0f6af9d962d5264a4e410bfb536402ec92bac738e8  librknnrt.so' | sha256sum -c -
```

Transfer `public.rknn` and `librknnrt.so` to the board. Compare the printed RKNN digest with `sha256sum public.rknn` there. The Cool Pi needs a compatible RKNPU driver (tested with 0.9.8), render-device access and the verified runtime. Use your existing matching runtime under `/opt/koolio` or `/usr/lib/trapcompute/rk3588s` if present. The latter takes precedence. Run the block below. It keeps an existing runtime and its companion libraries together. On a new installation, first ensure the board provides libopencv_core.so.410, libopencv_imgproc.so.410 and libopencv_imgcodecs.so.410 with their dependencies in the system library path. The runtime alone does not supply OpenCV. Stop if an existing digest differs. Do not add a second runtime over a working setup.

```bash
set -eu
hash=d31fc19c85b85f6091b2bd0f6af9d962d5264a4e410bfb536402ec92bac738e8
dir=/usr/lib/trapcompute/rk3588s
if [ -f "$dir/librknnrt.so" ]; then
  echo "$hash  $dir/librknnrt.so" | sha256sum -c -
elif [ -f /opt/koolio/librknnrt.so ]; then
  echo "$hash  /opt/koolio/librknnrt.so" | sha256sum -c -
else
  echo "$hash  librknnrt.so" | sha256sum -c -
  sudo install -d -m 0755 "$dir"
  sudo install -m 0644 librknnrt.so "$dir/"
  echo "$hash  $dir/librknnrt.so" | sha256sum -c -
fi
```

## Install and prove one inference on the board

Transfer the ARM64 package, your chosen model and the package checksums over trusted SSH. Keep a copy of your last working package and model for rollback. Stop the running worker first. From the board folder with the files, verify the package and install or upgrade it.

```bash
set -eu
grep '  trapcompute-engine_4.1.4_arm64.deb$' SHA256SUMS | sha256sum -c -
sudo dpkg -i ./trapcompute-engine_4.1.4_arm64.deb
```

Run **one** install command matching your route. The installer runs a real JPEG inference before selecting a new model. A failed validation leaves the previous selection in place.

| Route | Command | Expected engine in `--check` |
|---|---|---|
| Simple A733 | `sudo trapcompute-model install ./radxa.nb` | `public vendor (Radxa)` and `vision-worker-radxa-4pro` or `vision-worker-radxa-zero3w` |
| Converted A733 | `sudo trapcompute-model install --custom ./planar.nb` | `custom` and `vision-worker-stream` or `vision-worker-zero3w` |
| Converted RK3588S | `sudo trapcompute-model install --custom ./public.rknn` | `custom` and `vision-worker-rk3588s` |

Run these as the account that will run the worker.

```bash
trapcompute-worker --check && trapcompute-worker --self-test
```

Success requires exit status 0 from install and both checks, the expected engine, your file's digest and **TCV4 JPEG inference and render smoke test PASS**. For custom files expect **format accepted, detection quality not verified**. The saved digest checks that the file has not changed. An exact vendor hash always selects the companion. Other custom A733 files must work on the current planar engine. No fallback occurs. One A733 worker, check or install can own the device at a time. If busy, end the active session before retrying.

Existing TrapLab installations need no model migration. The existing 4.1.3 Windows client works with this package. Use its default worker command without a model override. To return to 4.1.3, stop all workers, reinstall the previous Debian package and run both checks with its original authorized model. Version 4.1.3 cannot use the public models. The new selection record and stored candidates are ignored by 4.1.3 and retained for a later upgrade.

## Supported format

Only board-compiled YOLOv5s v6.0, batch 1, RGB 640 × 640, standard anchors and COCO 80-class order. Three raw heads before decoding and NMS, one each at strides 8, 16 and 32, with grids G = 80, 40 and 20. Each cell has three anchors with 85 values each. **Different anchors or class order can load and produce wrong boxes or labels.** Use trusted models only.

- A733 dimensions below are VIPLite order, fastest dimension first. Custom input is planar UINT8 `[640,640,3,1]` with affine zero point 0 and scale 0.0039216 (tolerance 1e-7). The ready-made companion requires interleaved UINT8 `[3,640,640,1]` with no input affine transform. Outputs may be FP32 without a transform or affine INT8/UINT8 with positive finite scale. Accepted shapes are `[G,G,255,1]`, `[255,G,G,1]`, `[G,G,85,3]` or `[85,G,G,3]`. The two split forms also accept a trailing batch dimension of 1.
- RK3588S input is NCHW `[1,3,640,640]` or NHWC `[1,640,640,3]`. The three raw outputs must be `[1,3,85,G,G]`. Input and outputs require affine INT8 or UINT8 with positive finite scale.

## Recover an A733 session after a lost connection

An interrupted network can leave a worker waiting for input. Reconnect to the board as the same ordinary user. Run `trapcompute-worker --check`. If it still reports **engine busy**, first rule out a running check, model installation or another active client. Let those finish. List your own workers.

```bash
ps -u "$(id -u)" -o pid,etime,args | grep '[/]usr/lib/trapcompute/vision-worker-'
```

Only proceed if you can identify your abandoned worker by PID, elapsed time and model path. Do not stop a live session. The block below needs Linux with Python 3.10 or later and pidfd support. It checks the owner, executable, worker argument and exclusive lock before sending TERM to that specific process. Run it without sudo. If you cannot verify the session, or a check fails, stop and ask the board operator. Leave the lock and SSH settings alone.

```bash
read -r -p 'Abandoned worker PID: ' pid
python3 - "$pid" <<'PY'
import os, signal, sys
from pathlib import Path

pid = int(sys.argv[1])
handle = os.pidfd_open(pid)
p = Path("/proc") / str(pid)
lib = Path("/usr/lib/trapcompute")
allowed = {lib / ("vision-worker-" + suffix)
           for suffix in ("stream", "zero3w", "radxa-4pro", "radxa-zero3w")}
args = (p / "cmdline").read_bytes().split(b"\0")
if (not os.getuid() or p.stat().st_uid != os.getuid()
    or (p / "exe").readlink() not in allowed or args[1:2] != [b"--worker"]
    or len(args) < 4 or b"/candidate.nb" in args[2]):
    sys.exit("Refusing to stop an unverified process")
for fd in (p / "fd").iterdir():
    if os.readlink(fd) != str(lib):
        continue
    info = (p / "fdinfo" / fd.name).read_text()
    if any(row.split()[2:6] == ["FLOCK", "ADVISORY", "WRITE", str(pid)]
           for row in info.splitlines() if row.startswith("lock:")):
        signal.pidfd_send_signal(handle, signal.SIGTERM)
        print("Sent TERM to TrapCompute worker", pid)
        break
else:
    sys.exit("No matching worker lock. Nothing stopped.")
PY
```

After the worker exits, run `trapcompute-worker --check && trapcompute-worker --self-test`. Resume only when both pass. If the engine stays busy, check with the board operator before taking further action.

The 4.1.3 client's benchmark and endurance checks require reference files made for your chosen model and input images. For details on custom paths and the launcher commands, see the [release notes](RELEASE-NOTES.md).
