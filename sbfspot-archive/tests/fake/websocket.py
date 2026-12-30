"""Stands in for websocket-client and for Home Assistant's recorder, stored in a JSON file."""
import datetime as dt
import json
import os


class WebSocketException(Exception):
    pass


def seconds(text):
    return dt.datetime.fromisoformat(text).timestamp()


class create_connection:
    def __init__(self, url, timeout):
        self.path, self.queue = os.environ["RECORDER"], [{"type": "auth_required"}]

    def recv(self):
        return json.dumps(self.queue.pop(0))

    def send(self, text):
        message = json.loads(text)
        if message["type"] == "auth":
            assert message["access_token"] == "token"
            self.queue.append({"type": "auth_ok"})
            return
        with open(self.path) as handle:
            db = json.load(handle)
        result = getattr(self, message["type"].split("/")[1])(db, message)
        with open(self.path, "w") as handle:
            json.dump(db, handle)
        self.queue.append({"id": message["id"], "type": "result", "success": True, "result": result})

    def get_statistics_metadata(self, db, message):
        return [db[name]["meta"] for name in message["statistic_ids"] if name in db]

    def statistics_during_period(self, db, message):
        name = message["statistic_ids"][0]
        end = seconds(message["end_time"]) if "end_time" in message else float("inf")
        rows = [{"start": int(key), **row} for key, row in db[name]["rows"].items()]
        rows = sorted((r for r in rows if seconds(message["start_time"]) <= r["start"] < end),
                      key=lambda r: r["start"])
        if message["period"] == "month":
            rows = [{**r, "start": dt.datetime.fromtimestamp(r["start"], dt.timezone.utc).replace(
                day=1, hour=0).timestamp()} for r in rows[:1]]
        return {name: [{**r, "start": r["start"] * 1000} for r in rows]}

    def adjust_sum_statistics(self, db, message):
        for key, row in db[message["statistic_id"]]["rows"].items():
            if int(key) >= seconds(message["start_time"]):
                row["sum"] = round(row["sum"] + message["adjustment"], 6)

    def import_statistics(self, db, message):
        meta = message["metadata"]
        assert meta["source"] == "recorder"
        for row in message["stats"]:
            start = dt.datetime.fromisoformat(row.pop("start"))
            assert start.tzinfo and (start.minute, start.second) == (0, 0)
            if not os.environ.get("LOSE"):
                db[meta["statistic_id"]]["rows"][str(int(start.timestamp()))] = row
