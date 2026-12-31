# TrapCompute V4.1.3 Dual1 — preview

**Prepared, not yet available for download.** [V4.1.2](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.2) remains available for Allwinner A733 boards. It does not include the Rockchip worker.

## What changes

Dual1 adds the Cool Pi 4B with Rockchip RK3588S alongside the existing Orange Pi A733 configurations. One Windows client sends JPEGs over SSH. The board selects its worker and returns detections and annotated images over TCV4.

## Before upgrading

You need the exact compiled model for your board, permission to use it and a compatible runtime. Neither the models nor the runtimes are bundled. We have no verified public download for either required model. Check the [compatibility table and model digests](README.md) before planning an upgrade.

The [planned asset manifest](ASSETS.json) lists the prepared ARM64 Debian package, Windows installer, checksums and documentation. It records file identities for a future release. No V4.1.3 binaries are attached to this preview.

## Evidence

- **Physical compatibility.** Orange Pi 4 Pro and Cool Pi 4B each passed 128/128 reference responses in isolated installations of the V4.1.3 programs. The Orange Pi missed the short 60 FPS target. Zero 3W retains the original A733 payloads and was not retested for this version.
- **Earlier hardware benchmark.** A Cool Pi 4B engineering build delivered 36,433 verified JPEG-to-JPEG responses over Ethernet and SSH in 300 seconds, or **121.44 aggregate FPS** across three clients. It used Native-005 INT8 at 640 × 640 and a temporary performance CPU policy. That measurement applies to the earlier build and workload. V4.1.3 has no sustained throughput rating.
- **Final binary in emulation.** Under ARM64 QEMU with a synthetic RKNN runtime, the final Rockchip worker matched the earlier worker byte for byte in 14/14 cases. Both rejected an oversized batch. This comparison measured response compatibility only.

Final-R2 changed documentation and licensing only. The tested RKNN runtime remains 2.3.2. The included SDK licence is from v2.5.0.

## Use and redistribution

Existing MIT permissions remain intact. The new Rockchip-specific portions are proprietary. Lawful recipients may use the unmodified worker as part of TrapCompute for noncommercial purposes at no charge. Commercial use and redistribution of those portions require separate written permission from TrapLab. See the [redistribution policy](../REDISTRIBUTION.md), [package notice](NOTICE.txt) and [worker licence](LICENSE-RK3588S.txt).
