#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for FiiO DAP & Snowsky Echo Read-Only Auditor."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

import audit_dap_library as auditor
import fiio_dap_checker as checker


class AuditorTests(unittest.TestCase):
    def test_detect_jpeg_sof_mode_baseline_vs_progressive(self) -> None:
        img = Image.new("RGB", (64, 64), color=(20, 100, 200))

        buf_base = io.BytesIO()
        img.save(buf_base, format="JPEG", progressive=False)
        self.assertEqual(auditor.detect_jpeg_sof_mode(buf_base.getvalue()), "Baseline")

        buf_prog = io.BytesIO()
        img.save(buf_prog, format="JPEG", progressive=True)
        self.assertEqual(auditor.detect_jpeg_sof_mode(buf_prog.getvalue()), "Progressive")

    def test_sjis_in_latin1_detection(self) -> None:
        sjis_bytes = "アニソン".encode("cp932")
        garbled = sjis_bytes.decode("latin-1")
        self.assertTrue(auditor.check_latin1_sjis_mojibake(garbled, 0))
        self.assertFalse(auditor.check_latin1_sjis_mojibake(garbled, 1))
        self.assertFalse(auditor.check_latin1_sjis_mojibake("Anime", 0))

    def test_empty_directory_audit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            summary = auditor.audit_directory(Path(tmp))
            self.assertEqual(summary["total_playable"], 0)
            self.assertEqual(summary["needs_repair_tracks"], 0)
            self.assertEqual(auditor.main([tmp]), 0)

    def test_checker_html_report_contains_cta(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            summary = auditor.audit_directory(Path(tmp))
            html_out = checker.build_html_report(summary)
            self.assertIn(auditor.BOOTH_URL, html_out)
            self.assertIn(auditor.GUMROAD_URL, html_out)
            self.assertIn("fiio_dap_tool.exe", html_out)


if __name__ == "__main__":
    unittest.main()
