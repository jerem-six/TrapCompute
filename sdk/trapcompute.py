"""Python client for a locally forwarded TrapCompute v1 endpoint."""

import argparse
from http.client import HTTPConnection
import json
import re
from urllib.parse import urlencode


class APIError(Exception):
    def __init__(self, status, body):
        super().__init__(f"HTTP {status}: {body['error']}")
        self.status = status
        self.body = body


class Client:
    def __init__(self, port=18141, timeout=8):
        self.port = port
        self.timeout = timeout

    def _request(self, method, path, payload=None):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=self.timeout)
        try:
            body = None if payload is None else json.dumps(payload)
            headers = {} if payload is None else {"Content-Type": "application/json"}
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            result = json.load(response)
            if response.status not in (200, 202):
                raise APIError(response.status, result)
            return result
        finally:
            connection.close()

    def discover(self):
        return self._request("GET", "/v1/device")

    def capacity(self):
        return self._request("GET", "/v1/capacity")

    def submit(self, seconds=30, *, profile="j6-four", workload="v35.rtsp.h264"):
        return self._request("POST", "/v1/jobs", {"workload": workload, "profile": profile,
                                                 "seconds": seconds})["id"]

    @staticmethod
    def _job_path(job_id):
        if not re.fullmatch("[0-9a-f]{32}", job_id):
            raise ValueError("expected a TrapCompute job ID")
        return f"/v1/jobs/{job_id}"

    def status(self, job_id):
        return self._request("GET", self._job_path(job_id))

    def results(self, job_id, cursor=0, limit=128):
        query = urlencode({"cursor": cursor, "limit": limit})
        return self._request("GET", f"{self._job_path(job_id)}/results?{query}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18141)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("discover")
    commands.add_parser("capacity")
    submit = commands.add_parser("submit")
    submit.add_argument("--seconds", type=int, default=30)
    commands.add_parser("status").add_argument("job_id")
    results = commands.add_parser("results")
    results.add_argument("job_id")
    results.add_argument("--cursor", type=int, default=0)
    results.add_argument("--limit", type=int, default=128)
    args = vars(parser.parse_args())
    client = Client(port=args.pop("port"))
    command = args.pop("command")
    try:
        result = getattr(client, command)(**args)
    except (APIError, OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
