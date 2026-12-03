import unittest

import app


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.original = {k: dict(v) for k, v in app.state.items()}

    def tearDown(self):
        app.state.clear()
        app.state.update(self.original)

    def test_network_has_connected_sample_graph(self):
        graph = app.network()
        self.assertEqual(len(graph["nodes"]), 9)
        self.assertEqual(len(graph["roads"]), 18)
        route = app.dijkstra("A", "H", app.WEIGHTS)
        self.assertGreater(len(route["roads"]), 0)
        self.assertEqual(route["nodes"][0], "A")
        self.assertEqual(route["nodes"][-1], "H")

    def test_blocked_roads_are_excluded_and_reopening_restores(self):
        app.state["R02"]["blocked"] = True
        result = app.optimize({"origin":"A", "destination":"I", "seed":4, "iterations":12})
        for route in (result["dijkstra"], result["qpso"]):
            self.assertNotIn("R02", route["roads"])
            self.assertEqual(len(route["nodes"]), len(set(route["nodes"])))
        app.state["R02"]["blocked"] = False

    def test_qpso_is_reproducible_and_valid(self):
        one = app.qpso("A", "H", app.WEIGHTS, pop=12, iterations=20, seed=9)
        two = app.qpso("A", "H", app.WEIGHTS, pop=12, iterations=20, seed=9)
        self.assertEqual(one["route"]["nodes"], two["route"]["nodes"])
        self.assertEqual(one["convergence"], two["convergence"])
        self.assertEqual(one["route"]["nodes"][0], "A")
        self.assertEqual(one["route"]["nodes"][-1], "H")
        self.assertEqual(len(one["route"]["nodes"]), len(set(one["route"]["nodes"])))

    def test_objectives_are_normalized_and_weights_change(self):
        eco = app.optimize({"origin":"A","destination":"H","weights":{"time":0,"congestion":0,"fuel":1,"co2":1},"seed":6,"iterations":20})
        self.assertAlmostEqual(sum(eco["weights"].values()), 1.0)
        self.assertGreaterEqual(eco["qpso"]["fitness"], 0)
        with self.assertRaises(ValueError):
            app.optimize({"origin":"A","destination":"A"})

    def test_no_path_is_reported(self):
        for road in app.state.values(): road["blocked"] = True
        with self.assertRaises(ValueError):
            app.optimize({"origin":"A","destination":"H"})

    def test_fuel_and_co2_use_documented_assumptions(self):
        m = app.metrics(["A", "B"])
        self.assertAlmostEqual(m["fuel_l"], round(4.2*.072*(1+.38*.28),3))
        self.assertAlmostEqual(m["co2_kg"], round(m["fuel_l"]*2.31,3))


class ApiTests(unittest.TestCase):
    def test_sensor_validation(self):
        with self.assertRaises(ValueError):
            app.validate_sensor({"sensor_id":"X"})
        with self.assertRaises(ValueError):
            app.validate_sensor({"sensor_id":"X","road_id":"R01","vehicle_count":-1,"density":.72,"timestamp":"2026-12-03T10:30:00Z"})
        good = app.validate_sensor({"sensor_id":"X","road_id":"R01","vehicle_count":18,"density":.72,"timestamp":"2026-12-03T10:30:00Z"})
        self.assertEqual(good["density"], .72)


if __name__ == "__main__":
    unittest.main()
