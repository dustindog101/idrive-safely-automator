# iDriveSafely Course Automator

Automates the [iDriveSafely](https://app.idrivesafely.com) driving safety course: login, reading pages, videos (16× speed), chapter transitions, and exams (API bulk submit).

## Quick start

```bash
git clone https://github.com/dustindog101/idrive-safely-automator.git
cd idrive-safely-automator
./setup_idrive.sh
# Edit .env with IDRIVE_EMAIL and IDRIVE_PASSWORD
./start.sh
```

**Start command (recommended):**

```bash
./start.sh
```

This runs preflight checks, prints detailed step-by-step CLI output, logs to `idrive_automation.log`, and auto-retries on errors until the course is complete or you press Ctrl+C.

### Other commands

| Command | Purpose |
|---------|---------|
| `./start.sh` | Live CLI + auto-restart on failure |
| `./run_idrive_cli.sh` | Foreground only, no auto-restart |
| `HEADED=1 ./start.sh` | Show the browser while it runs |
| `IDRIVE_MAX_STEPS=5 ./start.sh` | Smoke test (5 pages then stop) |

## What it does

1. **Preflight** — checks `.env`, Python, Playwright Chromium
2. **Login** — Playwright sign-in at `app.idrivesafely.com`
3. **Dashboard** — dismiss upsell modals, Continue Learning
4. **Loop** until course complete:
   - **Text pages** — wait required reading time, click Next
   - **Video pages** — muted 16× playback, then Next
   - **Exams** — load questions via API, submit all answers
   - **Chapter complete** — auto-continue to next chapter
   - **Mandatory breaks** — waits and resumes automatically

## Configuration (.env)

| Variable | Default | Description |
|----------|---------|-------------|
| `IDRIVE_EMAIL` | — | Login email |
| `IDRIVE_PASSWORD` | — | Login password |
| `IDRIVE_MAX_STEPS` | `0` | Max pages per session (0 = unlimited) |
| `IDRIVE_VIDEO_RATE` | `16` | Video playback speed |
| `HEADED` | `0` | `1` to show browser window |

## Logs

```bash
tail -f idrive_automation.log
jq 'select(.event=="page_complete")' idrive_events.jsonl
```

## Requirements

- Python 3.10+
- macOS / Linux (tested on macOS)
- iDriveSafely account with an active course

## Error handling

On failure the CLI prints a boxed error with context and suggestions. `./start.sh` retries after 10 seconds. Use `HEADED=1` to debug visually.

## License

MIT — see [LICENSE](LICENSE).
