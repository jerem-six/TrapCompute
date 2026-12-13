# TrapCompute v0.1

TrapCompute lets an application submit four-feed object detection jobs to an Orange Pi 4 Pro A733 board. The SDK exposes a private SSH-forwarded endpoint. The board decodes the H.264 feeds and keeps one native V35 model resident for each job. J6 receives detection metadata.

The historical 15-second SDK integration job streamed **795 records** across four feeds. A separate 600-second endurance run delivered **52.003 FPS** with zero backend drops and zero reconnects. Both ran inference on the board at the stock 852 MHz NPU clock. The sanitized aggregates retain these measurements. The runs do not establish camera-capture performance, hard real-time behavior, or model accuracy equivalence.

## Mission V endurance and power

TrapI4 sustained **52.006 FPS for one hour** with **187,220 detections**, zero backend drops or reconnects, and **4.850 Wh measured DC input energy**. [Mission V results and Passive Pass comparison](docs/mission-v.md)

## Run a demo with synthetic inputs

Use Python 3.10+ and an existing Mission III board adapter and V35 runtime. The board adapter directory needs `rtsp-four-live.py`, `rtsp-ingest.py`, and four private `feed-1.json` through `feed-4.json` profiles for your synthetic endpoints. Keep those profiles outside the release. The runtime directory needs the authorized appliance executable, model, initialization fixtures and loader. [Redistribution boundaries](REDISTRIBUTION.md)

Configure an operator-controlled RTSP relay to accept four H.264 publishers and let the board read them. Map the four private board profiles to the four synthetic paths. Run this once in each of four publisher terminals, changing the feed number from 1 through 4. Replace the relay placeholder with your relay address.

```powershell
$feed = 1
$relayAddress = 'REPLACE_WITH_YOUR_RELAY_ADDRESS'
$hue = 70 * $feed
ffmpeg -re -f lavfi -i "testsrc2=size=640x640:rate=13,hue=h=$hue" -an -pix_fmt yuv420p -c:v libx264 -preset ultrafast -tune zerolatency -g 26 -bf 0 -rtsp_transport tcp -f rtsp "rtsp://${relayAddress}:8554/synthetic$feed"
```

Copy `sdk/trapcompute_server.py` to a private owned directory on the board and run it with `--adapter` and `--runtime` pointing to the deployed directories. Forward local loopback port 18141 to the board's `api.sock`, substituting your account, address and absolute socket path.

```text
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18141:/ABSOLUTE/PATH/api.sock USER@BOARD
```

From J6, run `python -B sdk/demo.py --seconds 15`. The demo uses only the SDK for discovery, capacity, submission and result retrieval. It writes detection JSONL to stdout and progress to stderr. The separate demo ZIP contains the client, demo and quick start.

## HTTP contract

| Request | Purpose |
| --- | --- |
| `GET /v1/device` | Discover the supported workload and configured profile. |
| `GET /v1/capacity` | Read the single SDK job slot and active job ID. |
| `POST /v1/jobs` | Submit `{"workload":"v35.rtsp.h264","profile":"j6-four","seconds":15}`. Valid duration is 10–120 seconds. |
| `GET /v1/jobs/{id}` | Check job state and per-feed record counts. |
| `GET /v1/jobs/{id}/results?cursor=0&limit=128` | Page available detection records using the returned cursor. |

Run `python -B verify.py` from this directory to verify the checksums and reconcile the sanitized counts offline.

## License

Original TrapCompute-owned code and documentation are MIT-licensed. See [LICENSE](LICENSE) and the [redistribution boundaries](REDISTRIBUTION.md).
