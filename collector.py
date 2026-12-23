"""Validated SQLite telemetry storage for the live monitoring mode."""
import json
import math
import sqlite3
import time


class Telemetry:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS samples (site TEXT NOT NULL, received REAL NOT NULL, data TEXT NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS samples_site_time ON samples(site, received DESC)")

    def connect(self):
        return sqlite3.connect(self.path, timeout=5)

    @staticmethod
    def validate(payload):
        if not isinstance(payload, dict):
            raise ValueError("Expected object")
        out = {}
        for key in ("name", "region"):
            value = payload.get(key)
            if not isinstance(value, str) or not value.strip() or len(value) > 80:
                raise ValueError(key)
            out[key] = value.strip()
        for key in ("camera_total", "camera_online", "pos_total", "pos_online"):
            value = payload.get(key)
            if type(value) is not int or not 0 <= value <= 10000:
                raise ValueError(key)
            out[key] = value
        for kind in ("camera", "pos"):
            if out[kind + "_online"] > out[kind + "_total"]:
                raise ValueError(kind)
        for key, maximum in (("latency", 60000), ("disk_used_percent", 100), ("disk_temp", 150), ("pending", 10**12), ("uncorrectable", 10**12), ("reallocated", 10**12), ("power_on_hours", 10**12), ("wear_percent", 1000)):
            value = payload.get(key)
            if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= maximum):
                raise ValueError(key)
            out[key] = value
        for key in ("network_ok", "smart_ok"):
            value = payload.get(key)
            if value is not None and type(value) is not bool:
                raise ValueError(key)
            out[key] = value
        kind = payload.get("disk_kind")
        if kind is not None and kind not in ("HDD", "SSD", "NVMe"):
            raise ValueError("disk_kind")
        out["disk_kind"] = kind
        return out

    def ingest(self, payload):
        data = self.validate(payload)
        now = time.time()
        with self.connect() as db:
            db.execute("INSERT INTO samples VALUES (?, ?, ?)", (data["name"], now, json.dumps(data)))
            db.execute("DELETE FROM samples WHERE received < ?", (now - 7 * 86400,))

    def latest(self):
        with self.connect() as db:
            result = []
            for (name,) in db.execute("SELECT DISTINCT site FROM samples ORDER BY site"):
                rows = db.execute("SELECT received, data FROM samples WHERE site=? ORDER BY received DESC LIMIT 24", (name,)).fetchall()
                received, latest = rows[0]
                site = json.loads(latest)
                site.update(online=time.time() - received < 180, received=received, download=None, upload=None)
                site["history"] = [{"hour": time.strftime("%H:%M", time.localtime(ts)), "latency": json.loads(data)["latency"]} for ts, data in reversed(rows)]
                if not site["online"]:
                    site["history"] = []
                    for key in ("camera_online", "pos_online", "latency", "disk_used_percent", "disk_temp", "pending", "network_ok", "smart_ok", "uncorrectable", "reallocated", "power_on_hours", "wear_percent"):
                        site[key] = None
                result.append(site)
            return result
