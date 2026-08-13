# domain-name-checker

Batch-check `.com` domain availability from the command line. Single Python file, no dependencies (stdlib only). Outputs JSON, so it's easy for scripts and LLM agents to consume.

## Requirements

Python 3.8+. That's it.

## Usage

```bash
# Check a batch of domains
python domain_checker.py check example.com another.com

# Read domains from stdin
echo -e "foo.com\nbar.com" | python domain_checker.py check --stdin

# Faster, less accurate (skips RDAP verification)
python domain_checker.py check example.com --dns-only
```

Options: `--workers N` (default 10), `--timeout N` (seconds, default 5).

## Output

JSON to stdout, progress logs to stderr:

```json
{
  "results": [
    {"domain": "google.com", "available": false, "method": "dns"},
    {"domain": "xyznonexistent99999.com", "available": true, "method": "rdap"}
  ],
  "summary": {"total": 2, "available": 1, "taken": 1, "errors": 0},
  "elapsed_seconds": 0.34
}
```

- `available: true` — open for registration
- `available: false` — taken
- `available: null` — check failed, see the `error` field

## How it works

Two tiers per domain:

1. **DNS** (~3ms) — if it resolves, the domain is taken. If not, it's a candidate.
2. **RDAP** (~300ms) — candidates get verified against Verisign's RDAP service. 404 means available, 200 means registered.

DNS checks run on an asyncio event loop; blocking RDAP calls run in a thread pool with a semaphore cap and retry with exponential backoff.

## Exit codes

- `0` — at least one domain available
- `1` — an error occurred
- `2` — all domains taken

## Using with an LLM

`PROMPT.md` contains a workflow for having an agent brainstorm names, check them in batch, and iterate until it finds good available options.
