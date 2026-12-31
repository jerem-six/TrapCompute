# TrapCompute V4.1.3 Dual1

**Download:** [Board engine, ARM64 .deb](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.3/trapcompute-engine_4.1.3_arm64.deb) · [Windows installer](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.3/TrapCompute-V4.1.3-Windows-Installer.zip) · [Checksums](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.3/SHA256SUMS) · [All release files](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.3)

The [V4.1.2 A733 installers](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.2) remain available. V4.1.2 does not support the Cool Pi 4B.

One Windows client can send JPEGs over SSH to an Orange Pi running the Allwinner A733 worker or a Cool Pi 4B running the Rockchip RK3588S worker. The ARM64 package selects a worker on the board. Each request returns detections and an annotated JPEG over the existing TCV4 connection.

**Models are not included. Check yours before installing.** You need the exact compiled file for your board and permission to use it. No public acquisition path for either exact model has been verified. If you lack the file or the rights, stop before installing. The software does not download weights.

[Release notes](RELEASE-NOTES.md) · [Asset manifest](ASSETS.json) · [Redistribution](../REDISTRIBUTION.md) · [V4.1.2 for A733](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.2)

## Compatibility

| Target | Required environment | Evidence for this version |
| --- | --- | --- |
| Orange Pi 4 Pro · A733 | Compatible VIPLite driver and runtime, Vision640-S A733 model | 128/128 responses matched on hardware. Isolated downgrade to `4.1.2+external1` passed. |
| Orange Pi Zero 3W · A733 | Previously tested A733 image, VIPLite and the same A733 model | V4.1.2 passed installed checks. Original A733 files retained. The new launcher was not retested on this board. |
| Cool Pi 4B · RK3588S | RKNPU driver (tested with 0.9.8), render-device access, ARM64 RKNN runtime 2.3.2, Native-005 INT8 model | 128/128 responses matched on hardware. Standalone output matched before and after isolated removal. |
| Windows workstation | Python 3.10 or later, pip and OpenSSH | Offline installation, downgrade and reinstallation passed. Client exercised both physical board families. |

The Debian package requires ARM64 Linux, glibc 2.41 or later, libstdc++6, Python 3.9 or later and compatible OpenCV 4.10 shared libraries. Supply the board driver and runtime separately. A shared SoC identifier does not establish compatibility with other boards. The included RKNN SDK licence is from v2.5.0. The tested runtime remains **2.3.2**.

## Identify your model

| Board family | Compiled file | Required SHA-256 |
| --- | --- | --- |
| A733 | `TrapLab-Vision640-S-A733.nb` | `7eb5013c482fd28047a34de2ba1c9b1f639fbcafc079f5ae5867b338c9c5d6ac` |
| RK3588S | `native005-int8.rknn` | `b1948ba5f4f0e69e41e5a5eaac1b4f50721d25222cf1b31be60a5aa2beb5c2d0` |

Run `sha256sum /path/to/model` on the board. A matching digest establishes file identity only. Confirm permission for your intended use with the model provider, including commercial deployment where relevant. A generic YOLOv5s download or a fresh conversion can produce different bytes. Renaming a file does not make it compatible.

## Installation

1. Review the [package notice](NOTICE.txt), [MIT scope](LICENSE.txt), [Rockchip worker terms](LICENSE-RK3588S.txt) and [RKNN SDK licence](LICENSE-ROCKCHIP-RKNN.txt). The combined Debian package contains a proprietary worker even when installed on an A733 board.
2. Download the [board package](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.3/trapcompute-engine_4.1.3_arm64.deb) and [Windows installer](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.3/TrapCompute-V4.1.3-Windows-Installer.zip) from the [V4.1.3 release](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.3). Compare each downloaded file with the [manifest](ASSETS.json) or [release checksums](SHA256SUMS). The GitHub source archives do not include the worker binary.
3. Keep the existing engine, model and Windows environment for rollback. If your application requires a specific earlier engine, keep that installation in place.
4. Install on the intended board. Skip the model installation command if the authorized model is already provisioned. Substitute its actual absolute path otherwise. Run both checks as the account that will run inference.

```sh
sudo apt install ./trapcompute-engine_4.1.3_arm64.deb
sudo trapcompute-model install /absolute/path/to/authorized-model
trapcompute-worker --check
trapcompute-worker --self-test
```

On the Cool Pi, the launcher expects the matching `librknnrt.so` under `/usr/lib/trapcompute/rk3588s` or the existing `/opt/koolio` layout. Keep runtime directories administrator-controlled.

5. Extract the Windows installer ZIP. In that folder, open Command Prompt and use a fresh environment. Replace `BOARD` with a trusted SSH alias whose host key you have verified.

```bat
python -m venv .venv
call .venv\Scripts\activate.bat
call "Install TrapCompute.cmd"
python -m trapcompute_client --version
python -m trapcompute_client device --target BOARD
python -m trapcompute_client self-test --target BOARD
```

The live command also needs OpenCV, NumPy and `TRAPCOMPUTE_CAMERA_URL`. Benchmark and endurance checks require a matching local reference set.

## What the tests establish

**Physical throughput on an earlier build.** The Cool Pi 4B engineering build returned 36,433 verified replies in 300 seconds, **121.44 aggregate FPS**. Three concurrent clients sent JPEGs over Ethernet and SSH. The board decoded each input, ran Native-005 INT8 at 640 × 640, postprocessed detections, rendered and encoded a quality-95 JPEG. The client checked the returned metadata and image digest against saved results for a shuffled set of 32 images. The count excludes 18 warm-up and 35 late replies. The run used a temporary performance CPU policy. The installer does not set it. This result measures that workload across clients. It does not predict default throughput, a single camera rate or the speed of the packaged worker.

**Physical compatibility with the release programs.** The Windows client exercised the 4.1.3 programs in isolated package roots on real accelerators. Each board processed 32 reference images four times. Both passed preflight, smoke tests and model provisioning, including rejection of a bad replacement. The client verified detections and repeated output consistency. The Orange Pi missed the short check's 60 FPS target. This short check uses a different workload from the 300-second benchmark. Neither check measures field accuracy. These installs did not exercise a persistent upgrade, package triggers or a reboot.

**Emulation of the final Rockchip binary.** ARM64 QEMU with a simulated RKNN runtime produced byte-identical replies from the earlier and final workers in 14 cases, seven with detections and seven without. Both rejected a 33-frame batch. This checks response compatibility under simulated inputs. It provides no NPU throughput or accuracy measurement.

**Packaging.** Final-R2 updates documentation and licensing. The board programs, Debian control files, Windows installer script and client wheel match the hardware-tested 4.1.3 build byte for byte. The revised archives were compared offline.

## Roll back

Return to the earlier Windows environment and install the saved compatible engine, allowing a downgrade if necessary. Restore the matching model and rerun both board checks. V4.1.2 is A733-only. For Cool Pi, restore the previous compatible Rockchip setup instead. The earlier Zero 3W APT write error and its scope remain documented in the [V4.1.2 guide](../v4.1.2/README.md).
