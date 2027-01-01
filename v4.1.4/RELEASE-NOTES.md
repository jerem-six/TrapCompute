# TrapCompute 4.1.4 release notes

**Download:** [Board engine, ARM64 .deb](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.4/trapcompute-engine_4.1.4_arm64.deb) · [Windows installer, unchanged from 4.1.3](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.4/TrapCompute-V4.1.3-Windows-Installer.zip) · [Checksums](https://github.com/jerem-six/TrapCompute/releases/download/v4.1.4/SHA256SUMS) · [All release files](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.4)

Use the [model guide](README.md) to obtain and install a model. The package contains no models. A733 users can download Radxa's ready-made model or convert the public example for faster inference. The ready-made file's exact SHA-256 selects a companion worker. The existing A733 workers handle the original model and compatible custom conversions. The RK3588S worker and the 4.1.3 Windows client are unchanged.

## A733 changes since 4.1.3

- Only one worker, check, self-test or model installation can run at a time. Stop the active session before starting the next operation.
- Install a custom model with `sudo trapcompute-model install --custom FILE` before using it. This also applies when the client passes an explicit model path. The file must match the active custom selection. An incompatible layout fails without trying another engine.
- The launcher no longer passes extra commands through to the engine. Use `--worker`, `--check` or `--self-test` as documented.

## Windows client

The default worker command uses the board's selection. The client's benchmark and endurance checks compare detections against reference files. Use reference files made for the chosen model and the same input images. A different model can produce different detections even when the connection and inference work correctly.

## Test coverage

- Install, upgrade from 4.1.3, rollback, model selection and rejection of bad files passed on Orange Pi 4 Pro, Orange Pi Zero 3W and Cool Pi 4B, using isolated package roots on the real hardware.
- A normal `sudo` installation and the 4.1.3 Windows client were tested with the final package on the Zero 3W only.
- After a lost network connection, an A733 worker can keep the engine busy. It was still busy after 30 seconds in our test. The guide has [recovery steps](README.md#recover-an-a733-session-after-a-lost-connection).
- The full 2.9 GB vendor conversion tool download was not tested. Conversion used an installed copy of the same version.
- Speed figures in the guide are short runs, not sustained ratings. Detection agreement compares models with each other. It does not measure accuracy.

## Use and redistribution

Existing MIT permissions remain intact. The Rockchip-specific portions of the RK3588S worker are proprietary and free for noncommercial use. Commercial use and redistribution of those portions require separate written permission from TrapLab. See the [redistribution policy](../REDISTRIBUTION.md), [package notice](NOTICE.txt) and [worker licence](LICENSE-RK3588S.txt).
