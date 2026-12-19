# TrapCompute V4.1.2 — two-board package

The V4.1.2 packaging update keeps the V4.1 streaming protocol and original engine implementation. It adds board-specific native workers, a Windows/Python client installer, installed-command discovery and a synthetic JPEG smoke test.

## Compatibility
- Orange Pi 4 Pro (A733), tested on Armbian with VIPLite and OpenCV 4.10.
- Orange Pi Zero 3W (A733), tested with its existing vendor VIPLite runtime and OpenCV 4.10.
- AArch64 userland, compatible glibc (tested 2.43 and 2.41 respectively), OpenSSH and Python 3.10+ on the workstation.

The private V4.1.2 engine package was installed and passed the synthetic-JPEG inference/render test on both boards. The public external-model packaging variant is a separate candidate pending hardware qualification. The client was tested against both boards; the Windows CMD installer has not been separately qualified.

## Public redistribution boundary

No compiled model, vendor runtime/headers, real input fixtures, reference dataset, camera recording or credentials are included. The package builder generates its own neutral synthetic initialization data and smoke image. It consumes already built TrapCompute workers (see the original [engine source](../v4.1/engine/vision-worker-stream.cpp)) and verifies their recorded SHA-256 hashes. See [redistribution](../REDISTRIBUTION.md).

## Install (once the public engine package is qualified and released)

First establish the compatible vendor NPU driver, VIPLite/OpenCV runtime, and an authorized copy of the original Vision640-S compiled model independently. Install the public Debian package and provision your model:

```sh
sudo apt install ./trapcompute-engine_4.1.2+external1_arm64.deb
sudo trapcompute-model install /path/to/authorized/TrapLab-Vision640-S-A733.nb
trapcompute-worker --self-test
```

On the workstation, extract the Windows installer ZIP and run the CMD installer, or install the client wheel using pip:

```powershell
python -m pip install .\trapcompute_client-4.1.2-py3-none-any.whl
python -m trapcompute_client self-test --target USER@BOARD
```

The smoke test needs no external JPEG corpus. Exact-reference benchmarks need the separately obtained authorized 32-image corpus and matching TSVs.

No package changes clocks, firmware, drivers or network settings. Model provisioning is a one-time step. A generic sun60iw2 device-tree model string was observed on the tested Zero 3W OS; this is not a claim of general support for all A733 devices.

## Recorded performance (prior qualified engines, not installation defaults)

- TrapI4: five-minute direct SSH run, 19,168/19,168 exact-reference network frames, 64.884 warm FPS.
- Zero 3W: 63.377 warm FPS over direct USB Ethernet, 128/128 exact-reference network frames.
- The above results used tuned experimental configurations; stock-clock package installation does not guarantee 60 FPS.

## Maintainer build

Run `bash build-public-engine-4.1.2.sh /path/to/staged-release` on ARM64 with the two validated native workers staged as `staging/worker-trapi4` and `staging/worker-zero3w`. This does not require a model. The output package must pass the self-test on both boards with the separately provisioned model before release. The public and private package artifacts are distinct; do not upload the private bundled-model build.
