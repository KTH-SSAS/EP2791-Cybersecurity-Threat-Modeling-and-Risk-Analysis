"""
Tests for the YACRAF Modeler service (import, calculation, REST API safety).

Run with the tool's Python, from anywhere:
    YACRAF-Calculator-Tool/.venv/bin/python -m unittest YACRAF-Modeler/server/test_service.py -v

The import tests read the bundled example_single save but never write to it.
"""
import http.client
import json
import os
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yacraf_core as core  # noqa: E402
import yacraf_worker as worker  # noqa: E402
import server  # noqa: E402

TINY_MODEL = {"nodes": [
    {"id": "a", "type": "attacker", "f": {"name": "A", "skill": 6, "resources": 6, "sponsorship": 6}},
    {"id": "b", "type": "abuse", "f": {"name": "B", "useTC": True, "woo": 6, "peoa": 6, "pbos": 6, "rt": 6,
                                       "atr": 4, "pd": 4, "cfcd": 4, "effort": "10 / 20 / 30"}},
    {"id": "e", "type": "event", "f": {"name": "E", "gate": "ROOT", "ld": "5 / 10 / 20"}},
    {"id": "l", "type": "loss", "f": {"name": "L", "lm": "10 / 20 / 40"}},
    {"id": "r", "type": "actor", "f": {"name": "R"}}],
    "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "e"}, {"from": "b", "to": "l"}, {"from": "l", "to": "r"}]}


class TestConversionHelpers(unittest.TestCase):
    def test_distribution_shorthand_becomes_tool_syntax(self):
        self.assertEqual(worker.normalize_distribution("1 / 2 / 4"), "triangular / 1 / 2 / 4")
        self.assertEqual(worker.normalize_distribution("1 / 3"), "uniform / 1 / 3")
        self.assertEqual(worker.normalize_distribution("7"), "7")
        self.assertEqual(worker.normalize_distribution("Triangle / 1 / 2 / 3"), "triangular / 1 / 2 / 3")
        self.assertEqual(worker.normalize_distribution("2 + exp / 4"), "2 + exponential / 4")
        self.assertEqual(worker.normalize_distribution(""), "0")

    def test_validate_model_reports_bad_edges_and_types(self):
        self.assertEqual(core.validate_model(TINY_MODEL), [])
        bad = {"nodes": [{"id": "x", "type": "actor"}, {"id": "y", "type": "robot"}],
               "edges": [{"from": "x", "to": "missing"}]}
        problems = core.validate_model(bad)
        self.assertTrue(any("robot" in p for p in problems))
        self.assertTrue(any("edges[0]" in p for p in problems))

    def test_save_names_cannot_be_paths(self):
        for name in ("../etc", "a/b", "", ".hidden"):
            with self.assertRaises(core.YacrafError):
                core.check_save_name(name)


class TestToolEngine(unittest.TestCase):
    def test_tiny_model_matches_the_formulas(self):
        r = core.calculate_model(TINY_MODEL, seed=5)["results"]
        self.assertAlmostEqual(r["a"]["TC"], 6.0)
        self.assertAlmostEqual(r["b"]["PoC"], 0.1 * (6 + 6) / 2)
        self.assertAlmostEqual(r["b"]["PoA"], 0.1 * (6 + 6 + 6 + 4 + (10 - 4) + (10 - 4)) / 6)  # AtR unscaled (fix-atr-scalar)
        self.assertAlmostEqual(r["b"]["TEP"], r["b"]["PoC"] * r["b"]["PoA"])
        self.assertAlmostEqual(r["l"]["LP"], r["b"]["TEP"] * r["b"]["PoS"], places=6)

    def test_bundled_save_import_keeps_structure_and_results(self):
        imported = core.import_save("example_single", seed=1)
        model, results = imported["model"], imported["results"]
        self.assertEqual(imported["warnings"], [])
        types = [n["type"] for n in model["nodes"]]
        self.assertEqual(types.count("abuse"), 2)
        self.assertEqual(types.count("attacker"), 2)
        self.assertEqual(types.count("event"), 15)
        self.assertEqual(types.count("defense"), 5)
        self.assertEqual(types.count("loss"), 2)
        self.assertEqual(types.count("actor"), 2)
        self.assertEqual(core.validate_model(model), [])
        # Recalculating the imported model gives the same Threat Event Probability exactly and
        # the same Probability of Success within Monte Carlo noise.
        again = core.calculate_model(model, seed=2, samples=50000)["results"]
        for n in model["nodes"]:
            if n["type"] == "abuse":
                self.assertAlmostEqual(results[n["id"]]["TEP"], again[n["id"]]["TEP"], places=9)
                self.assertAlmostEqual(results[n["id"]]["PoS"], again[n["id"]]["PoS"], delta=0.025)


class TestRestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=300)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, json.loads(data) if data.startswith(b"{") else data

    def test_health_saves_and_openapi(self):
        self.assertEqual(self.request("GET", "/api/health")[0], 200)
        status, saves = self.request("GET", "/api/saves")
        self.assertIn("example_single", [s["name"] for s in saves["saves"]])
        status, spec = self.request("GET", "/openapi.json")
        self.assertIn("/api/calculate", spec["paths"])

    def test_calculate_endpoint(self):
        status, data = self.request("POST", "/api/calculate", json.dumps({"model": TINY_MODEL, "seed": 1}),
                                    {"Content-Type": "application/json"})
        self.assertEqual(status, 200)
        self.assertAlmostEqual(data["results"]["a"]["TC"], 6.0)

    def test_requests_from_other_hosts_and_forms_are_refused(self):
        self.assertEqual(self.request("GET", "/api/health", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.request("POST", "/api/calculate", "model=1",
                                      {"Content-Type": "application/x-www-form-urlencoded"})[0], 400)
        self.assertEqual(self.request("GET", "/api/saves/..%2Fx/import")[0], 400)


if __name__ == "__main__":
    unittest.main()
