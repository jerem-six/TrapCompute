"""TrapCompute V4 persistent Vision640 adapter."""

import json
import os
from pathlib import Path
import select
import struct
import subprocess
import threading
import time


MAX_FRAMES = 32
MAX_IMAGE = 8 * 1024 * 1024
MAX_BATCH = 32 * 1024 * 1024
MAX_OUTPUT = 16 * 1024 * 1024


def jpeg_dimensions(data):
    """Read JPEG dimensions before handing data to OpenCV."""
    if len(data) < 4 or data[:2] != bytes((255, 216)):
        raise ValueError("Expected JPEG image")

    sof = {
        0xc0, 0xc1, 0xc2, 0xc3,
        0xc5, 0xc6, 0xc7,
        0xc9, 0xca, 0xcb,
        0xcd, 0xce, 0xcf
    }

    i = 2

    while i < len(data):
        if data[i] != 0xff:
            raise ValueError("Invalid JPEG header")

        while i < len(data) and data[i] == 0xff:
            i += 1

        if i >= len(data):
            break

        marker = data[i]
        i += 1

        if marker in (0xda, 0xd9):
            break

        if marker == 0x01 or 0xd0 <= marker <= 0xd7:
            continue

        if i + 2 > len(data):
            break

        size = int.from_bytes(data[i:i+2], "big")

        if size < 2 or i + size > len(data):
            raise ValueError("Invalid JPEG segment")

        if marker in sof:
            if size < 8:
                raise ValueError("Invalid JPEG dimensions")

            height = int.from_bytes(data[i+3:i+5], "big")
            width = int.from_bytes(data[i+5:i+7], "big")

            if not 1 <= width <= 4096:
                raise ValueError("JPEG width exceeds limit")

            if not 1 <= height <= 4096:
                raise ValueError("JPEG height exceeds limit")

            if width * height > 8_000_000:
                raise ValueError("JPEG pixel count exceeds limit")

            return width, height

        i += size

    raise ValueError("JPEG dimensions not found")


class VisionWorker:
    def __init__(self, engine, model, init_a, init_b, log):
        self.command = [
            str(engine), "--worker", str(model),
            str(init_a), str(init_b)
        ]
        self.log = Path(log)
        self.lock = threading.RLock()
        self.process = None

    @staticmethod
    def remaining(deadline):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Vision worker deadline exceeded")
        return remaining

    def read_exact(self, size, deadline):
        fd = self.process.stdout.fileno()
        result = bytearray()

        while len(result) < size:
            ready, _, _ = select.select(
                [fd], [], [], self.remaining(deadline)
            )

            if not ready:
                raise TimeoutError("Vision response timeout")

            chunk = os.read(
                fd, min(size - len(result), 65536)
            )

            if not chunk:
                raise RuntimeError("Vision worker exited")

            result.extend(chunk)

        return bytes(result)

    def write_exact(self, data, deadline):
        fd = self.process.stdin.fileno()
        view = memoryview(data)

        while view:
            _, ready, _ = select.select(
                [], [fd], [], self.remaining(deadline)
            )

            if not ready:
                raise TimeoutError("Vision request timeout")

            try:
                n = os.write(fd, view[:65536])
            except BlockingIOError:
                continue

            if n <= 0:
                raise RuntimeError("Vision request failed")

            view = view[n:]

    def read_u32(self, deadline):
        return struct.unpack(
            "<I", self.read_exact(4, deadline)
        )[0]

    def read_blob(self, deadline):
        n = self.read_u32(deadline)

        if not 0 < n <= MAX_OUTPUT:
            raise RuntimeError("Invalid worker response size")

        return self.read_exact(n, deadline)

    def start(self):
        with self.lock:
            if self.process is not None:
                if self.process.poll() is None:
                    return
                self.close()

            env = dict(os.environ)
            env["LD_LIBRARY_PATH"] = "/usr/lib/sun60iw2-npu"

            with self.log.open("ab") as log:
                self.process = subprocess.Popen(
                    self.command,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=log,
                    env=env,
                    bufsize=0
                )

            try:
                os.set_blocking(
                    self.process.stdin.fileno(), False
                )

                if self.read_exact(
                    4, time.monotonic() + 10
                ) != b"TCV4":
                    raise RuntimeError("Invalid readiness marker")

            except BaseException:
                self.close()
                raise

    def infer(self, images, timeout=30):
        if not 1 <= len(images) <= MAX_FRAMES:
            raise ValueError("Invalid batch count")

        total = 0

        for image in images:
            if not isinstance(image, bytes):
                raise ValueError("Expected JPEG bytes")

            if not 4 <= len(image) <= MAX_IMAGE:
                raise ValueError("Invalid JPEG size")

            if image[:2] != b"\xff\xd8":
                raise ValueError("Expected JPEG image")

            jpeg_dimensions(image)
            total += len(image)

        if total > MAX_BATCH:
            raise ValueError("Batch exceeds size limit")

        with self.lock:
            self.start()
            deadline = time.monotonic() + timeout

            try:
                self.write_exact(
                    struct.pack("<I", len(images)), deadline
                )

                for image in images:
                    self.write_exact(
                        struct.pack("<I", len(image)), deadline
                    )
                    self.write_exact(image, deadline)

                if self.read_u32(deadline) != len(images):
                    raise RuntimeError("Worker count mismatch")

                results = []
                output_bytes = 0

                for i in range(len(images)):
                    meta = json.loads(self.read_blob(deadline))
                    jpeg = self.read_blob(deadline)

                    if meta["index"] != i:
                        raise RuntimeError("Worker index mismatch")

                    if not jpeg.startswith(b"\xff\xd8"):
                        raise RuntimeError("Invalid output JPEG")

                    output_bytes += len(jpeg)

                    if output_bytes > 64 * 1024 * 1024:
                        raise RuntimeError("Batch output too large")

                    results.append((meta, jpeg))

                return results

            except BaseException:
                self.close()
                raise

    def close(self):
        with self.lock:
            p = self.process

            if p is None:
                return

            try:
                if p.poll() is None:
                    try:
                        os.write(p.stdin.fileno(), b"\0" * 4)
                        p.wait(timeout=3)
                    except (OSError, subprocess.TimeoutExpired):
                        p.kill()
                        p.wait()
            finally:
                p.stdin.close()
                p.stdout.close()
                self.process = None
