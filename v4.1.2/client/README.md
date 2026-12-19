# TrapCompute Client 4.1.2

Direct SSH streaming workstation client for the TrapCompute A733 engine.
The default command uses the installed engine's provisioned Vision640-S model
and synthetic initialization files. The public engine package requires a
separately obtained authorized model, provisioned once on the board.

## Requirements

- Python 3.10 or newer, pip, and an OpenSSH client.
- Compatible installed TrapCompute Engine 4.1.2 on an authorized A733 board
  with its working vendor VIPLite runtime and compatible OpenCV libraries.
- For benchmark/endurance: the separately obtained, authorized reference corpus
  (32 JPEG fixtures and matching TSV detection references).
- For live mode: OpenCV and NumPy in the selected Python environment.

Install the supplied wheel using pip or the accompanying Windows offline
installer. Configure your own SSH account and board address. Keep SSH
host-key checking enabled and use your normal authentication.

```powershell
python -m trapcompute_client device --target USER@BOARD
python -m trapcompute_client self-test --target USER@BOARD
python -m trapcompute_client benchmark --target USER@BOARD --data-dir C:\path\to\corpus
```

The self-test requires no separate reference corpus. For the historical
benchmark/endurance use the original reference corpus; a short smoke test
does not establish accuracy equivalence or sustained performance.

Optional legacy engine settings: supply all three absolute paths using
--model, --init-a, --init-b, or explicitly set TRAPCOMPUTE_REMOTE_COMMAND.
If an old override exists, clear it to use the new packaged defaults.
For live mode set TRAPCOMPUTE_CAMERA_URL privately and optionally set
TRAPCOMPUTE_EVENT_DIR. Do not publish camera credentials.

No installer changes network configuration, clocks, firmware or kernel drivers.
The client contains no model, tensors, images, proprietary runtime, credentials,
or private board addresses. The board engine is installed separately.

Source: https://github.com/jerem-six/TrapCompute
