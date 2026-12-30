"""Runs the program against a stand-in for SBFspot. No inverter, no Bluetooth, no container."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROGRAM = Path(__file__).parents[1] / "rootfs/usr/bin/sbfspot-archive"

FAKE = r'''#!/usr/bin/env python3
import datetime as dt, os, sys
from pathlib import Path
args = {a[:3]: a[3:] for a in sys.argv[1:] if a[:3] in ("-am", "-ad")}
cfg = Path(next(a for a in sys.argv if a.startswith("-cfg"))[4:])
conf = dict(l.split("=", 1) for l in cfg.read_text().splitlines())
assert conf["SynchTime"] == "0" and "-settime" not in sys.argv
assert cfg.stat().st_mode & 0o077 == 0
calls = Path(os.environ["CALLS"]); n = len(calls.read_text()) if calls.exists() else 0
calls.write_text("x" * (n + 1))
print(os.environ.get("SAY", ""))
if os.environ.get("EXIT"): sys.exit(int(os.environ["EXIT"]))
start = dt.datetime.strptime(next(a for a in sys.argv if a.startswith("-startdate:"))[11:], "%Y%m%d").date()
out = Path(conf["OutputPath"]); out.mkdir(parents=True, exist_ok=True)
oldest = dt.date.fromisoformat(os.environ.get("OLDEST", "2026-01-01"))
y, m = start.year, start.month
for i in range(int(args["-am"])):
    if dt.date(y, m, 1) >= oldest and not (os.environ.get("DROP") == f"{y}-{m:02}" and n == 0):
        (out / f"archive-{y}{m:02}.csv").write_text(f"{y}-{m:02}-01;100.000;1.000\n{y}-{m:02}-02;102.500;2.500\n")
    y, m = (y, m - 1) if m > 1 else (y - 1, 12)
code = 0
for i in range(int(args["-ad"])):
    d = start - dt.timedelta(days=i)
    code = 0 if d >= oldest else 251
    if d >= oldest:
        (out / f"archive-{d:%Y%m%d}.csv").write_text(f"{d}T12:00:00+0100;100.000;1.200\n")
sys.exit(code)
'''


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        (self.dir / "SBFspot").write_text(FAKE)
        (self.dir / "SBFspot").chmod(0o755)
        (self.dir / "date_time_zonespec.csv").write_text('"Europe/Berlin","CET"\n')

    def run_program(self, env=None, **options):
        defaults = {"bt_address": "00:11:22:33:44:55", "password": "secret-pw", "daily_months": 0,
                    "interval_days": 0, "start_date": "2026-12-30", "print_data": True, "debug": False}
        (self.dir / "options.json").write_text(json.dumps({**defaults, **options}))
        result = subprocess.run([sys.executable, str(PROGRAM)], capture_output=True, text=True, env={
            **os.environ, "TZ": "Europe/Berlin", "OPTIONS_FILE": str(self.dir / "options.json"),
            "SBFSPOT_BIN": str(self.dir / "SBFspot"), "OUTPUT_DIR": str(self.dir / "out"),
            "CALLS": str(self.dir / "calls"), "RETRY_WAIT": "0", **(env or {})})
        self.assertNotIn("secret-pw", result.stdout + result.stderr)
        return result

    def lines(self, name):
        return (self.dir / "out" / name).read_text().splitlines()

    def calls(self):
        return len((self.dir / "calls").read_text())

    def test_one_month(self):
        result = self.run_program(daily_months=1)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.lines("daily.csv"),
                         ["date,total_kwh,day_kwh", "2026-12-01,100.000,1.000", "2026-12-02,102.500,2.500"])
        self.assertIn("DATA daily 2026-12 01=100.000 02=102.500", result.stdout)

    def test_stops_at_the_end_of_the_archive(self):
        result = self.run_program(env={"OLDEST": "2025-01-01"}, daily_months=300)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.lines("daily.csv")), 1 + 24 * 2)
        self.assertEqual(self.calls(), 1 + 1 + 3)

    def test_missing_month_is_read_again(self):
        result = self.run_program(env={"DROP": "2026-11"}, daily_months=3)
        self.assertEqual(self.calls(), 2)
        self.assertIn("2026-11-01,100.000,1.000", self.lines("daily.csv"), result.stdout)

    def test_intervals_across_the_archive_edge(self):
        result = self.run_program(env={"OLDEST": "2026-12-25"}, interval_days=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.lines("intervals.csv")), 1 + 6)
        self.assertIn("DATA interval 2026-12-30 12:00:00+0100=100.000", result.stdout)

    def test_later_run_keeps_earlier_months(self):
        self.run_program(daily_months=1, start_date="2026-10-31")
        self.run_program(daily_months=1)
        self.assertEqual([line[:7] for line in self.lines("daily.csv")[1:]],
                         ["2026-10", "2026-10", "2026-12", "2026-12"])

    def test_connection_failure(self):
        result = self.run_program(env={"EXIT": "1"}, daily_months=1)
        self.assertEqual(result.returncode, 1)
        self.assertIn("another Bluetooth master", result.stdout)
        self.assertEqual(self.calls(), 3)

    def test_wrong_password_is_tried_once(self):
        say = "CRITICAL: Logon failed. Check 'USER' Password"
        result = self.run_program(env={"EXIT": "1", "SAY": say}, daily_months=1)
        self.assertEqual(result.returncode, 1)
        self.assertIn("rejected the user password", result.stdout)
        self.assertEqual(self.calls(), 1)

    def test_missing_address(self):
        self.assertEqual(self.run_program(bt_address="").returncode, 1)
        self.assertFalse((self.dir / "calls").exists())


if __name__ == "__main__":
    unittest.main()
