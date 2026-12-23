import unittest
from smart import disk_health
from agent import parse_smart
from app import dataset

class SmartTest(unittest.TestCase):
    def test_state(self):
        sites=dataset()
        self.assertEqual(sites[0]["disk_status"],"healthy")
        self.assertEqual(sites[3]["disk_status"],"critical")
        self.assertEqual(sites[4]["disk_status"],"unknown")
        self.assertEqual(disk_health({"online":True})[0],"unknown")

    def test_parse_ata(self):
        result=parse_smart({"rotation_rate":7200,"smart_status":{"passed":True},"ata_smart_attributes":{"table":[{"id":197,"raw":{"value":4}}]}})
        self.assertEqual(result["disk_kind"],"HDD")
        self.assertEqual(result["pending"],4)
        self.assertIsNone(result["uncorrectable"])
