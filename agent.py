"""Run on an authorized host. Collect real measurements and report to Retail Monitor."""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
import urllib.request
from urllib.parse import urlsplit


def probe(endpoint):
    start = time.monotonic()
    try:
        with socket.create_connection((endpoint["host"], int(endpoint["port"])), timeout=3):
            return {"reachable": True, "ms": round((time.monotonic() - start) * 1000, 1)}
    except OSError:
        return {"reachable": False, "ms": None}


def read_smart(device):
    if not device or not shutil.which("smartctl"):
        return None, None, None
    try:
        p = subprocess.run(["smartctl", "-j", "-H", "-A", "--", device],
                           capture_output=True, text=True, timeout=15, check=False)
        data = json.loads(p.stdout)
        temp = data.get("temperature", {}).get("current")
        health = data.get("smart_status", {}).get("passed")
        attrs = data.get("ata_smart_attributes", {}).get("table", [])
        pending = next((a.get("raw", {}).get("value") for a in attrs if a.get("id") == 197), None)
        return temp, pending, health
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError):
        return None, None, None


def collect(config):
    usage = shutil.disk_usage(config.get("disk_path", "."))
    cameras = [probe(x) for x in config.get("cameras", [])]
    pos = [probe(x) for x in config.get("pos", [])]
    link = probe(config["network_probe"]) if config.get("network_probe") else {}
    temp, pending, smart_ok = read_smart(config.get("smart_device"))
    return {
        "name": config["site"], "region": config.get("region", "Lab"),
        "camera_total": len(cameras), "camera_online": sum(x["reachable"] for x in cameras),
        "pos_total": len(pos), "pos_online": sum(x["reachable"] for x in pos),
        "network_ok": link.get("reachable"), "latency": link.get("ms"),
        "disk_used_percent": round(100 * usage.used / usage.total, 1),
        "disk_temp": temp, "pending": pending, "smart_ok": smart_ok,
    }


def send(server, token, payload):
    url = server.rstrip("/") + "/api/ingest"
    parsed = urlsplit(url)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1")):
        raise ValueError("Use HTTPS for remote agents")
    req = urllib.request.Request(url, json.dumps(payload).encode(),
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=15) as response:
        if response.status != 200:
            raise RuntimeError(f"Server HTTP {response.status}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    token = os.environ.get("MONITOR_TOKEN")
    if not token:
        parser.error("Set MONITOR_TOKEN")
    while True:
        try:
            send(config["server"], token, collect(config))
            print("Telemetry delivered", flush=True)
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"Report failed: {type(exc).__name__}", flush=True)
            if args.once:
                raise SystemExit(1)
        if args.once:
            return
        time.sleep(max(10, int(config.get("interval", 60))))


if __name__ == "__main__":
    main()
