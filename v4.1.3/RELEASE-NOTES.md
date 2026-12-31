# TrapCompute V4.1.3 Dual1

**Download:** [Board engine, ARM64 .deb](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.3/trapcompute-engine_4.1.3_arm64.deb) · [Windows installer](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.3/TrapCompute-V4.1.3-Windows-Installer.zip) · [Checksums](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.3/SHA256SUMS) · [All release files](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.3)

**Models are not included, and this is not a ready-to-run install.** You need the exact compiled model for your board and permission to use it. No verified public download for either model exists. Without that file, inference will not run.

[V4.1.2](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.2) remains available for Allwinner A733 boards. It does not include the Rockchip worker.

## What changes

Dual1 adds the Cool Pi 4B with Rockchip RK3588S alongside the existing Orange Pi A733 configurations. One Windows client sends JPEGs over SSH. The board selects its worker and returns detections and annotated images over TCV4.

## Before installing

You need the exact compiled model for your board, permission to use it and a compatible runtime. Neither the models nor the runtimes are bundled. We have no verified public download for either required model. Check the [compatibility table and model digests](README.md) before installing.

The [asset manifest](ASSETS.json) lists the size and SHA-256 of all nine release files.

## Evidence

- **Physical compatibility.** Orange Pi 4 Pro and Cool Pi 4B each passed 128/128 reference responses in isolated installations of the V4.1.3 programs. The Orange Pi missed the short 60 FPS target. Zero 3W retains the original A733 payloads and was not retested for this version.
- **Earlier hardware benchmark.** A Cool Pi 4B engineering build delivered 36,433 verified JPEG-to-JPEG responses over Ethernet and SSH in 300 seconds, or **121.44 aggregate FPS** across three clients. It used Native-005 INT8 at 640 × 640 and a temporary performance CPU policy. That measurement applies to the earlier build and workload. V4.1.3 has no sustained throughput rating.
- **Final binary in emulation.** Under ARM64 QEMU with a synthetic RKNN runtime, the final Rockchip worker matched the earlier worker byte for byte in 14/14 cases. Both rejected an oversized batch. This comparison measured response compatibility only.

Final-R2 changed documentation and licensing only. The tested RKNN runtime remains 2.3.2. The included SDK licence is from v2.5.0.

## Use and redistribution

Existing MIT permissions remain intact. The new Rockchip-specific portions are proprietary. Lawful recipients may use the unmodified worker as part of TrapCompute for noncommercial purposes at no charge. Commercial use and redistribution of those portions require separate written permission from TrapLab. See the [redistribution policy](../REDISTRIBUTION.md), [package notice](NOTICE.txt) and [worker licence](LICENSE-RK3588S.txt).
