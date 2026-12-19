import os
import subprocess
import threading
import struct
import json
import time
from decimal import Decimal
from pathlib import Path

root = Path(os.environ["TRAPCOMPUTE_DATA_DIR"]).expanduser()
paths = sorted((root / "fixtures").glob("*.jpg"))
assert len(paths) == 32

images = [p.read_bytes() for p in paths]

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

def read_exact(n):
    data = bytearray()
    while len(data) < n:
        chunk = p.stdout.read(n-len(data))
        if not chunk:
            raise RuntimeError("Unexpected worker EOF")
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
    assert 0 < n <= 16*1024*1024
    return read_exact(n)

def send_batch():
    write_exact(struct.pack("<I", len(images)))
    for image in images:
        write_exact(struct.pack("<I", len(image)))
        write_exact(image)

def normalize(objects):
    keys = ("class", "confidence", "x", "y", "w", "h")
    return sorted(tuple(Decimal(str(o[k])) for k in keys)
                  for o in objects)

def reference(path):
    lines = path.read_text().strip().splitlines()
    return sorted(tuple(Decimal(v) for v in line.split())
                  for line in lines[1:] if line.strip())

watchdog = threading.Timer(420, p.kill)
watchdog.daemon = True
watchdog.start()

try:
    assert read_exact(4) == b"TCV4"
    print("Remote resident worker READY")

    baseline = None
    rates = []

    endurance_start = time.perf_counter()
    batch = 0
    while time.perf_counter() - endurance_start < 300:
        errors = []

        def sender():
            try:
                send_batch()
            except BaseException as e:
                errors.append(e)

        t0 = time.perf_counter()
        thread = threading.Thread(target=sender, daemon=True)
        thread.start()

        assert read_u32() == len(images)
        results = []

        for i in range(len(images)):
            meta = read_blob()
            jpeg = read_blob()
            results.append((meta, jpeg))

        thread.join(timeout=10)
        assert not thread.is_alive()
        assert not errors

        elapsed = time.perf_counter() - t0

        for i, (meta, jpeg) in enumerate(results):
            obj = json.loads(meta, parse_float=Decimal)
            assert obj["index"] == i
            assert jpeg.startswith(b"\xff\xd8")
            assert jpeg.endswith(b"\xff\xd9")

            ref = root / "reference" / (
                paths[i].stem + "-detections.tsv"
            )

            assert normalize(obj["detections"]) == reference(ref), ref

        if baseline is None:
            baseline = results
        else:
            assert results == baseline

        fps = len(images)/elapsed
        rates.append(fps)
        batch += 1

        print(
            f"Batch {batch}: {fps:.3f} FPS | "
            f"{elapsed*1000:.2f} ms | EXACT PASS"
        )

    assert len(rates) > 1
    mean = 32 * len(rates[1:]) / sum(32/r for r in rates[1:])
    print(f'Elapsed: {time.perf_counter()-endurance_start:.2f} s')
    print(f'Warm minimum: {min(rates[1:]):.3f} FPS')

    print(f"Warm mean: {mean:.3f} FPS")
    print(f"{len(rates)*32}/{len(rates)*32} network frames passed")
    print("60 FPS TARGET:", "PASS" if mean >= 60 else "NOT MET")

    write_exact(struct.pack("<I", 0))
    p.stdin.close()
    assert p.wait(timeout=5) == 0

finally:
    watchdog.cancel()
    if p.poll() is None:
        p.kill()
        p.wait()
