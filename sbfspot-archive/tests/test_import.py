"""Runs the import against a stand-in for Home Assistant's recorder."""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).parent
PROGRAM = HERE.parent / "rootfs/usr/bin/sbfspot-archive"
ZONE = ZoneInfo("Europe/Berlin")
ENERGY, POWER = "sensor.pv_energy_total", "sensor.pv_power"


def at(text):
    return str(int(dt.datetime.fromisoformat(text).replace(tzinfo=ZONE).timestamp()))


class ImportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "date_time_zonespec.csv").write_text('"Europe/Berlin","CET"\n')
        self.daily("2010-10-23,11.667,11.667", "2010-10-24,17.821,6.154", "2026-12-29,100.000,0.350")
        self.save({ENERGY: self.sensor("energy", "kWh", {"2026-12-30T22:00": (101.0, 0), "2026-12-30T23:00": (101.0, 0),
                                                         "2026-12-31T10:00": (101.5, 0.5)}),
                   POWER: self.sensor("power", "W", {"2026-12-30T22:00": 0})})

    def sensor(self, kind, unit, rows):
        meter = kind == "energy"
        return {"meta": {"statistic_id": ENERGY if meter else POWER, "source": "recorder", "name": None,
                         "has_sum": meter, "has_mean": not meter, "mean_type": 0 if meter else 1,
                         "unit_class": kind, "statistics_unit_of_measurement": unit,
                         "display_unit_of_measurement": unit},
                "rows": {at(k): {"state": v[0], "sum": v[1]} if meter else {"mean": v} for k, v in rows.items()}}

    def daily(self, *lines):
        (self.dir / "daily.csv").write_text("\n".join(("date,total_kwh,day_kwh", *lines)) + "\n")

    def intervals(self, *lines):
        (self.dir / "intervals.csv").write_text("\n".join(("time,total_kwh,power_kw", *lines)) + "\n")

    def save(self, db):
        (self.dir / "db.json").write_text(json.dumps(db))

    def db(self):
        return json.loads((self.dir / "db.json").read_text())

    def run_program(self, mode="import", env=None, **options):
        (self.dir / "options.json").write_text(json.dumps({
            "bt_address": "", "password": "x", "daily_months": 0, "interval_days": 0, "import_mode": mode,
            "energy_entity": ENERGY, "power_entity": "", **options}))
        return subprocess.run([sys.executable, str(PROGRAM)], capture_output=True, text=True, env={
            **os.environ, "TZ": "Europe/Berlin", "PYTHONPATH": str(HERE / "fake"), "SUPERVISOR_TOKEN": "token",
            "OPTIONS_FILE": str(self.dir / "options.json"), "SBFSPOT_BIN": str(self.dir / "SBFspot"),
            "OUTPUT_DIR": str(self.dir), "STATE_FILE": str(self.dir / "state.json"),
            "RECORDER": str(self.dir / "db.json"), "RETRY_WAIT": "0", **(env or {})})

    def ok(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_preview_changes_nothing(self):
        before = self.db()
        result = self.ok(self.run_program("preview"))
        self.assertIn("3 values from 2010-10-23 12:00 to 2026-12-29 12:00", result.stdout)
        self.assertIn("1.000 kWh between", result.stdout)
        self.assertEqual(self.db(), before)
        self.assertFalse((self.dir / "state.json").exists())

    def test_joins_the_sensors_own_rows(self):
        before = self.db()[ENERGY]["rows"]
        self.ok(self.run_program())
        rows = self.db()[ENERGY]["rows"]
        self.assertEqual(rows[at("2026-12-29T12:00")], {"state": 100.0, "sum": 100.0})
        self.assertEqual(rows[at("2010-10-23T12:00")], {"state": 11.667, "sum": 11.667})
        self.assertEqual({key: rows[key] for key in before},
                         {key: {**row, "sum": row["sum"] + 101.0} for key, row in before.items()})
        self.assertEqual(len(rows), 6)

    def test_second_import_changes_nothing(self):
        self.ok(self.run_program())
        first = self.db()
        self.ok(self.run_program())
        self.assertEqual(self.db(), first)

    def test_unit_wh(self):
        db = self.db()
        db[ENERGY] = self.sensor("energy", "Wh", {"2026-12-30T22:00": (101000.0, 0)})
        self.save(db)
        self.ok(self.run_program())
        self.assertEqual(self.db()[ENERGY]["rows"][at("2026-12-29T12:00")], {"state": 100000.0, "sum": 100000.0})

    def test_five_minute_values_become_hours(self):
        self.intervals("2026-12-29T10:55:00+0100,98.100,1.200", "2026-12-29T11:00:00+0100,98.500,2.400",
                       "2026-12-29T11:05:00+0100,99.000,0.600", "2026-12-30T12:00:00+0100,100.700,1.200",
                       "2026-12-30T22:30:00+0100,101.000,0.000")
        self.ok(self.run_program())
        self.ok(self.run_program(power_entity=POWER))
        energy, power = self.db()[ENERGY]["rows"], self.db()[POWER]["rows"]
        self.assertEqual(energy[at("2026-12-29T09:00")]["state"], 17.821)
        self.assertEqual(energy[at("2026-12-29T10:00")]["state"], 98.5)
        self.assertEqual(energy[at("2026-12-29T23:00")]["state"], 100.0)
        self.assertEqual(energy[at("2026-12-30T21:00")], {"state": 100.7, "sum": 100.7})
        self.assertEqual(energy[at("2026-12-30T22:00")], {"state": 101.0, "sum": 101.0})
        self.assertEqual(power[at("2026-12-29T10:00")], {"mean": 300.0, "min": 0.0, "max": 2400.0})
        self.assertEqual(power[at("2026-12-29T03:00")], {"mean": 0.0, "min": 0.0, "max": 0.0})
        sums = [energy[key]["sum"] for key in sorted(energy, key=int)]
        self.assertEqual(sums, sorted(sums))

    def test_days_with_a_clock_change(self):
        self.daily("2026-03-28,50.000,1.000", "2026-03-29,51.000,0.100", "2026-10-25,60.000,0.100")
        self.intervals("2026-03-29T12:00:00+0200,50.500,1.000", "2026-10-25T12:00:00+0100,59.500,1.000")
        self.ok(self.run_program())
        rows = [int(key) for key in self.db()[ENERGY]["rows"]]
        days = [dt.datetime.fromtimestamp(key, ZONE).date().isoformat() for key in rows]
        self.assertEqual((days.count("2026-03-29"), days.count("2026-10-25")), (23, 25))

    def test_day_with_most_readings_overwritten_stays_daily(self):
        self.daily("2026-12-28,90.000,5.000", "2026-12-29,100.000,10.000")
        self.intervals("2026-12-28T23:55:00+0100,90.000,0.000", "2026-12-29T11:00:00+0100,95.000,60.000",
                       "2026-12-29T12:00:00+0100,100.000,60.000")
        self.ok(self.run_program(power_entity=POWER))
        self.assertIn(at("2026-12-28T12:00"), self.db()[ENERGY]["rows"])
        self.assertNotIn(at("2026-12-28T23:00"), self.db()[ENERGY]["rows"])
        self.assertNotIn(at("2026-12-28T12:00"), self.db()[POWER]["rows"])
        self.assertIn(at("2026-12-29T12:00"), self.db()[POWER]["rows"])

    def refused(self, message, **arguments):
        before = self.db()
        result = self.run_program(**arguments)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(message, result.stdout)
        self.assertEqual(self.db(), before)

    def test_falling_meter_is_refused(self):
        self.daily("2026-12-27,50.000,1.000", "2026-12-28,49.000,1.000")
        self.refused("drops from")

    def test_other_meter_is_refused(self):
        self.daily("2026-12-28,500.000,1.000")
        self.refused("Is this the lifetime energy sensor")

    def test_wrong_sensors_are_refused(self):
        self.refused("not an energy meter", energy_entity=POWER)
        self.refused("not a power sensor", energy_entity="", power_entity=ENERGY)
        self.refused("no long-term statistics", energy_entity="sensor.unknown")

    def test_nothing_before_the_sensor(self):
        self.daily("2026-12-31,101.500,0.500")
        self.refused("nothing to import")

    def test_lost_import_is_reported(self):
        self.refused("are not in the statistics", env={"LOSE": "1"})

    def test_off_and_nothing_to_read(self):
        self.refused("nothing to do", mode="off")


if __name__ == "__main__":
    unittest.main()
