"""Concurrent input/output adapter for Vision640."""

import json
import struct
import threading
import time

from vision_adapter import (
    VisionWorker, jpeg_dimensions,
    MAX_FRAMES, MAX_IMAGE, MAX_BATCH
)


class StreamingVisionWorker(VisionWorker):

    def infer(self, images, timeout=30):
        if not 1 <= len(images) <= MAX_FRAMES:
            raise ValueError("Invalid batch count")

        total = 0

        for image in images:
            if not isinstance(image, bytes):
                raise ValueError("Expected JPEG bytes")

            if not 4 <= len(image) <= MAX_IMAGE:
                raise ValueError("Invalid JPEG size")

            jpeg_dimensions(image)
            total += len(image)

        if total > MAX_BATCH:
            raise ValueError("Batch exceeds size limit")

        with self.lock:
            self.start()

            deadline = time.monotonic() + timeout
            errors = []

            def sender():
                try:
                    self.write_exact(
                        struct.pack("<I", len(images)),
                        deadline
                    )

                    for image in images:
                        self.write_exact(
                            struct.pack("<I", len(image)),
                            deadline
                        )
                        self.write_exact(image, deadline)

                except BaseException as e:
                    errors.append(e)

            thread = threading.Thread(
                target=sender, daemon=True
            )

            thread.start()

            try:
                if self.read_u32(deadline) != len(images):
                    raise RuntimeError("Worker count mismatch")

                results = []
                output_bytes = 0

                for i in range(len(images)):
                    meta = json.loads(
                        self.read_blob(deadline)
                    )
                    jpeg = self.read_blob(deadline)

                    if meta["index"] != i:
                        raise RuntimeError("Worker index mismatch")

                    if not jpeg.startswith(bytes((255,216))):
                        raise RuntimeError("Invalid output JPEG")

                    output_bytes += len(jpeg)

                    if output_bytes > 64*1024*1024:
                        raise RuntimeError("Batch output too large")

                    results.append((meta, jpeg))

                thread.join(self.remaining(deadline))

                if thread.is_alive():
                    raise TimeoutError("Sender did not finish")

                if errors:
                    raise RuntimeError("Sender failed") from errors[0]

                return results

            except BaseException:
                if self.process.poll() is None:
                    self.process.kill()
                    self.process.wait()

                thread.join()
                self.close()
                raise
