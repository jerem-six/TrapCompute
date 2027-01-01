#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 TrapLab
"""Convert the official v6.0 YOLOv5s ONNX using Rockchip's public YOLOv5 defaults."""
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path


def require(condition, reason):
    if not condition:
        raise SystemExit(reason)


def main():
    require(version("rknn-toolkit2") == "2.3.2", "Use RKNN Toolkit2 2.3.2")
    model = Path("yolov5s.onnx")
    dataset = Path("coco_subset_20.txt")
    output = Path("public.rknn")
    require(not output.exists(), "Use a clean directory")
    require(sha256(model.read_bytes()).hexdigest() ==
            "29ba6145013ea8a7fd2500e8ddfe7645aafe93a6c19e359131162b167e880ecf",
            "Wrong Ultralytics v6.0 model")
    require(sha256(dataset.read_bytes()).hexdigest() ==
            "291aae7a22566fd2efd902ebb668e3077ac9e23d3c00dd5fb416714ed9cbc0db",
            "Wrong public COCO subset list")
    for line in dataset.read_text().splitlines():
        require(Path(line).is_file(), "Missing " + line)

    from rknn.api import RKNN
    r = RKNN(verbose=False)
    try:
        require(r.config(mean_values=[[0, 0, 0]], std_values=[[255, 255, 255]],
                         target_platform="rk3588") == 0, "Configuration failed")
        require(r.load_onnx(model=str(model), inputs=["images"],
                            input_size_list=[[1, 3, 640, 640]],
                            outputs=["349", "497", "645"]) == 0, "ONNX import failed")
        require(r.build(do_quantization=True, dataset=str(dataset)) == 0, "Build failed")
        require(r.export_rknn(str(output)) == 0 and output.stat().st_size > 0,
                "RKNN export failed")
    finally:
        r.release()
    print(output, sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
