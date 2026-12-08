"""Offline tests: DNS and RDAP are faked, so these never touch the network."""

import io
import json
import sys
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import domain_checker as dc

# How the fakes answer: DNS resolves only TAKEN_DNS; RDAP says registered for
# REGISTERED, fails for BROKEN, and 404s (available) for anything else.
TAKEN_DNS = {"taken.com"}
REGISTERED = {"parked.com"}
BROKEN = {"broken.com"}


async def fake_dns(domain, loop):
    return domain in TAKEN_DNS


def fake_rdap(domain, timeout):
    if domain in BROKEN:
        raise OSError("connection reset")
    return domain in REGISTERED


async def no_sleep(_seconds):
    pass


def run_main(argv, stdin=""):
    """Runs the CLI with fakes; returns (exit code, parsed JSON or None)."""
    out = io.StringIO()
    with mock.patch.object(dc, "dns_check", fake_dns), \
         mock.patch.object(dc, "rdap_check", fake_rdap), \
         mock.patch.object(dc.asyncio, "sleep", no_sleep), \
         mock.patch.object(sys, "argv", ["domain_checker.py", *argv]), \
         mock.patch.object(sys, "stdin", io.StringIO(stdin)), \
         redirect_stdout(out), redirect_stderr(io.StringIO()):
        with self_exit() as code:
            dc.main()
    text = out.getvalue()
    return code[0], (json.loads(text) if text.strip() else None)


class self_exit:
    def __enter__(self):
        self.code = [None]
        return self.code

    def __exit__(self, typ, exc, tb):
        if typ is SystemExit:
            self.code[0] = exc.code
            return True
        return False


class NormalizeDomain(unittest.TestCase):
    def test_strips_scheme_path_case_and_space(self):
        self.assertEqual(dc.normalize_domain("  HTTPS://Example.COM/a/b "), "example.com")
        self.assertEqual(dc.normalize_domain("http://foo.com"), "foo.com")
        self.assertEqual(dc.normalize_domain("bar.com/"), "bar.com")


class RdapCheck(unittest.TestCase):
    def test_404_means_available(self):
        err = urllib.error.HTTPError("u", 404, "Not Found", {}, None)
        with mock.patch.object(dc.urllib.request, "urlopen", side_effect=err):
            self.assertFalse(dc.rdap_check("free.com", 1))

    def test_200_means_registered(self):
        resp = mock.MagicMock()
        resp.__enter__.return_value.status = 200
        with mock.patch.object(dc.urllib.request, "urlopen", return_value=resp):
            self.assertTrue(dc.rdap_check("used.com", 1))

    def test_other_http_errors_raise(self):
        err = urllib.error.HTTPError("u", 503, "Unavailable", {}, None)
        with mock.patch.object(dc.urllib.request, "urlopen", side_effect=err):
            with self.assertRaises(urllib.error.HTTPError):
                dc.rdap_check("x.com", 1)


class Cli(unittest.TestCase):
    def test_output_contract_and_methods(self):
        code, out = run_main(["check", "taken.com", "free.com", "parked.com", "broken.com"])
        self.assertEqual(code, 0)
        by = {r["domain"]: r for r in out["results"]}
        self.assertEqual(by["taken.com"], {"domain": "taken.com", "available": False, "method": "dns"})
        self.assertEqual(by["free.com"], {"domain": "free.com", "available": True, "method": "rdap"})
        self.assertEqual(by["parked.com"], {"domain": "parked.com", "available": False, "method": "rdap"})
        self.assertIsNone(by["broken.com"]["available"])
        self.assertIn("connection reset", by["broken.com"]["error"])
        self.assertEqual(out["summary"], {"total": 4, "available": 1, "taken": 2, "errors": 1})
        self.assertIsInstance(out["elapsed_seconds"], (int, float))

    def test_exit_2_when_all_taken(self):
        code, _ = run_main(["check", "taken.com", "parked.com"])
        self.assertEqual(code, 2)

    def test_exit_1_on_errors_and_nothing_available(self):
        code, _ = run_main(["check", "taken.com", "broken.com"])
        self.assertEqual(code, 1)

    def test_exit_1_with_no_domains(self):
        code, out = run_main(["check"])
        self.assertEqual(code, 1)
        self.assertIsNone(out)

    def test_dns_only_skips_rdap(self):
        code, out = run_main(["check", "--dns-only", "parked.com"])
        self.assertEqual(code, 0)
        self.assertEqual(out["results"], [{"domain": "parked.com", "available": True, "method": "dns"}])

    def test_stdin_and_normalization(self):
        code, out = run_main(["check", "--stdin"], stdin="HTTPS://Free.com/x\n\n taken.com \n")
        self.assertEqual(code, 0)
        self.assertEqual([r["domain"] for r in out["results"]], ["free.com", "taken.com"])


if __name__ == "__main__":
    unittest.main()
