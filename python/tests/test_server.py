import json
import math
import unittest

from chp.server import handle, to_json_safe


def opening_request(**overrides):
    body = {
        "stateId": "ID",
        "plantSize": "medium",
        "flowM3d": 20250,
        "codMgL": 500,
        "vsMgL": 165,
        "hrtDays": 20,
        "tempC": 35,
        "assumptions": {},
        "technologies": [
            {"id": "ice", "etaEl": 0.4, "etaTh": 0.45, "capexPerKw": 2800, "opexPerKwh": 0.0215},
            {"id": "gasTurbine", "etaEl": 0.3, "etaTh": 0.48, "capexPerKw": 3600, "opexPerKwh": 0.0185},
        ],
    }
    body.update(overrides)
    return json.dumps(body).encode("utf-8")


class ConfigRoute(unittest.TestCase):
    def test_returns_lists_bands_and_the_opening_plant(self):
        status, payload = handle("GET", "/api/config")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["states"]), 50)
        self.assertEqual([size["id"] for size in payload["plantSizes"]], ["small", "medium", "large", "massive"])
        self.assertEqual(payload["hrtMinDays"], 15)
        opening = payload["opening"]
        self.assertEqual(opening["stateId"], "ID")
        self.assertEqual(opening["feedstock"], {"flowM3d": 20250, "codMgL": 500, "vsMgL": 165})
        self.assertEqual(len(opening["technologies"]), 4)
        self.assertAlmostEqual(opening["assumptions"]["electricityPriceUsdPerKwh"], 0.0992, places=8)


class PresetsRoute(unittest.TestCase):
    def test_returns_values_that_follow_the_selection(self):
        status, payload = handle("GET", "/api/presets?state=CA&size=small&strength=strong")
        self.assertEqual(status, 200)
        self.assertEqual(payload["feedstock"], {"flowM3d": 450, "codMgL": 1000, "vsMgL": 275})
        self.assertAlmostEqual(payload["assumptions"]["vsToTs"], 275 / 375, places=10)
        self.assertAlmostEqual(payload["assumptions"]["electricityPriceUsdPerKwh"], 0.2733, places=8)
        self.assertNotIn("gasTurbine", payload["technologyCosts"])

    def test_rejects_an_unknown_state(self):
        status, payload = handle("GET", "/api/presets?state=XX&size=small&strength=strong")
        self.assertEqual(status, 400)
        self.assertIn("state", payload["error"])


class AnalyzeRoute(unittest.TestCase):
    def test_returns_analysis_with_location(self):
        status, payload = handle("POST", "/api/analyze", opening_request())
        self.assertEqual(status, 200)
        self.assertAlmostEqual(payload["qBiogasM3d"], 1732.5, places=6)
        self.assertEqual(payload["location"]["name"], "Idaho")
        self.assertEqual(payload["location"]["gasPrice"]["sector"], "commercial")
        self.assertEqual([tech["name"] for tech in payload["technologies"]], ["Internal combustion engine", "Gas turbine"])

    def test_drops_technologies_without_a_cost_band_for_the_plant_size(self):
        status, payload = handle("POST", "/api/analyze", opening_request(plantSize="small", flowM3d=450))
        self.assertEqual(status, 200)
        self.assertEqual([tech["id"] for tech in payload["technologies"]], ["ice"])

    def test_applies_assumption_overrides(self):
        _, base = handle("POST", "/api/analyze", opening_request())
        _, richer = handle("POST", "/api/analyze", opening_request(assumptions={"methaneFraction": 0.7}))
        self.assertAlmostEqual(richer["fuelKw"] / base["fuelKw"], 0.7 / 0.6, places=8)

    def test_rejects_bad_input(self):
        self.assertEqual(handle("POST", "/api/analyze", b"not json")[0], 400)
        self.assertEqual(handle("POST", "/api/analyze", opening_request(flowM3d="lots"))[0], 400)
        self.assertEqual(handle("POST", "/api/analyze", opening_request(assumptions={"theta": True}))[0], 400)
        self.assertEqual(handle("POST", "/api/analyze", opening_request(technologies=[{"id": "steam"}]))[0], 400)

    def test_unknown_route_is_404(self):
        self.assertEqual(handle("GET", "/api/nothing")[0], 404)


class JsonEncoding(unittest.TestCase):
    def test_replaces_non_finite_numbers_with_null(self):
        safe = to_json_safe({"a": math.inf, "b": [1.5, math.nan], "c": {"d": -math.inf}, "e": None})
        self.assertEqual(json.dumps(safe, allow_nan=False), '{"a": null, "b": [1.5, null], "c": {"d": null}, "e": null}')

    def test_zero_heat_demand_encodes_self_sufficiency_as_null(self):
        body = opening_request(
            tempC=25,
            assumptions={"processHeatKw": 0, "sludgeTempC": 30, "ambientTempC": 30},
        )
        _, payload = handle("POST", "/api/analyze", body)
        encoded = json.loads(json.dumps(to_json_safe(payload), allow_nan=False))
        self.assertIsNone(encoded["technologies"][0]["thermalSelfSufficiencyPct"])


if __name__ == "__main__":
    unittest.main()
