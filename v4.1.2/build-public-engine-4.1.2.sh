#!/bin/bash
set -euo pipefail
umask 022
E="${1:-$HOME/trapcompute/releases/v4.1.2}"
E="$(realpath "$E")"
S="$E/staging"
P="$(mktemp -d "$E/package.XXXXXX")"
chmod 0755 "$P"
trap 'rm -rf -- "$P"' EXIT
OUT="$E/trapcompute-engine_4.1.2+external1_arm64.deb"
if [ "$(dpkg --print-architecture)" != arm64 ]; then
    echo "Build on an arm64 board." >&2; exit 1
fi
(cd "$S"; sha256sum -c <<'HASHES'
991e3d722470faa4a35300ff19d34e902f7876e2160fbe7defd966439d0498be  worker-trapi4
c4463fbbdc6b08a29d6f17a94331e04b6543f7b6fb9ddb024af9516cc987e591  worker-zero3w
HASHES
)
install -d "$P/DEBIAN" "$P/usr/bin" "$P/usr/lib/trapcompute" "$P/usr/share/trapcompute"
cat > "$P/DEBIAN/control" <<'CONTROL'
Package: trapcompute-engine
Version: 4.1.2+external1
Architecture: arm64
Maintainer: TrapLab
Section: utils
Priority: optional
Depends: libc6 (>= 2.41), libstdc++6, python3
Description: TrapCompute A733 streaming vision engine
 Includes board-specific native workers, synthetic initialization data
 and a local compatibility smoke test. Compiled model supplied separately.
 Requires an existing compatible
 VIPLite NPU driver/runtime and OpenCV 4.10 shared libraries.
CONTROL
# Preserve the installed legacy native binary pathname on the 4 Pro.
install -m 0755 "$S/worker-trapi4" "$P/usr/lib/trapcompute/vision-worker-stream"
install -m 0755 "$S/worker-zero3w" "$P/usr/lib/trapcompute/vision-worker-zero3w"
python3 - "$P/usr/share/trapcompute" <<'PY'
import base64, pathlib, sys
p=pathlib.Path(sys.argv[1])
n=640*640*3
(p/"init-a.bin").write_bytes(bytes(n))
(p/"init-b.bin").write_bytes(bytes([114])*n)
# Original synthetic 64x64 neutral-gray JPEG; no real camera or corpus data.
(p/"smoke.jpg").write_bytes(base64.b64decode("/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAUDBAQEAwUEBAQFBQUGBwwIBwcHBw8LCwkMEQ8SEhEPERETFhwXExQaFRERGCEYGh0dHx8fExciJCIeJBweHx7/2wBDAQUFBQcGBw4ICA4eFBEUHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh7/wAARCABAAEADASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAX/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFAEBAAAAAAAAAAAAAAAAAAAAAP/EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAMAwEAAhEDEQA/AJIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/2Q==",validate=True))
PY
(cd "$P/usr/share/trapcompute"; sha256sum init-a.bin init-b.bin smoke.jpg > SHA256SUMS)
cat > "$P/usr/bin/trapcompute-worker" <<'SH'
#!/bin/sh
set -eu
data=/usr/share/trapcompute
model_path="/var/lib/trapcompute/models/TrapLab-Vision640-S-A733.nb"
model_hash=7eb5013c482fd28047a34de2ba1c9b1f639fbcafc079f5ae5867b338c9c5d6ac
check_model() {
    if [ ! -r "$model_path" ]; then
        echo "Authorized model required: sudo trapcompute-model install /path/to/TrapLab-Vision640-S-A733.nb" >&2
        return 1
    fi
    printf "%s  %s\n" "$model_hash" "$model_path" | sha256sum -c - >&2
}
board=$(tr -d '\000' < /proc/device-tree/model 2>/dev/null || :)
case "$board" in
    "Orange Pi 4 Pro")
        engine=/usr/lib/trapcompute/vision-worker-stream
        vip=/usr/lib/sun60iw2-npu
        ;;
    "sun60iw2"|"Orange Pi Zero 3W"|"OrangePi Zero 3W")
        # The generic sun60iw2 model string is used by our tested Zero 3W image.
        engine=/usr/lib/trapcompute/vision-worker-zero3w
        vip=/opt/yolov5/lib
        ;;
    *)
        printf 'Unsupported/unqualified board model: %s\n' "$board" >&2
        exit 2
        ;;
esac
if [ "$(uname -m)" != aarch64 ]; then
    echo 'TrapCompute requires aarch64.' >&2; exit 2
fi
if [ ! -r "$vip/libNBGlinker.so" ] || [ ! -r "$vip/libVIPhal.so" ]; then
    printf 'VIPLite runtime missing: %s (install your compatible vendor runtime first).\n' "$vip" >&2
    exit 2
