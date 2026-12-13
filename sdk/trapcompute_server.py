#!/usr/bin/env python3
"""TrapI4 API for the verified native V35 RTSP workload."""

import argparse
from collections import OrderedDict
import fcntl
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import re
import signal
from socketserver import ThreadingUnixStreamServer
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4


WORKLOAD = "v35.rtsp.h264"
PROFILE = "j6-four"
MAX_SECONDS = 120
MAX_RECORDS = 10_000


class Jobs:
    def __init__(self, adapter, runtime):
        self.adapter = adapter
        self.runtime = runtime
        self.lock = threading.Lock()
        self.active = None
        self.recent = OrderedDict()
        self.closing = threading.Event()
        self.worker = None

    def submit(self, request):
        if not isinstance(request, dict) or set(request) != {"workload", "profile", "seconds"}:
            return 400, {"error": "expected workload, profile and seconds"}
        seconds = request["seconds"]
        if request["workload"] != WORKLOAD or request["profile"] != PROFILE:
            return 422, {"error": "unsupported workload or source profile"}
        if type(seconds) is not int or not 10 <= seconds <= MAX_SECONDS:
            return 422, {"error": f"seconds must be an integer from 10 to {MAX_SECONDS}"}
        with self.lock:
            if self.active is not None or self.closing.is_set():
                return 409, {"error": "NPU job slot unavailable", "active_job": self.active}
            # The SDK owns one slot. Also refuse to start over an existing appliance.
            if self.external_appliance():
                return 409, {"error": "external V35 appliance is running"}
            job_id = uuid4().hex
            job = {"id": job_id, "state": "starting", "seconds": seconds,
                   "records_by_feed": [0] * 4, "error": None, "summary": None}
            self.recent[job_id] = (job, [])
            if len(self.recent) > 4:
                self.recent.popitem(last=False)
            self.active = job_id
            self.worker = threading.Thread(target=self.run, args=(job, self.recent[job_id][1]))
            self.worker.start()
            return 202, {"id": job_id}

    @staticmethod
    def external_appliance():
        # Linux comm is truncated to 15 bytes. Race-safe across exiting processes.
        for path in Path("/proc").glob("[0-9]*/comm"):
            try:
                value = path.read_text().strip()
            except OSError:
                continue
            if value == "video-appliance":
                return True
        return False

    def run(self, job, results):
        error = None
        summary = None
        try:
            with TemporaryDirectory(prefix="trapcompute-") as tmp:
                output = Path(tmp) / "run"
                command = [
                    sys.executable, str(self.adapter / "rtsp-four-live.py"),
                    *(str(self.adapter / f"feed-{i}.json") for i in range(1, 5)),
                    "--runtime", str(self.runtime), "--output", str(output),
                    "--seconds", str(job["seconds"]),
                ]
                with subprocess.Popen(command, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, start_new_session=True) as child:
                    watchdog = threading.Thread(target=self.watch, args=(child, job["seconds"]))
                    watchdog.start()
                    try:
                        finished = self.collect(child.stdout, job, results)
                        if child.wait(timeout=6) or not finished:
                            raise RuntimeError("V35 adapter did not complete")
                        summary = json.loads((output / "summary.json").read_text())
                        if [feed["delivered"] for feed in summary["feeds"]] != job["records_by_feed"]:
                            raise RuntimeError("V35 adapter results failed accounting")
                    except BaseException:
                        self.stop(child)
                        raise
                    finally:
                        watchdog.join()
        except (OSError, ValueError, KeyError, TypeError, IndexError, RuntimeError, subprocess.TimeoutExpired):
            error = "V35 job failed. Check publisher availability and the board runtime."
        finally:
            with self.lock:
                job.update(state="failed" if error else "completed", summary=summary, error=error)
                self.active = None

    def collect(self, stream, job, results):
        if json.loads(stream.readline()) != {"type": "ready"}:
            raise RuntimeError("V35 readiness handshake failed")
        with self.lock:
            job["state"] = "running"
        for line in stream:
            row = json.loads(line)
            if row["type"] == "done":
                if stream.readline():
                    raise RuntimeError("Unexpected output after completion")
                return True
            feed = row["stream"]
            with self.lock:
                if row["type"] != "frame" or not 0 <= feed < 4 or len(results) >= MAX_RECORDS:
                    raise RuntimeError("V35 output exceeded its contract")
                results.append(row)
                job["records_by_feed"][feed] += 1
        return False

    def watch(self, child, seconds):
        deadline = time.monotonic() + seconds + 90
        while child.poll() is None:
            if self.closing.wait(.25) or time.monotonic() >= deadline:
                self.stop(child)
                return

    @staticmethod
    def stop(child):
        if child.poll() is None:
            try:
                child.send_signal(signal.SIGINT)
                child.wait(timeout=22)
            except subprocess.TimeoutExpired:
                child.kill()
            except ProcessLookupError:
                pass

    def get(self, job_id, page):
        with self.lock:
            if job_id not in self.recent:
                return 404, {"error": "unknown or expired job"}
            job, results = self.recent[job_id]
            if page is None:
                return 200, dict(job, records_by_feed=job["records_by_feed"][:])
            after, limit = page
            if not 0 <= after <= len(results) or not 1 <= limit <= 256:
                return 400, {"error": "invalid result cursor or limit"}
            records = results[after:after + limit]
            return 200, {"records": records, "next_cursor": after + len(records),
                         "state": job["state"], "available_records": len(results)}


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def log_message(self, *_):
        pass

    def parse_request(self):
        if not super().parse_request():
            return False
        if not re.fullmatch(r"127\.0\.0\.1:[0-9]{1,5}", self.headers.get("Host", "")):
            self.reply(400, {"error": "use the local SSH-forwarded endpoint"})
            return False
        return True

    def reply(self, status, payload):
        body = json.dumps(payload, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlsplit(self.path)
        jobs = self.server.jobs
        if url.path == "/v1/device":
            self.reply(200, {"api_version": 1, "device": "TrapI4", "accelerator": "A733 NPU",
                             "workloads": [{"id": WORKLOAD, "profile": PROFILE, "streams": 4,
                                            "fps_per_stream": 13, "size": [640, 640],
                                            "duration_seconds": [10, MAX_SECONDS]}]})
        elif url.path == "/v1/capacity":
            with jobs.lock:
                active = jobs.active
                external = active is None and jobs.external_appliance()
            self.reply(200, {"max_jobs": 1, "sdk_job_slots_free": int(active is None and not external),
                             "active_job": active, "external_appliance_running": external})
        else:
            parts = url.path.split("/")
            if parts[:3] != ["", "v1", "jobs"] or len(parts) not in (4, 5):
                self.reply(404, {"error": "unknown route"})
                return
            page = None
            if len(parts) == 5:
                if parts[4] != "results":
                    self.reply(404, {"error": "unknown route"})
                    return
                try:
                    query = parse_qs(url.query, max_num_fields=2, strict_parsing=True)
                    page = int(query.get("cursor", ["0"])[0]), int(query.get("limit", ["128"])[0])
                except ValueError:
                    self.reply(400, {"error": "invalid results query"})
                    return
            self.reply(*jobs.get(parts[3], page))

    def do_POST(self):
        if self.path != "/v1/jobs":
            self.reply(404, {"error": "unknown route"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024 or self.headers.get_content_type() != "application/json":
                raise ValueError
            request = json.loads(self.rfile.read(size))
        except (ValueError, TimeoutError):
            self.reply(400, {"error": "expected a JSON job request of at most 1024 bytes"})
            return
        self.reply(*self.server.jobs.submit(request))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    args = parser.parse_args()
    adapter, runtime = args.adapter.resolve(), args.runtime.resolve()
    for path in [adapter / "rtsp-four-live.py", *(adapter / f"feed-{i}.json" for i in range(1, 5)),
                 runtime / "video-appliance-opt"]:
        if not path.is_file():
            parser.error(f"required runtime file missing: {path.name}")
    os.umask(0o077)
    home = Path(__file__).resolve().parent
    sock = home / "api.sock"
    with (home / "server.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if sock.is_socket():
            sock.unlink()
        jobs = Jobs(adapter, runtime)
        with ThreadingUnixStreamServer(str(sock), Handler) as server:
            server.jobs = jobs
            sock.chmod(0o600)
            signal.signal(signal.SIGTERM, signal.default_int_handler)
            try:
                print("TrapCompute SDK v1 ready", flush=True)
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                jobs.closing.set()
                if jobs.worker:
                    jobs.worker.join()
                sock.unlink()


if __name__ == "__main__":
    main()
