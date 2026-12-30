"""Put the archive in front of the long-term statistics of existing Home Assistant sensors.

Only hours before the sensor's first own statistic are written. For an energy meter the sum becomes
the meter reading, so the sums of the sensor's own rows, which started at 0, are raised by one fixed
amount. Counting backwards from 0 instead would leave them alone, but Home Assistant takes the sum
before the very first row as 0 and would show the whole meter as a negative yield on the first day.
"""
import csv
import datetime as dt
import json
import os
import time
from zoneinfo import ZoneInfo

URL = os.environ.get("HA_WEBSOCKET", "ws://supervisor/core/websocket")
CHUNK = 2000
HOUR = 3600
ENERGY_PER_KWH = {"Wh": 1000, "kWh": 1, "MWh": 0.001}
POWER_PER_KW = {"W": 1000, "kW": 1, "MW": 0.001}


class ImportFailed(Exception):
    pass


class HomeAssistant:
    def __init__(self):
        import websocket  # only needed, and only installed, where an import runs

        self.number = 0
        self.errors = (OSError, websocket.WebSocketException)
        try:
            self.socket = websocket.create_connection(URL, timeout=60)
            self._receive()  # auth_required
            self._send({"type": "auth", "access_token": os.environ.get("SUPERVISOR_TOKEN", "")})
            answer = self._receive()
        except self.errors as error:
            raise ImportFailed(f"Home Assistant cannot be reached: {error}") from error
        if answer.get("type") != "auth_ok":
            raise ImportFailed("Home Assistant refused the connection.")

    def _send(self, message):
        self.socket.send(json.dumps(message))

    def _receive(self):
        return json.loads(self.socket.recv())

    def call(self, command, **data):
        self.number += 1
        try:
            return self._call(command, data)
        except self.errors as error:
            raise ImportFailed(f"Connection to Home Assistant lost: {error}") from error

    def _call(self, command, data):
        self._send({"id": self.number, "type": command, **data})
        while True:
            answer = self._receive()
            if answer.get("id") == self.number and answer.get("type") == "result":
                if not answer.get("success"):
                    raise ImportFailed(f"{command}: {answer.get('error', {}).get('message')}")
                return answer.get("result")

    def metadata(self, entity):
        for item in self.call("recorder/get_statistics_metadata", statistic_ids=[entity]):
            if item["statistic_id"] == entity:
                return item
        raise ImportFailed(f"{entity} has no long-term statistics yet. Check the name; a new sensor "
                           "gets its first ones within about an hour.")

    def rows(self, meta, start, end=None, period="hour"):
        """[{start: epoch seconds, state, sum, mean}], in the unit the statistics are stored in."""
        query = {"start_time": iso(start), "statistic_ids": [meta["statistic_id"]], "period": period,
                 "types": ["state", "sum", "mean"]}
        if end is not None:
            query["end_time"] = iso(end)
        if meta.get("unit_class"):
            query["units"] = {meta["unit_class"]: meta["statistics_unit_of_measurement"]}
        found = self.call("recorder/statistics_during_period", **query).get(meta["statistic_id"], [])
        return [{**row, "start": int(row["start"] / 1000)} for row in found]


def iso(seconds):
    return dt.datetime.fromtimestamp(seconds, dt.timezone.utc).isoformat()


def read_csv(path):
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return [(row[0], float(row[1]), float(row[2])) for row in list(csv.reader(handle))[1:]]


def first_own_row(ha, meta, state_file):
    """The sensor's first own statistic. Remembered, because after an import it is not the first."""
    known = json.loads(state_file.read_text()) if state_file.exists() else {}
    remembered = known.get(meta["statistic_id"])
    if remembered:
        for row in ha.rows(meta, remembered, remembered + HOUR):
            if row["start"] == remembered:
                return row
    months = ha.rows(meta, 0, period="month")
    hours = ha.rows(meta, months[0]["start"], months[0]["start"] + 32 * 24 * HOUR) if months else []
    if not hours:
        raise ImportFailed(f"{meta['statistic_id']} has no hourly statistics yet. Try again in an hour.")
    return hours[0]


def remember(state_file, entity, start):
    known = json.loads(state_file.read_text()) if state_file.exists() else {}
    known[entity] = start
    state_file.write_text(json.dumps(known))


