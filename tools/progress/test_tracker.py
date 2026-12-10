# SPDX-License-Identifier: GPL-2.0-only

import json
import unittest
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urlsplit

from progress import ROOT, STATUS_DIR, load_manifest, milestones, outputs, read_manifest


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.manifest = read_manifest()

    def test_outputs_cover_the_manifest(self):
        assets = outputs(self.manifest)
        for name in ("progress.svg", "badge-solmetal.svg", "badge-milestones.svg"):
            with self.subTest(name=name):
                self.assertEqual(ET.fromstring(assets[name]).tag, "{http://www.w3.org/2000/svg}svg")
        for item in milestones(self.manifest).values():
            self.assertIn(item["label"], assets["STATUS.md"])
        self.assertIn(self.manifest["version"], assets["STATUS.md"])

    def test_all_evidence_links_are_local_files(self):
        links = outputs(self.manifest)["STATUS.md"].split("[Evidence](")[1:]
        destinations = [urlsplit(link.split(")", 1)[0]) for link in links]
        resolved = {((STATUS_DIR / unquote(link.path)).resolve(), link.fragment)
                    for link in destinations}
        for item in milestones(self.manifest).values():
            if item["status"] == "verified":
                self.assertIn("evidence", item, item["id"])
            if "evidence" not in item:
                continue
            path = ROOT / urlsplit(item["evidence"]).path
            with self.subTest(item=item["id"]):
                self.assertTrue(path.is_file(), path)
                expected = (path.resolve(), urlsplit(item["evidence"]).fragment)
                self.assertIn(expected, resolved)

    def test_rejects_duplicate_ids_and_path_traversal(self):
        first_component = self.manifest["components"][0]
        first_component["milestones"].append(first_component["milestones"][0])
        with self.assertRaisesRegex(ValueError, "duplicate id"):
            load_manifest(json.dumps(self.manifest))
        first_component["milestones"].pop()
        first_component["milestones"][0]["evidence"] = "../outside.md"
        with self.assertRaisesRegex(ValueError, "evidence"):
            load_manifest(json.dumps(self.manifest))

    def test_counts_follow_status_transitions(self):
        item = next(item for component in self.manifest["components"]
                    for item in component["milestones"] if item["status"] == "in-progress")
        before = outputs(self.manifest)
        item["status"] = "verified"
        after = outputs(self.manifest)
        self.assertNotEqual(before["badge-milestones.svg"], after["badge-milestones.svg"])
        self.assertNotEqual(before["progress.svg"], after["progress.svg"])


if __name__ == "__main__":
    unittest.main()
