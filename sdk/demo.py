"""Stream four-feed TrapI4 detections to stdout using the TrapCompute SDK."""

import argparse
import json
import sys
import time

from trapcompute import APIError, Client


def log(event, **fields):
    print(json.dumps({"event": event, **fields}), file=sys.stderr, flush=True)


def run(client, seconds):
    device = client.discover()
    workload = next((item for item in device["workloads"]
                     if item["id"] == "v35.rtsp.h264" and item["streams"] == 4), None)
    if workload is None:
        raise RuntimeError("The endpoint does not advertise the four-feed V35 workload")
    minimum, maximum = workload["duration_seconds"]
    if not minimum <= seconds <= maximum:
        raise ValueError(f"Job duration must be from {minimum} to {maximum} seconds")
    capacity = client.capacity()
    log("discovered", device=device["device"], accelerator=device["accelerator"],
        profile=workload["profile"], slot_free=capacity["sdk_job_slots_free"])
    if not capacity["sdk_job_slots_free"]:
        raise RuntimeError("TrapI4 is busy. Check capacity and retry when the slot is free.")

    job_id = client.submit(seconds, profile=workload["profile"], workload=workload["id"])
    log("submitted", id=job_id, seconds=seconds)
    deadline = time.monotonic() + seconds + 100
    cursor = 0
    counts = [0] * workload["streams"]
    live_records = 0
    while time.monotonic() < deadline:
        page = client.results(job_id, cursor=cursor, limit=64)
        records = page["records"]
        if page["next_cursor"] != cursor + len(records):
            raise RuntimeError(f"Result cursor mismatch for job {job_id}")
        for record in records:
            print(json.dumps(record, separators=(",", ":")), flush=True)
            counts[record["stream"]] += 1
        cursor = page["next_cursor"]
        if page["state"] == "running" and records:
            if live_records == 0:
                log("streaming", id=job_id)
            live_records += len(records)
        if cursor < page["available_records"]:
            continue
        if page["state"] in ("failed", "completed"):
            status = client.status(job_id)
            if status["state"] == "failed":
                raise RuntimeError(f"{job_id}: {status['error']}")
            if counts != status["records_by_feed"]:
                raise RuntimeError(f"Incomplete result stream for job {job_id}")
            log("completed", id=job_id, records=cursor, records_by_feed=counts,
                records_while_running=live_records)
            return
        time.sleep(.1)
    raise TimeoutError(f"Timed out following job {job_id}. Check its status before resubmitting.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18141, help="local SDK tunnel port")
    parser.add_argument("--seconds", type=int, default=15, help="submitted workload duration")
    args = parser.parse_args()
    try:
        run(Client(port=args.port), args.seconds)
    except (APIError, OSError, ValueError, RuntimeError) as error:
        log("error", message=str(error))
        return 1
    except KeyboardInterrupt:
        log("interrupted", message="The submitted job can continue on TrapI4.")
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
