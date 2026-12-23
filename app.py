"""Standalone retail monitoring portfolio demo. No production connections."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import csv
import io
import json
import random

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
    if site["pending"] > 0:
        add("critical", "Disk has pending sectors")
    if site["disk_temp"] >= 65:
        add("critical", "Disk temperature high")
    elif site["disk_temp"] >= 55:
        add("warning", "Disk temperature elevated")
    if site["download"] < 10 or site["latency"] >= 120:
        add("critical", "Internet quality degraded")
    elif site["download"] < 25 or site["latency"] >= 70:
        add("warning", "Internet quality reduced")
    return alerts

def dataset():
    result = []
    for index, site in enumerate(demo_sites()):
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
    writer.writerow(["branch", "region", "status", "download_mbps", "latency_ms", "disk_celsius", "alerts"])
    for s in sites:
        writer.writerow([s["name"], s["region"], s["status"], s["download"], s["latency"],
                         s["disk_temp"], "; ".join(a["message"] for a in s["alerts"])])
    return out.getvalue()

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            body, mime = (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8"
        elif self.path == "/api/sites":
            body, mime = json.dumps(dataset()).encode(), "application/json"
        elif self.path == "/report.csv":
            body, mime = csv_report(dataset()).encode(), "text/csv; charset=utf-8"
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
    print("Retail Monitor demo: http://localhost:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
