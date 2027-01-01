# Licensing and redistribution

The [MIT License](LICENSE) covers the original TrapCompute source and documentation in this repository. It leaves upstream models, weights, SDKs, runtime libraries, vendor-derived assets, datasets and media outside the grant. The separate TrapLab-A733 license applies to the material it covers.

## V4.1.3 and V4.1.4

These terms apply to the [V4.1.3](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.3) and [V4.1.4](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.4) releases. The Rockchip worker is byte-identical in both. Two licence files carried into V4.1.4 keep their V4.1.3 titles, and their terms apply to V4.1.4 as well. The V4.1.4 A733 companion worker, launchers and converter script are MIT. [V4.1.2](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.2) remains available under its existing terms.

The [repository MIT licence](LICENSE) and all earlier grants remain in effect. The combined ARM64 package is a mixed-licence distribution. The Debian package contains the compiled Rockchip worker. Its proprietary implementation is excluded from this repository.

| Material | What you can do |
| --- | --- |
| Workstation client and installer, launchers, provisioning scripts, original A733 components, self-tests and TrapCompute documentation | Use, modify, distribute and sell under MIT. Retain the copyright and permission notice in copies or substantial portions. |
| Existing MIT code inside the Rockchip worker | The same MIT rights continue to apply to those portions. |
| New TrapLab portions of `vision-worker-rk3588s` | Lawful recipients may install and run the unmodified worker as part of TrapCompute for noncommercial purposes, including noncommercial education and research. Installation, backup and recovery copies are permitted. |
| Combined Debian package and bundles containing the proprietary worker | The free grant does not permit redistribution, modification, sublicensing, sale or publication of the proprietary portions. Share the official release link for [V4.1.3](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.3) or [V4.1.4](https://github.com/jerem-six/TrapCompute/releases/tag/v4.1.4). Obtain separate written permission before mirroring or repackaging the combined asset. |
| Models, weights, SDKs, drivers and runtimes | Obtain separately under applicable terms. Neither the MIT grant nor the Rockchip worker licence supplies rights to these components. |

Commercial use of the proprietary portions, including business operations and paid client work, requires a separate written licence. Contact [TrapLab](mailto:jeremyrray@gmail.com) for commercial or redistribution permission. The [worker licence](v4.1.3/LICENSE-RK3588S.txt) defines its scope, warranty limits and the 30-day remedy period after written notice of material breach. Termination of the free grant leaves existing MIT permissions and separate agreements intact.

See the [package licence](v4.1.3/LICENSE.txt), [notice](v4.1.3/NOTICE.txt) and [Rockchip RKNN SDK licence](v4.1.3/LICENSE-ROCKCHIP-RKNN.txt). The SDK licence accompanies the notices for Rockchip software. It does not relicense TrapCompute code. Rockchip does not endorse this project.

## Historical releases

The original SDK release contains original Python source, documentation, checksum files and sanitized numeric aggregates. Source and media provenance remains in the private frozen evidence. Use the synthetic test-pattern recipe for public demos.

The Afterburner 640 source in `afterburner-640/src/` is original TrapCompute code covered by the MIT License. The v0.2 evidence package contains that source, board-built binaries of it, run logs, reference detection TSVs and checksums. It leaves out the compiled YOLOv5 `.nb` models and the 88 input fixtures. The fixtures are preprocessed frames from third-party images whose terms don't permit redistribution here. The models are YOLOv5 derivatives compiled for the VIPLite NPU. Only the fixture SHA-256 manifest is published. The v0.3 Half Million package follows the same rules. Its board telemetry is reduced to privacy-reviewed fields, and the unredacted log stays private.

The Mission III board adapter, appliance, V35 model and VIPLite runtime are external prerequisites. Acquire and use the exact components through authorized channels and preserve applicable upstream notices. FFmpeg, GStreamer and any relay remain external and subject to their own terms. [FFmpeg licensing](https://ffmpeg.org/legal.html) · [GStreamer licensing](https://gstreamer.freedesktop.org/documentation/frequently-asked-questions/licensing.html)

## V4.1 streaming edition

The `v4.1/` directory contains original TrapCompute source, setup notes and operator-reported aggregate results. It does not include the compiled `.nb` model, initialization tensors, JPEG corpus, reference dataset, vendor libraries/headers, device-tree binaries, private network configuration, camera recordings or original logs. Obtain prerequisites via authorized channels and preserve all applicable upstream notices. Keep private input and output data outside the repository.

## V4.1.2 public installers

The public external-model edition (`4.1.2+external1` Debian engine and `4.1.2` workstation client) is designed to distribute TrapCompute-owned software and its locally generated synthetic initialization/smoke-test data only. It does not bundle a compiled Vision640-S `.nb` model, upstream weights, vendor runtime libraries or headers, private fixture/reference data, camera recordings or credentials. The native workers are built from the TrapCompute engine source and use separately installed compatible runtimes. The public package builder generates the synthetic data; no third-party corpus is copied into the package.

Users must obtain the compatible model and runtime through authorized channels, comply with their respective terms, and provision the model locally using `trapcompute-model install`. The expected model SHA-256 identifies the tested artifact; it does not grant distribution rights. The private bundled-model laboratory package is not a public release asset. No change is made to any upstream license or to existing exclusions. If separate permission for a specific model or runtime is established, document its provenance, applicable license and required notices before including it in a public package.

See [V4.1.2 packaging and qualification status](v4.1.2/README.md).
