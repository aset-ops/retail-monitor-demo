import unittest
from app import dataset, evaluate, csv_report

class MonitorTest(unittest.TestCase):
    def test_unreachable_gateway_does_not_raise_false_device_alerts(self):
        offline = next(s for s in dataset() if not s["online"])
        self.assertEqual(evaluate(offline), [{"severity": "unknown", "message": "Site gateway unreachable"}])
        self.assertEqual(offline["history"], [])

    def test_classification(self):
        statuses = {s["status"] for s in dataset()}
        self.assertEqual(statuses, {"healthy", "warning", "critical", "unknown"})

    def test_csv_and_history(self):
        sites = dataset()
        self.assertEqual(len(csv_report(sites).splitlines()), len(sites) + 1)
        self.assertEqual(len(sites[0]["history"]), 24)

if __name__ == "__main__":
    unittest.main()
