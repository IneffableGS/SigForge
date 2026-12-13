"""No sockets, real keys or production artifacts."""
from __future__ import annotations

import asyncio
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.ops import remote_preflight as guard


class RemotePreflightTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bundle = Path(tmp.name)
        (self.bundle / "index.html").write_text("<html></html>")
        self.js = self.bundle / "main.js"
        self.js.write_text("export const value = 1")

    def test_synthetic_marker_never_exposed_in_output(self):
        sentinel = "fixture_without_real_credentials"
        self.js.write_text('headers.set("X-API-Key", "' + sentinel + '")')
        payload = guard.inspect_bundle(self.bundle)
        self.assertEqual(payload["status"], "REVIEW_REQUIRED")
        self.assertEqual(payload["header_marker_files"], 1)
        self.assertEqual(payload["header_setters"]["nonempty_literal"], 1)
        self.assertNotIn(sentinel, json.dumps(payload))
        for value, category in ((" ", "blank_literal"), (sentinel, "nonempty_literal")):
            self.js.write_text(
                'const k="' + value + '".trim();function f(i){if(!k)return fetch(i);'
                'const h=new Headers();h.set("X-API-Key",k)}'
            )
            payload = guard.inspect_bundle(self.bundle)
            self.assertEqual(payload["header_setters"][category], 1)
            self.assertEqual(payload["status"], "REVIEW_REQUIRED")
            self.assertNotIn(sentinel, json.dumps(payload))
        self.js.write_text('headers.set("X-API-Key", fromSomewhere())')
        self.assertEqual(guard.inspect_bundle(self.bundle)["header_setters"]["unknown"], 1)

    def test_source_maps_and_compressed_assets_not_claimed_safe(self):
        (self.bundle / "main.js.map").write_text("{}")
        (self.bundle / "extra.js.gz").write_bytes(b"compressed")
        payload = guard.inspect_bundle(self.bundle)
        self.assertEqual(payload["status"], "REVIEW_REQUIRED")
        self.assertEqual(payload["unreviewed_files"], 2)

    def test_no_artifact_and_no_script_are_distinct_from_clean_scan(self):
        self.assertEqual(guard.inspect_bundle(None)["status"], "NOT_RUN")
        self.assertEqual(guard.inspect_bundle(self.bundle)["status"], "NO_MARKERS_OBSERVED")
        empty = self.bundle / "empty"
        empty.mkdir()
        (empty / "index.html").write_text("<html></html>")
        self.assertEqual(guard.inspect_bundle(empty)["status"], "INCOMPLETE")
        self.assertEqual(guard.inspect_bundle(guard.ROOT)["status"], "UNSUPPORTED_LOCATION")

    def test_middleware_without_real_app(self):
        result = asyncio.run(guard.inspect_reads([
            "GET /api/health", "GET /api/binance/account", "GET /api/notifications/history",
            "GET /api/experimental/mainnet/fills", "POST /api/health", "GET /elsewhere",
        ]))
        self.assertEqual(result["api_gets"], 4)
        self.assertEqual(result["anonymous_forwarded"], 1)
        self.assertEqual(result["unauthorized"], 3)
        self.assertEqual(result["unexpected"], 0)

        self.assertEqual(len(result["routes"]), 4)
        self.assertTrue(all(row["owner_review"] == "PENDING" for row in result["routes"]))
        with self.assertRaises(ValueError):
            asyncio.run(guard.inspect_reads(["GET /api/health", "GET /api/health"]))
        with self.assertRaises(ValueError):
            asyncio.run(guard.inspect_reads(["GET /api/health?test=fixture"]))

    def test_no_clean_scan_can_grant_remote_access(self):
        result = guard.report(self.bundle)
        self.assertEqual(result["verdict"], "BLOCKED")
        self.assertFalse(result["authorizes_orders"])
        self.assertFalse(result["authorizes_deployment"])
        self.assertGreater(result["middleware"]["api_gets"], 0)
        self.assertEqual(result["middleware"]["unexpected"], 0)
        self.assertEqual(len(result["route_manifest_sha256"]), 64)
        self.assertEqual(len(result["middleware_sha256"]), 64)

    def test_installed_copy_cannot_be_mistaken_for_local_middleware(self):
        with patch.object(guard.auth, "__file__", str(self.bundle / "auth.py")):
            with self.assertRaises(RuntimeError):
                guard.report(None)


if __name__ == "__main__":
    unittest.main()
