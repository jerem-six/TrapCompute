# TrapCompute V4.1.3 Dual1

Use one Windows client and one board package for Allwinner A733 and Rockchip RK3588S. The board selects its worker and returns detections and annotated JPEGs over SSH.

**Before installing**, confirm that you already have an authorized copy of the exact compiled model and matching runtime for your board. Neither is bundled. We have no verified public download for either required model. Check the [compatibility table and model digests](https://github.com/jerem-six/TrapCompute/blob/v4.1.3/v4.1.3/README.md) first.

## Downloads

- `trapcompute-engine_4.1.3_arm64.deb` for the board
- `TrapCompute-V4.1.3-Windows-Installer.zip` for the workstation
- `SHA256SUMS`, `README.txt`, `RELEASE_NOTES.md`, `NOTICE.txt` and three licence files for verification, setup and terms

Verify the downloads against the [asset manifest](https://github.com/jerem-six/TrapCompute/blob/v4.1.3/v4.1.3/ASSETS.json). Keep [V4.1.2](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.2) if you need the earlier A733 engine.

## Evidence

- **Physical boards.** Orange Pi 4 Pro and Cool Pi 4B each passed 128/128 reference responses in isolated installs with the shipping program files. The Orange Pi missed the short 60 FPS target. Zero 3W retains the original A733 payloads and was not retested for this release.
- **Earlier Cool Pi 4B engineering build.** Three concurrent clients received 36,433 verified JPEG-to-JPEG responses in 300 seconds over Ethernet and SSH with Native-005 INT8 at 640 × 640 and a temporary performance CPU policy. The 121.44 aggregate FPS result belongs to that build and workload. It is not a speed rating for V4.1.3.
- **Emulated final Rockchip worker.** With a synthetic RKNN runtime under ARM64 QEMU, 14/14 responses matched the earlier worker byte for byte. Both rejected an oversized batch. This comparison did not measure accelerator speed or real-world accuracy.

Final-R2 is a documentation-only revision. The tested RKNN runtime remains 2.3.2. The included SDK licence is from v2.5.0.

## Use and redistribution

Existing MIT permissions remain intact. New Rockchip worker code is proprietary and supplied in compiled form. Lawful recipients may run the unmodified worker with TrapCompute free for noncommercial use. Commercial use or redistribution of those portions requires separate written permission from TrapLab. Share the official release link. See the [redistribution policy](https://github.com/jerem-six/TrapCompute/blob/v4.1.3/REDISTRIBUTION.md) and attached licences before installing.
