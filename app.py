"""Standalone retail monitoring portfolio demo. No production connections."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import csv
import io
import json
import random
import argparse
import hmac
import os
from collector import Telemetry
from smart import disk_health

STATIC = Path(__file__).parent / "static"

# Synthetic sites only. These are demonstration parameters, not a production policy.
SITES = [
    ("Branch 01", "North", True, 12, 12, 2, 2, 95, 20, 18, 43, 0),
    ("Branch 02", "North", True, 16, 14, 3, 3, 42, 14, 32, 48, 0),
    ("Branch 03", "Central", True, 8, 8, 2, 1, 8, 2, 150, 50, 0),
    ("Branch 04", "Central", True, 10, 10, 2, 2, 68, 17, 25, 69, 4),
    ("Branch 05", "South", False, 14, None, 3, None, None, None, None, None, None),
    ("Branch 06", "South", True, 18, 18, 4, 4, 100, 42, 12, 40, 0),
    ("Branch 07", "West", True, 12, 12, 2, 2, 18, 6, 82, 56, 0),
    ("Branch 08", "West", True, 9, 9, 2, 2, 86, 25, 19, 44, 0),
]

def demo_sites():
    keys = ("name", "region", "online", "camera_total", "camera_online", "pos_total",
            "pos_online", "download", "upload", "latency", "disk_temp", "pending")
    return [dict(zip(keys, row)) for row in SITES]

def evaluate(site):
    if not site["online"]:
        return [{"severity": "unknown", "message": "Site gateway unreachable"}]
    alerts = []
    def add(severity, message):
        alerts.append({"severity": severity, "message": message})
    if site["camera_online"] < site["camera_total"]:
        add("critical", f'{site["camera_total"] - site["camera_online"]} camera(s) offline')
    if site["pos_online"] < site["pos_total"]:
        add("critical", f'{site["pos_total"] - site["pos_online"]} register(s) offline')
    if site.get("smart_ok") is False:
        add("critical", "SMART health check failed")
    if site["pending"] is not None and site["pending"] > 0:
        add("critical", "Disk has pending sectors")
    if site["disk_temp"] is not None and site["disk_temp"] >= 65:
        add("critical", "Disk temperature high")
    elif site["disk_temp"] is not None and site["disk_temp"] >= 55:
        add("warning", "Disk temperature elevated")
    if site.get("disk_used_percent") is not None and site["disk_used_percent"] >= 95:
        add("critical", "Disk space critically low")
    elif site.get("disk_used_percent") is not None and site["disk_used_percent"] >= 85:
        add("warning", "Disk space running low")
    if site.get("network_ok") is False or (site["download"] is not None and site["download"] < 10) or (site["latency"] is not None and site["latency"] >= 120):
        add("critical", "Internet quality degraded")
    elif (site["download"] is not None and site["download"] < 25) or (site["latency"] is not None and site["latency"] >= 70):
        add("warning", "Internet quality reduced")
    return alerts

def dataset():
    result = []
    for index, site in enumerate(demo_sites()):
        if site["online"]:
            site.update(smart_ok=True, disk_kind="HDD", power_on_hours=8400+index*310,
                        reallocated=18 if index==3 else 0, uncorrectable=2 if index==3 else 0,
                        disk_used_percent=91 if index==3 else 36+index*4, wear_percent=None)
        health, reasons = disk_health(site)
        site.update(disk_status=health, disk_reasons=reasons)
        alerts = evaluate(site)
        status = "unknown" if not site["online"] else (
            "critical" if any(a["severity"] == "critical" for a in alerts) else
            "warning" if alerts else "healthy")
        rng = random.Random(index)
        history = [] if not site["online"] else [
            {"hour": hour, "download": round(max(0, site["download"] + rng.uniform(-4, 4)), 1)}
            for hour in range(24)]
        result.append(dict(site, alerts=alerts, status=status, history=history))
    return result

def csv_report(sites):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["branch", "region", "status", "download_mbps", "latency_ms", "disk_celsius", "disk_used_pct", "alerts"])
    for s in sites:
        writer.writerow([s["name"], s["region"], s["status"], s["download"], s["latency"],
                         s["disk_temp"], s.get("disk_used_percent"), "; ".join(a["message"] for a in s["alerts"])])
    return out.getvalue()

def live_dataset(store):
    sites = store.latest()
    for site in sites:
        site["disk_status"], site["disk_reasons"] = disk_health(site)
        site["alerts"] = evaluate(site)
        site["status"] = ("unknown" if not site["online"] else
                          "critical" if any(a["severity"] == "critical" for a in site["alerts"]) else
                          "warning" if site["alerts"] else "healthy")
    return sites

class Handler(BaseHTTPRequestHandler):
    mode = "demo"
    token = None
    telemetry = None

    def sites(self):
        return dataset() if self.mode == "demo" else live_dataset(self.telemetry)

    def do_POST(self):
        if self.path != "/api/ingest" or self.mode != "live":
            self.send_error(404)
            return
        if not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + self.token):
            self.send_error(401)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 16384:
                raise ValueError("length")
            self.telemetry.ingest(json.loads(self.rfile.read(length)))
        except (ValueError, TypeError, UnicodeDecodeError):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if self.path == "/":
            body, mime = (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8"
        elif self.path == "/smart":
            body, mime = (STATIC / "smart.html").read_bytes(), "text/html; charset=utf-8"
        elif self.path == "/api/sites":
            body, mime = json.dumps({"mode": self.mode, "sites": self.sites()}).encode(), "application/json"
        elif self.path == "/report.csv":
            body, mime = csv_report(self.sites()).encode(), "text/csv; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        if self.path == "/report.csv":
            self.send_header("Content-Disposition", 'attachment; filename="retail-monitor-report.csv"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default="monitor.db")
    args = parser.parse_args()
    if not args.demo:
        Handler.mode = "live"
        Handler.token = os.environ.get("MONITOR_TOKEN")
        if not Handler.token or len(Handler.token) < 16:
            parser.error("Set MONITOR_TOKEN to a random secret of at least 16 characters")
        Handler.telemetry = Telemetry(args.db)
    print(f"Retail Monitor ({Handler.mode}): http://localhost:{args.port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
