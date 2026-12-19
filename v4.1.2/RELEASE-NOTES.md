# TrapCompute V4.1.2 — two-board installer

One ARM64 engine package with board-specific native workers for Orange Pi 4 Pro and Orange Pi Zero 3W, plus Windows/Python workstation client.

## Assets

- `trapcompute-engine_4.1.2+external1_arm64.deb` — public engine, no compiled model or vendor runtime.
- `TrapCompute-V4.1.2-Windows-Installer.zip` — offline Windows client installer (contains the wheel).
- `SHA256SUMS` — release-asset integrity checks.

## Qualification

The identical public Debian package was installed on both boards. Both passed model checksum, compatibility preflight and TCV4 synthetic JPEG inference/render smoke tests after separately provisioning the authorized Vision640-S model. On Zero 3W an APT write error occurred after package setup; installed-state and dpkg audit checks were clean, and provisioning/inference subsequently passed. The cause remains unresolved. The Python client was tested on both boards previously; the CMD wrapper has not been separately exercised.

## Installation

1. Establish a compatible vendor VIPLite NPU runtime and OpenCV 4.10 libraries on the board.
2. Obtain an authorized copy of the exact compiled model separately.
3. Install the Debian package and use `sudo trapcompute-model install /path/to/authorized/TrapLab-Vision640-S-A733.nb`.
4. Run `trapcompute-worker --self-test`.
5. Extract the Windows installer ZIP, run the CMD installer (or install the included wheel using pip), then run `python -m trapcompute_client self-test --target USER@BOARD`.

The package does not configure clocks, firmware, drivers or networking. Prior 60+ FPS results were measured under experimental clock configurations and are not an installation-default performance guarantee.

See the [installation guide](https://github.com/jerem-six/TrapCompute/tree/main/v4.1.2) and [redistribution policy](https://github.com/jerem-six/TrapCompute/blob/main/REDISTRIBUTION.md).