fi
export LD_LIBRARY_PATH="$vip${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
check() {
    printf 'Board: %s\nEngine: %s\nVIPLite: %s\n' "$board" "$engine" "$vip"
    if ! dependencies=$(ldd "$engine" 2>&1); then
        printf '%s\n' "$dependencies" >&2; return 1
    fi
    if printf '%s\n' "$dependencies" | grep -E 'not found|version .* not found' >&2; then
        echo 'Install the compatible OpenCV/vendor runtime dependencies.' >&2
        return 1
    fi
    (cd "$data"; sha256sum -c SHA256SUMS)
    check_model
    echo 'TrapCompute compatibility preflight PASS'
}
case "${1:-}" in
    --check)
        [ "$#" -eq 1 ] || exit 2
        check
        ;;
    --self-test)
        [ "$#" -eq 1 ] || exit 2
        check
        exec python3 /usr/lib/trapcompute/self-test.py
        ;;
    --worker)
        if [ "$#" -eq 1 ]; then
            check_model
            exec "$engine" --worker "$model_path" "$data/init-a.bin" "$data/init-b.bin"
        fi
        exec "$engine" "$@"
        ;;
    '')
        echo 'Usage: trapcompute-worker --check | --self-test | --worker'
        ;;
    *)
        exec "$engine" "$@"
        ;;
esac
SH
chmod 0755 "$P/usr/bin/trapcompute-worker"
cat > "$P/usr/bin/trapcompute-model" <<'SH'
#!/bin/sh
set -eu
if [ "$#" -ne 2 ] || [ "$1" != install ]; then
    echo "Usage: sudo trapcompute-model install /path/to/authorized-model.nb" >&2
    exit 2
fi
[ "$(id -u)" = 0 ] || { echo "Use sudo." >&2; exit 2; }
[ -f "$2" ] || { echo "Model file not found." >&2; exit 2; }
dir=/var/lib/trapcompute/models
hash=7eb5013c482fd28047a34de2ba1c9b1f639fbcafc079f5ae5867b338c9c5d6ac
install -d -m 0755 "$dir"
tmp=$(mktemp "$dir/.model.XXXXXX")
trap 'rm -f -- "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
install -m 0644 -- "$2" "$tmp"
printf '%s  %s\n' "$hash" "$tmp" | sha256sum -c -
mv -fT -- "$tmp" "$dir/TrapLab-Vision640-S-A733.nb"
echo "Authorized model provisioned."
SH
chmod 0755 "$P/usr/bin/trapcompute-model"
sh -n "$P/usr/bin/trapcompute-model"

cat > "$P/usr/lib/trapcompute/self-test.py" <<'PY'
"""Exercise the production TCV4 wire protocol using one synthetic JPEG."""
import io
import json
import pathlib
import struct
import subprocess
import sys

def u32(v):
    return struct.pack("<I", v)

def main():
    jpeg = pathlib.Path("/usr/share/trapcompute/smoke.jpg").read_bytes()
    request = u32(1) + u32(len(jpeg)) + jpeg + u32(0)
    result = subprocess.run(
        ["/usr/bin/trapcompute-worker", "--worker"],
        input=request, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=30, check=False
    )
    if result.returncode:
        sys.stderr.write(result.stderr.decode(errors="replace"))
        raise RuntimeError(f"Worker exited {result.returncode}")
    stream = io.BytesIO(result.stdout)
    def exact(n):
        b = stream.read(n)
        if len(b) != n:
            raise RuntimeError("Truncated worker response")
        return b
    def read_u32():
        return struct.unpack("<I", exact(4))[0]
    def blob():
        length = read_u32()
        if not 0 < length <= 16 * 1024 * 1024:
            raise RuntimeError("Invalid response blob length")
        return exact(length)
    if exact(4) != b"TCV4" or read_u32() != 1:
        raise RuntimeError("Invalid worker handshake or response count")
    meta = json.loads(blob())
    rendered = blob()
    if (meta.get("index"), meta.get("width"), meta.get("height")) != (0, 64, 64):
        raise RuntimeError("Unexpected response metadata")
    if not isinstance(meta.get("detections"), list):
        raise RuntimeError("Missing detection list")
    if not rendered.startswith(b"\xff\xd8") or not rendered.endswith(b"\xff\xd9"):
        raise RuntimeError("Invalid rendered JPEG")
    if stream.read(1):
        raise RuntimeError("Unexpected trailing data")
    print("TCV4 JPEG inference and render smoke test PASS")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"SELF-TEST FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
PY
chmod 0644 "$P/usr/lib/trapcompute/self-test.py"
sh -n "$P/usr/bin/trapcompute-worker"
python3 - "$P/usr/lib/trapcompute/self-test.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); compile(p.read_text(), str(p), "exec")
PY
dpkg-deb --root-owner-group --build "$P" "$OUT.tmp"
dpkg-deb --info "$OUT.tmp"
dpkg-deb --contents "$OUT.tmp"
if dpkg-deb --fsys-tarfile "$OUT.tmp" | tar -tf - | grep -Ei '\.nb$|\.so(\.|$)'; then
    rm -f "$OUT.tmp"
    echo "Unexpected model or shared library in public package" >&2
    exit 1
fi
mv -- "$OUT.tmp" "$OUT"
sha256sum "$OUT" | tee "$OUT.sha256"
echo "V4.1.2 PUBLIC PACKAGE BUILT — NOT INSTALLED"
