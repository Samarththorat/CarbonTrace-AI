# CarbonTrace Windows-capable device agent

This standalone Python agent enrolls a device and periodically reports system
utilization to the CarbonTrace API. It supports Windows and other platforms;
Windows last-input idle time and battery status are reported only when the
documented Windows APIs return them. Unsupported values, GPU utilization, and
CPU package energy are reported as `null`. The measurement type is
`system_utilization`; the agent does not estimate package energy.

The agent collects host CPU/memory utilization, uptime, and at most
`MAX_PROCESSES` process names with CPU/memory utilization. It does not collect
passwords, keystrokes, documents, command lines, environment variables, or file
paths. Process names are reduced to a basename before transmission.

## Install

Use Python 3.10 or newer:

```powershell
cd device-agent
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set the values in `.env` or your process environment. `API_BASE_URL` must use
HTTPS except when using localhost for development. `.env` is loaded at startup.

## Enroll a device

Set `API_BASE_URL` and `ENROLLMENT_JWT` (an admin/user JWT), then run:

```powershell
python -m carbontrace_agent.main
```

Enrollment calls `POST /api/agent/register`. The agent prints the returned
`DEVICE_ID` and `AGENT_TOKEN` once for operator configuration, then exits. Store
the token using your operating system's secret-management facilities; the agent
does not write tokens to files. Clear `ENROLLMENT_JWT`, configure the printed
`DEVICE_ID` and `AGENT_TOKEN`, and run the agent again.

## Run telemetry

Configure `API_BASE_URL`, `DEVICE_ID`, and `AGENT_TOKEN`, then:

```powershell
python -m carbontrace_agent.main
```

Telemetry is sent to `POST /api/agent/telemetry` using `X-Agent-Token`.
`INTERVAL_SECONDS` controls sampling cadence. Transient failures use at most
`MAX_RETRIES` attempts with capped exponential backoff configured by
`RETRY_BASE_SECONDS` and `RETRY_MAX_SECONDS`. `REQUEST_TIMEOUT_SECONDS` bounds
each HTTP request; `MAX_PROCESSES` limits process details in each payload.
Press Ctrl+C to stop.

## Tests

Run the isolated unit tests from this directory:

```powershell
python -m unittest discover -s tests -v
```
