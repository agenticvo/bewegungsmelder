import sys
import unittest
from datetime import datetime, timezone
from unittest import mock

with mock.patch.dict(sys.modules, {"vercel": mock.MagicMock()}):
    from api.scan import due


class Due(unittest.TestCase):
    def check(self, scanned_at, now):
        return due(scanned_at, datetime.fromisoformat(now).replace(tzinfo=timezone.utc))

    def test_scheduled_run_scans_even_after_an_afternoon_scan(self):
        self.assertTrue(self.check("2026-12-29T14:38:39+01:00", "2026-12-30T04:00:00"))

    def test_only_one_scan_per_day(self):
        self.assertFalse(self.check("2026-12-30T05:00:01+01:00", "2026-12-30T04:01:00"))
        self.assertFalse(self.check("2026-12-30T05:00:01+01:00", "2026-12-31T03:59:59"))
        self.assertTrue(self.check("2026-12-30T05:00:01+01:00", "2026-12-31T04:00:00"))
