import os
import cv2
import subprocess
import threading
import struct
import json
import time
import queue

URL = os.environ["TRAPCOMPUTE_CAMERA_URL"]
WIDTH = 1280
HEIGHT = 720
BATCH = 2

remote = os.environ["TRAPCOMPUTE_REMOTE_COMMAND"]
target = os.environ["TRAPCOMPUTE_SSH_TARGET"]
if not target or target.startswith("-"):
    raise ValueError("Expected an SSH destination, not an option")

p = subprocess.Popen(
    ["ssh", "-T", "-o", "Compression=no",
     target, remote],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    bufsize=0
)

stop = threading.Event()
frames = queue.Queue(maxsize=4)
stats = {"captured": 0, "dropped": 0}
errors = []

def read_exact(n):
    data = bytearray()
    while len(data) < n:
        chunk = p.stdout.read(n-len(data))
        if not chunk:
            raise RuntimeError("Worker disconnected")
        data.extend(chunk)
    return bytes(data)

def write_exact(data):
    view = memoryview(data)
    while view:
        n = p.stdin.write(view)
        if not n:
            raise RuntimeError("Worker write failed")
        view = view[n:]

def read_u32():
    return struct.unpack("<I", read_exact(4))[0]

def read_blob():
    n = read_u32()
    if not 0 < n <= 16*1024*1024:
        raise RuntimeError("Invalid worker response")
    return read_exact(n)

def capture():
    cap = cv2.VideoCapture(URL, cv2.CAP_FFMPEG)

    try:
        if not cap.isOpened():
            raise RuntimeError("Camera connection failed")

        while not stop.is_set():
            ok, frame = cap.read()
            stamp = time.monotonic()

            if not ok:
                raise RuntimeError("Camera disconnected")

            frame = cv2.resize(
                frame, (WIDTH, HEIGHT),
                interpolation=cv2.INTER_AREA
            )

            ok, jpeg = cv2.imencode(
                ".jpg", frame,
                [cv2.IMWRITE_JPEG_QUALITY, 95]
            )

            if not ok:
                continue

            stats["captured"] += 1
            item = (stamp, jpeg.tobytes())

            if frames.full():
                try:
                    frames.get_nowait()
                    stats["dropped"] += 1
                except queue.Empty:
                    pass

            frames.put_nowait(item)

    except Exception as e:
        errors.append(e)
        stop.set()

    finally:
        cap.release()

def send_batch(batch):
    write_exact(struct.pack("<I", len(batch)))

    for _, jpeg in batch:
        write_exact(struct.pack("<I", len(jpeg)))
        write_exact(jpeg)

def get_frame():
    while not stop.is_set():
        try:
            return frames.get(timeout=0.5)
        except queue.Empty:
            continue

    raise RuntimeError("Capture stopped")

import numpy as np
from pathlib import Path
from datetime import datetime

event_dir = (
    Path(os.environ.get("TRAPCOMPUTE_EVENT_DIR", str(Path.home() / "TrapCompute-Live" / "events"))).expanduser() /
    datetime.now().strftime("%Y%m%d-%H%M%S")
)
event_dir.mkdir(parents=True, exist_ok=True)

last_event = 0.0
event_count = 0

print("Detection evidence:", event_dir)


processed = 0
start = None
clean = False
capture_thread = None

try:
    timer = threading.Timer(30, p.kill)
    timer.daemon = True
    timer.start()

    try:
        assert read_exact(4) == b"TCV4"
    finally:
        timer.cancel()

    print("TrapCompute NPU READY")

    capture_thread = threading.Thread(
        target=capture, daemon=True
    )
    capture_thread.start()

    cv2.namedWindow(
        "TrapCompute LIVE - Camera",
        cv2.WINDOW_NORMAL
    )

    cv2.resizeWindow(
        "TrapCompute LIVE - Camera", 1280, 720
    )

    start = time.monotonic()

    while not stop.is_set():
        batch = [get_frame() for _ in range(BATCH)]
        send_errors = []

        def sender():
            try:
                send_batch(batch)
            except Exception as e:
                send_errors.append(e)

        timer = threading.Timer(15, p.kill)
        timer.daemon = True
        timer.start()

        try:
            tx = threading.Thread(
                target=sender, daemon=True
            )
            tx.start()

            assert read_u32() == len(batch)

            for i in range(len(batch)):
                meta = json.loads(read_blob())
                jpeg = read_blob()

                assert meta["index"] == i

                image = cv2.imdecode(
                    np.frombuffer(jpeg, dtype=np.uint8),
                    cv2.IMREAD_COLOR
                )

                if image is None:
                    raise RuntimeError("Invalid returned JPEG")

                processed += 1
                elapsed = time.monotonic() - start
                fps = processed / max(elapsed, 0.001)

                latency = (
                    time.monotonic() - batch[i][0]
                ) * 1000

                count = len(meta["detections"])

                now = time.monotonic()

                if count > 0 and now - last_event >= 1.0:
                    last_event = now
                    event_count += 1

                    stamp = datetime.now().strftime(
                        "%Y%m%d-%H%M%S-%f"
                    )

                    name = f"event-{event_count:05d}-{stamp}"

                    (event_dir / (name + ".jpg")).write_bytes(jpeg)

                    event = {
                        "timestamp": datetime.now().isoformat(),
                        "image": name + ".jpg",
                        "latency_ms": round(latency, 2),
                        "detections": meta["detections"]
                    }

                    with (event_dir / "detections.jsonl").open(
                        "a", encoding="utf-8"
                    ) as log:
                        log.write(json.dumps(event) + "\n")

                    print(
                        f"EVENT {event_count}: "
                        f"{count} objects | {latency:.0f} ms"
                    )


                label = (
                    f"TrapCompute LIVE | {fps:.1f} FPS | "
                    f"{latency:.0f} ms"
                )

                detail = (
                    f"Objects: {count} | "
                    f"Dropped: {stats['dropped']}"
                )

                cv2.rectangle(
                    image, (0, 0), (WIDTH, 76),
                    (20, 20, 20), -1
                )

                cv2.putText(
                    image, label, (15, 28),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.75, (0, 255, 0), 2
                )

                cv2.putText(
                    image, detail, (15, 60),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65, (255, 255, 255), 1
                )

                cv2.imshow(
                    "TrapCompute LIVE - Camera", image
                )

                if cv2.waitKey(1) & 0xff == ord("q"):
                    stop.set()

            tx.join(timeout=3)

            if tx.is_alive() or send_errors:
                raise RuntimeError("Worker sender failed")

        finally:
            timer.cancel()

        if errors:
            raise errors[0]

    if errors:
        raise errors[0]

    write_exact(struct.pack("<I", 0))
    p.stdin.close()
    clean = p.wait(timeout=5) == 0

except KeyboardInterrupt:
    pass

finally:
    stop.set()

    if p.poll() is None:
        p.kill()
        p.wait()

    if capture_thread:
        capture_thread.join(timeout=3)

    cv2.destroyAllWindows()

    print("Captured:", stats["captured"])
    print("Processed:", processed)
    print("Dropped:", stats["dropped"])

    if start:
        elapsed = time.monotonic() - start
        print(f"Average FPS: {processed/elapsed:.2f}")

    print("Clean worker shutdown:", clean)
