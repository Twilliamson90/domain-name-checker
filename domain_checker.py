#!/usr/bin/env python3
"""Domain name availability checker. Zero external dependencies."""

import argparse
import asyncio
import json
import socket
import sys
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor

DEFAULT_WORKERS = 10
DEFAULT_TIMEOUT = 5
RDAP_BASE = "https://rdap.verisign.com/com/v1/domain/"


def log(msg):
    print(msg, file=sys.stderr)


async def dns_check(domain, loop):
    """Returns True if DNS resolves (domain taken), False if fails (candidate)."""
    try:
        await loop.getaddrinfo(domain, None)
        return True
    except socket.gaierror:
        return False


def rdap_check(domain, timeout):
    """Returns True if registered (200), False if available (404).
    Raises on transient errors."""
    url = RDAP_BASE + domain
    req = urllib.request.Request(url, method="GET")
    req.add_header("Accept", "application/rdap+json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        raise
    except (urllib.error.URLError, TimeoutError, OSError):
        raise


async def rdap_check_async(domain, executor, timeout, semaphore):
    """RDAP check with concurrency limiting and retry with backoff."""
    loop = asyncio.get_event_loop()
    async with semaphore:
        for attempt in range(3):
            try:
                registered = await loop.run_in_executor(
                    executor, rdap_check, domain, timeout
                )
                return registered
            except Exception:
                if attempt < 2:
                    await asyncio.sleep(0.5 * (2 ** attempt))
                else:
                    raise


async def check_domain(domain, loop, executor, timeout, semaphore, dns_only):
    """Check single domain: DNS first, then RDAP if needed."""
    dns_taken = await dns_check(domain, loop)
    if dns_taken:
        return {"domain": domain, "available": False, "method": "dns"}

    if dns_only:
        return {"domain": domain, "available": True, "method": "dns"}

    # DNS says candidate -- verify with RDAP
    try:
        registered = await rdap_check_async(domain, executor, timeout, semaphore)
        return {
            "domain": domain,
            "available": not registered,
            "method": "rdap",
        }
    except Exception as e:
        return {
            "domain": domain,
            "available": None,
            "method": "rdap",
            "error": str(e),
        }


async def check_domains(domains, workers, timeout, dns_only):
    loop = asyncio.get_event_loop()
    executor = ThreadPoolExecutor(max_workers=workers)
    semaphore = asyncio.Semaphore(workers)

    log(f"Checking {len(domains)} domain(s)...")
    start = time.monotonic()

    tasks = [
        check_domain(d, loop, executor, timeout, semaphore, dns_only)
        for d in domains
    ]
    results = await asyncio.gather(*tasks)

    elapsed = round(time.monotonic() - start, 2)
    executor.shutdown(wait=False)

    available = sum(1 for r in results if r.get("available") is True)
    taken = sum(1 for r in results if r.get("available") is False)
    errors = sum(1 for r in results if r.get("available") is None)

    log(f"Done in {elapsed}s: {available} available, {taken} taken, {errors} errors")

    return {
        "results": results,
        "summary": {
            "total": len(results),
            "available": available,
            "taken": taken,
            "errors": errors,
        },
        "elapsed_seconds": elapsed,
    }


def normalize_domain(d):
    d = d.strip().lower()
    if d.startswith("http://") or d.startswith("https://"):
        d = d.split("//", 1)[1]
    d = d.split("/")[0]
    return d


def main():
    parser = argparse.ArgumentParser(description="Check domain name availability")
    sub = parser.add_subparsers(dest="command")

    check_p = sub.add_parser("check", help="Check domain availability")
    check_p.add_argument("domains", nargs="*", help="Domain names to check")
    check_p.add_argument("--stdin", action="store_true", help="Read domains from stdin")
    check_p.add_argument("--dns-only", action="store_true", help="Skip RDAP verification")
    check_p.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    check_p.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)

    args = parser.parse_args()

    if args.command != "check":
        parser.print_help()
        sys.exit(1)

    domains = list(args.domains) if args.domains else []
    if args.stdin:
        domains.extend(line.strip() for line in sys.stdin if line.strip())

    if not domains:
        log("No domains provided")
        sys.exit(1)

    domains = [normalize_domain(d) for d in domains]

    result = asyncio.run(check_domains(domains, args.workers, args.timeout, args.dns_only))
    print(json.dumps(result, indent=2))

    if result["summary"]["available"] > 0:
        sys.exit(0)
    elif result["summary"]["errors"] > 0:
        sys.exit(1)
    else:
        sys.exit(2)


if __name__ == "__main__":
    main()
