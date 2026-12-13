"""Check archive integrity and reconcile sanitized historical counts offline."""

from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def require(condition, message):
    if not condition:
        raise SystemExit(f"Verification failed: {message}")


def main():
    manifest = ROOT / "SHA256SUMS"
    hashes = {}
    for line in manifest.read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1)
        path = ROOT / name
        require(path.resolve().is_relative_to(ROOT) and name not in hashes, "manifest path")
        require(sha256(path.read_bytes()).hexdigest() == digest, name)
        hashes[name] = digest
    files = {path.relative_to(ROOT).as_posix() for path in ROOT.rglob("*")
             if path.is_file() and path != manifest
             and not {".git", "__pycache__"}.intersection(path.relative_to(ROOT).parts)}
    require(files == hashes.keys(), "manifest coverage")
    data = json.loads((ROOT / "evidence.json").read_text(encoding="ascii"))
    demo, endurance = data["sdk_demo"], data["endurance"]
    require(sum(demo["records_by_feed"]) == demo["records"] ==
            demo["records_while_running"] == 795, "SDK demo totals")
    require(sum(endurance["records_by_feed"]) == endurance["records"] == 31_202, "endurance totals")
    require(round(endurance["records"] / endurance["seconds"], 3) == 52.003
            and endurance["backend_drops"] == endurance["reconnects"] == 0, "endurance metrics")
    print(f"PASS: {len(files)} files, 795 historical demo records, 52.003 FPS historical endurance.")


if __name__ == "__main__":
    main()
