# ServerWatch

A lightweight command-line system monitoring tool. Collects CPU, memory
and disk usage, classifies overall health against configurable
thresholds, logs results, and prints a human-readable report.

Project 26 in the Cloud & DevOps category of the Software Engineering
Portfolio.

## Features

- CPU usage monitoring
- RAM / memory usage monitoring
- Disk usage monitoring (one or more mount points)
- Configurable warning/critical thresholds via `config.json`
- Health classification: **Healthy**, **Warning**, or **Critical**
- Logging of monitoring results and alerts (file + console)
- Human-readable report output
- One-time check or repeated (`--watch`) monitoring modes
- Graceful handling of unsupported metrics and permission errors
- Automated unit tests (Pytest), including mocked system metrics

## Requirements

- Python 3.10+
- `psutil`

## Installation

```bash
pip install -r requirements.txt
```

(Or, for development, including test/lint tools: `pip install -e ".[dev]"`)

## Usage

Run a single health check using `config.json`:

```bash
python main.py
```

Run repeated monitoring (uses `check_interval_seconds` from config,
or `--interval` to override), until stopped with Ctrl+C:

```bash
python main.py --watch
python main.py --watch --interval 30
python main.py --watch --count 5      # stop after 5 checks
```

Other options:

```bash
python main.py --config /path/to/config.json
python main.py --log-file /path/to/serverwatch.log
python main.py --quiet                # log only, don't print the report
```

## Configuration (`config.json`)

```json
{
  "cpu": { "warning": 70.0, "critical": 90.0 },
  "memory": { "warning": 75.0, "critical": 90.0 },
  "disk": { "warning": 80.0, "critical": 95.0 },
  "disk_mountpoints": ["/"],
  "check_interval_seconds": 60
}
```

- `warning` must be less than or equal to `critical`, and both must be
  between 0 and 100.
- If `config.json` is missing, built-in defaults are used (with a
  logged warning). If it exists but is invalid (bad JSON, thresholds
  out of range, `warning` > `critical`, etc.), ServerWatch reports the
  error and exits rather than silently using bad values.
- On Windows, set `disk_mountpoints` to drive letters, e.g. `["C:\\"]`.

## Health classification

Each metric (CPU, memory, each configured disk) is compared against
its own `warning`/`critical` thresholds. The **overall status** is the
worst status of any individual metric. A metric that can't be read
(permission error, unsupported platform) is reported as a `Warning`
alert rather than crashing the check.

## Project layout

```
26_ServerWatch/
├── serverwatch/
│   ├── __init__.py
│   ├── monitor.py      # metric collection (psutil)
│   ├── alerts.py       # config loading, validation, classification
│   └── reporter.py     # logging setup + report formatting
├── tests/
│   ├── test_monitor.py
│   └── test_alerts.py
├── config.json
├── main.py             # CLI entry point
├── requirements.txt
├── pyproject.toml
├── .gitignore
└── README.md
```

## Running tests

```bash
pytest
```

## Linting

```bash
ruff check .
```
