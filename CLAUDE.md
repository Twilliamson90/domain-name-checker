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
```

No build step, no dependencies to install, no tests.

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