def day_hours(day, zone):
    """Start of every hour of a local day: 23, 24 or 25 of them."""
    first = dt.datetime.combine(day, dt.time(), zone).timestamp()
    last = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(), zone).timestamp()
    return range(int(first // HOUR * HOUR), int(last), HOUR)


def readings_by_day(daily, intervals, zone):
    """{day: {hour: [(total, power), ...]}}. A reading at 11:00 closes the hour from 10 to 11.

    A day whose readings do not add up to its yield is left out: the inverter overwrites the oldest
    ones, and the rest of such a day would look like a day without sun.
    """
    days = {}
    for stamp, total, power in intervals:
        moment = dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z").timestamp() - 1
        day = dt.datetime.fromtimestamp(moment, zone).date()
        days.setdefault(day, {}).setdefault(int(moment // HOUR * HOUR), []).append((total, power))
    for day, _, energy in daily:
        hours = days.get(dt.date.fromisoformat(day))
        if hours and sum(power for values in hours.values() for _, power in values) / 12 < 0.9 * energy - 0.1:
            del days[dt.date.fromisoformat(day)]
    return days


def meter_readings(daily, intervals, zone, before):
    """[(hour, kWh)]: hourly where there are 5-minute values, otherwise once a day at noon."""
    detailed = readings_by_day(daily, intervals, zone)
    totals = {dt.date.fromisoformat(day): total for day, total, _ in daily}
    result, last = [], None
    for day in sorted(totals.keys() | detailed.keys()):
        hours = day_hours(day, zone)
        complete = hours[-1] + HOUR <= before
        if day in detailed:
            final = max(detailed[day])
            for hour in hours:
                if hour in detailed[day]:
                    last = max(total for total, _ in detailed[day][hour])
                if hour > final and complete and day in totals:
                    last = totals[day]
                elif hour > final:
                    break
                if last is not None and hour < before:
                    result.append((hour, last))
        elif complete:
            last = totals[day]
            noon = dt.datetime.combine(day, dt.time(12), zone).timestamp()
            result.append((int(noon // HOUR * HOUR), last))
    return result


def energy_statistics(readings, own, factor):
    previous = 0
    for hour, total in readings:
        if total < previous:
            raise ImportFailed(f"The meter reading drops from {previous} to {total} kWh at {iso(hour)}. "
                               "Nothing was imported.")
        previous = total
    if readings and previous * factor > own["state"] + 0.001 * factor:
        raise ImportFailed(f"The archive ends at {previous} kWh, but the sensor starts lower, at "
                           f"{own['state'] / factor} kWh. Is this the lifetime energy sensor of the same "
                           "inverter? Nothing was imported.")
    return [{"start": iso(hour), "state": round(total * factor, 6),
             "sum": round(total * factor, 6)} for hour, total in readings]


def power_statistics(daily, intervals, zone, before, factor):
    """Hourly mean, minimum and maximum. No reading means the inverter was asleep: 0."""
    result = []
    for day, hours in sorted(readings_by_day(daily, intervals, zone).items()):
        whole = day_hours(day, zone)
        if whole[-1] + HOUR > before:
            whole = [hour for hour in whole if hour < before and hour <= max(hours)]
        for hour in whole:
            values = [power for _, power in hours.get(hour, [])]
            values += [0.0] * (12 - len(values))
            result.append({"start": iso(hour), "mean": round(sum(values) / len(values) * factor, 3),
                           "min": round(min(values) * factor, 3), "max": round(max(values) * factor, 3)})
    return result


def write(ha, meta, statistics, key):
    """Import, then read back: Home Assistant only queues the job and reports no failure later."""
    target = {"statistic_id": meta["statistic_id"], "source": meta["source"], "name": meta["name"],
              "has_sum": meta["has_sum"], "unit_of_measurement": meta["statistics_unit_of_measurement"]}
    for optional in ("mean_type", "unit_class"):
        if optional in meta:
            target[optional] = meta[optional]
    for index in range(0, len(statistics), CHUNK):
        ha.call("recorder/import_statistics", metadata=target, stats=statistics[index:index + CHUNK])

    wanted = {int(dt.datetime.fromisoformat(row["start"]).timestamp()): row[key] for row in statistics}
    missing = wanted
    for _ in range(30):
        stored = {row["start"]: row.get(key) for row in ha.rows(meta, min(wanted), max(wanted) + HOUR)}
        missing = [hour for hour, value in wanted.items()
                   if stored.get(hour) is None or abs(stored[hour] - value) > 0.01]
        if not missing:
            return
        time.sleep(float(os.environ.get("RETRY_WAIT", "2")))
    raise ImportFailed(f"{len(missing)} of {len(wanted)} values are not in the statistics of "
                       f"{meta['statistic_id']}.")


def raise_own_sums(ha, meta, own):
    """Repeatable: the amount is what is still missing, so a second import raises nothing."""
    amount = round(own["state"] - own["sum"], 6)
    if abs(amount) < 0.001:
        return
    ha.call("recorder/adjust_sum_statistics", statistic_id=meta["statistic_id"], start_time=iso(own["start"]),
            adjustment=amount, adjustment_unit_of_measurement=meta["statistics_unit_of_measurement"])
    for _ in range(30):
        row = ha.rows(meta, own["start"], own["start"] + HOUR)
        if row and abs(row[0]["sum"] - own["state"]) < 0.01:
            return
        time.sleep(float(os.environ.get("RETRY_WAIT", "2")))
    raise ImportFailed(f"The sums of {meta['statistic_id']} were not adjusted. Run the import again.")


def run(options, folder, state_file, zone_name, log):
    """Preview or import, depending on `import_mode`."""
    energy, power = options.get("energy_entity"), options.get("power_entity")
    if not energy and not power:
        raise ImportFailed("Set energy_entity, power_entity or both.")
    zone = ZoneInfo(zone_name)
    daily, intervals = read_csv(folder / "daily.csv"), read_csv(folder / "intervals.csv")
    ha, jobs = HomeAssistant(), []

    if energy:
        meta = ha.metadata(energy)
        factor = ENERGY_PER_KWH.get(meta["statistics_unit_of_measurement"])
        if not meta["has_sum"] or factor is None:
            raise ImportFailed(f"{energy} is not an energy meter in Wh, kWh or MWh.")
        own = first_own_row(ha, meta, state_file)
        readings = meter_readings(daily, intervals, zone, own["start"])
        statistics = energy_statistics(readings, own, factor)
        log(f"{energy}: own statistics start at {local(own['start'], zone)} with {own['state']} "
            f"{meta['statistics_unit_of_measurement']}")
        if statistics:
            log(f"  {len(statistics)} values from {local(readings[0][0], zone)} to "
                f"{local(readings[-1][0], zone)}, {readings[0][1]} to {readings[-1][1]} kWh")
            log(f"  {own['state'] / factor - readings[-1][1]:.3f} kWh between the archive and the "
                "sensor's first value")
            previous, years = None, {}
            for hour, total in readings:
                years[dt.datetime.fromtimestamp(hour, zone).year] = total
            for year, total in years.items():
                log(f"  {year}: {total - (readings[0][1] if previous is None else previous):.1f} kWh")
                previous = total
        jobs.append((meta, statistics, "sum", own))

    if power:
        meta = ha.metadata(power)
        factor = POWER_PER_KW.get(meta["statistics_unit_of_measurement"])
        if meta["has_sum"] or factor is None:
            raise ImportFailed(f"{power} is not a power sensor in W, kW or MW.")
        own = first_own_row(ha, meta, state_file)
        statistics = power_statistics(daily, intervals, zone, own["start"], factor)
        log(f"{power}: {len(statistics)} hourly values before {local(own['start'], zone)}")
        jobs.append((meta, statistics, "mean", own))

    if not any(statistics for _, statistics, _, _ in jobs):
        raise ImportFailed("There is nothing to import: no archived values from before the sensors' own.")
    if options["import_mode"] != "import":
        log("Preview only, nothing was changed. Set import_mode to 'import' to write these values.")
        return
    for meta, statistics, key, own in jobs:
        if statistics:
            remember(state_file, meta["statistic_id"], own["start"])
            write(ha, meta, statistics, key)
            if key == "sum":
                raise_own_sums(ha, meta, own)
            log(f"{meta['statistic_id']}: {len(statistics)} values imported and checked.")


def local(seconds, zone):
    return f"{dt.datetime.fromtimestamp(seconds, zone):%Y-%m-%d %H:%M}"
