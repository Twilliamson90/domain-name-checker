# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Is

Single-file Python CLI (`domain_checker.py`) that batch-checks `.com` domain availability. Zero external dependencies (stdlib only). Designed to be called by LLMs/agents — see `PROMPT.md` for the LLM workflow.

## Commands

```bash
# Check domains (JSON to stdout, logs to stderr)
python domain_checker.py check example.com another.com

# Stdin mode
echo -e "foo.com\nbar.com" | python domain_checker.py check --stdin

# DNS-only (faster, less accurate)
python domain_checker.py check example.com --dns-only

# Verify it works
python domain_checker.py check google.com xyznonexistent99999.com
# google.com → taken (dns), xyznonexistent99999.com → available (rdap)

# Tests (offline: DNS and RDAP are faked)
python -m unittest -v
```

No build step, no dependencies to install.

## Architecture

Two-tier checking pipeline per domain:
1. **DNS** (`socket.getaddrinfo` via `loop.getaddrinfo`) — resolves → taken, fails → candidate (~3ms)
2. **RDAP** (`urllib.request` to `rdap.verisign.com`) — 404 → available, 200 → registered (~300ms, only for DNS candidates)

Concurrency: asyncio event loop drives DNS checks; `ThreadPoolExecutor` runs blocking RDAP calls. Semaphore caps concurrent RDAP requests. Retry with exponential backoff on transient RDAP failures.

## Exit Codes

- `0` — at least one domain available
- `1` — error occurred
- `2` — all domains taken

## Output Contract

JSON to stdout with `results` array, `summary` object, and `elapsed_seconds`. Progress logs go to stderr. Each result has `domain`, `available` (true/false/null), `method` ("dns"/"rdap"), and optionally `error`.

## Working here

This repo is run by the factory (`~/factory`, `factory help`):

- There is no dev server, so `factory up` has nothing to start. Try changes with the "Verify it works" command above
  (it needs network access for DNS and RDAP).
- Landing: commit on your branch, `factory ship`. It merges itself when the `check` job passes
  (`.github/workflows/check.yml`: compile + `python -m unittest`). Don't push to main or merge PRs yourself.
- Keep CI meaningful and offline: tests fake DNS and RDAP (`test_domain_checker.py`); never call the network in CI.
- Keep the output contract and exit codes stable: scripts and agents (`PROMPT.md`) depend on them.

## Unattended (the factory's agents)

Nobody is watching. Decide, and say what you chose and why in the commit message. Naming, structure, copy, small UX
details and anything cheap to change later are your call.

Ask only when all three hold: the issue, its comments, the code and these notes don't settle it; sensible readings
lead to materially different results; and a wrong guess would be costly or hard to undo. Then write the questions
where the factory's prompt says: at most 3, each with the option you'd pick and why. Commit nothing and stop.

Needs credentials you don't have: commit nothing and explain in your final message. Keep the change to what the
issue asks.
