import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from sync_feed import validate_policies
from testing_channels import validate_config


class AvariceTesting(unittest.TestCase):
    def test_only_reviewed_testing_source(self):
        config = json.loads((ROOT / "testing-sources.json").read_bytes())
        registration = config["plugins"]["Avarice"]
        self.assertTrue(registration["testing_only"])
        self.assertEqual(registration["repository"], "kaldigo/Avarice")
        self.assertFalse(any("Avarice" in s["plugins"] for s in json.loads((ROOT / "sources.json").read_bytes())))
        validate_config(config)
        registration["follow_source_feed"] = registration["follow_source_feed"].replace("/testing/", "/master/")
        with self.assertRaises(ValueError):
            validate_config(config)

    def test_wrong_repository_fails(self):
        with self.assertRaises(ValueError):
            validate_policies({"Avarice": dict(mode="testing-only", repository="kaldigo/Other")}, {"Avarice"})
