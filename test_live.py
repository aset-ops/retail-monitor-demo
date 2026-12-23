import json
import os
import tempfile
import threading
import unittest
import urllib.request
from urllib.error import HTTPError
from app import Handler, ThreadingHTTPServer
from collector import Telemetry
from agent import collect, send

class LiveTests(unittest.TestCase):
    def test_agent_to_http_to_database(self):
        with tempfile.TemporaryDirectory() as folder:
            class Live(Handler):
                mode = "live"
                token = "test-token-for-local"
                telemetry = Telemetry(os.path.join(folder, "test.db"))
            server = ThreadingHTTPServer(("127.0.0.1", 0), Live)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                endpoint = {"host": "127.0.0.1", "port": server.server_port}
                payload = collect({"site": "Integration lab", "network_probe": endpoint, "pos": [endpoint]})
                self.assertTrue(payload["network_ok"])
                self.assertEqual(payload["pos_online"], 1)
                with self.assertRaises(HTTPError) as denied:
                    send(base, "incorrect", payload)
                self.assertEqual(denied.exception.code, 401)
                with self.assertRaises(HTTPError) as invalid:
                    send(base, Live.token, {"name": "bad"})
                self.assertEqual(invalid.exception.code, 400)
                send(base, Live.token, payload)
                data = json.load(urllib.request.urlopen(base + "/api/sites"))
                self.assertEqual(data["mode"], "live")
                self.assertEqual(data["sites"][0]["status"], "healthy")
                self.assertEqual(data["sites"][0]["pos_online"], 1)
            finally:
                server.shutdown()
                server.server_close()

if __name__ == "__main__":
    unittest.main()
