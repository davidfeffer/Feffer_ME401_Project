import unittest

from chp.data import (
    HRT_BAND,
    KWH_PER_MMBTU,
    M3_PER_MGD,
    MMBTU_PER_MCF,
    OLR_BAND,
    OPENING_HRT_DAYS,
    OPENING_PLANT_SIZE,
    OPENING_STATE_ID,
    OPENING_STRENGTH,
    OPENING_TEMP_C,
    STATE_CLIMATES,
    STATE_ELECTRICITY_RATES,
    climate_assumptions,
    commercial_usd_per_kwh,
    cost_band,
    costs_at_midpoint,
    default_assumptions,
    gas_price_for_size,
    heat_price_usd_per_kwh,
    presets,
    state_climate,
    technologies_for_size,
)
from chp.model import (
    analyze,
    digester_efficiency,
    electricity_intensity_kwh_per_m3,
    fuel_power_kw,
    sludge_flow_m3d,
)

FEEDSTOCK = presets(OPENING_STATE_ID, OPENING_PLANT_SIZE, OPENING_STRENGTH)["feedstock"]
ASSUMPTIONS = default_assumptions()
TECHNOLOGIES = technologies_for_size(OPENING_PLANT_SIZE)


def plant(hrt_days=OPENING_HRT_DAYS, temp_c=OPENING_TEMP_C):
    return {**FEEDSTOCK, "hrtDays": hrt_days, "tempC": temp_c}


def run(assumptions=None, technologies=None, size="medium", **plant_args):
    return analyze(plant(**plant_args), assumptions or ASSUMPTIONS, technologies or TECHNOLOGIES, size)


def tech_by_id(result, tech_id):
    return next(tech for tech in result["technologies"] if tech["id"] == tech_id)


class FuelPowerUnits(unittest.TestCase):
    def test_converts_mj_per_day_to_kw(self):
        self.assertAlmostEqual(fuel_power_kw(864, 10), 100, places=8)


class OpeningPlant(unittest.TestCase):
    def test_links_residence_time_to_volume_through_sludge_flow(self):
        q_sludge = sludge_flow_m3d(FEEDSTOCK["flowM3d"], FEEDSTOCK["vsMgL"], ASSUMPTIONS)
        result = run()
        self.assertAlmostEqual(result["volumeM3"], OPENING_HRT_DAYS * q_sludge, places=6)
        self.assertAlmostEqual(result["hrtDays"], 20, places=6)
        self.assertEqual(HRT_BAND["min"], 15)
        self.assertTrue(result["recommendation"]["hrtInBand"])
        self.assertAlmostEqual(
            result["mSolidsKgD"],
            FEEDSTOCK["flowM3d"] * (FEEDSTOCK["vsMgL"] / 1000 / ASSUMPTIONS["vsToTs"]),
            places=6,
        )
        self.assertAlmostEqual(
            result["olrKgCodPerM3d"],
            FEEDSTOCK["flowM3d"] * (FEEDSTOCK["codMgL"] / 1000) * ASSUMPTIONS["codToDigester"]
            / result["volumeM3"],
            places=6,
        )
        self.assertAlmostEqual(
            result["qCh4M3d"],
            FEEDSTOCK["flowM3d"]
            * (FEEDSTOCK["codMgL"] / 1000)
            * ASSUMPTIONS["codToDigester"]
            * result["etaDig"]
            * ASSUMPTIONS["yCh4M3PerKg"],
            places=4,
        )

    def test_applies_each_opening_efficiency_to_the_same_fuel(self):
        result = run()
        ice = tech_by_id(result, "ice")
        fuel_cell = tech_by_id(result, "fuelCell")
        self.assertAlmostEqual(ice["pElKw"], result["fuelKw"] * 0.4, places=6)
        self.assertAlmostEqual(ice["qRecKw"], result["fuelKw"] * 0.45, places=6)
        self.assertAlmostEqual(fuel_cell["qRecKw"], result["fuelKw"] * 0.34, places=6)
        self.assertGreater(fuel_cell["pElKw"], ice["pElKw"])
        self.assertLess(fuel_cell["qRecKw"], ice["qRecKw"])
        self.assertGreater(ice["npvUsd"], 0)

    def test_selects_highest_npv_among_technologies_that_cover_heat(self):
        result = run()
        covering = [
            tech
            for tech in result["technologies"]
            if tech["thermalDeficitKw"] <= 0 and not (tech["id"] == "gasTurbine" and tech["pElKw"] < 500)
        ]
        self.assertGreater(len(covering), 0)
        best_npv = max(tech["npvUsd"] for tech in covering)
        self.assertAlmostEqual(result["recommendation"]["npvUsd"], best_npv, places=4)
        self.assertEqual(result["recommendation"]["regime"], "Mesophilic")
        self.assertTrue(result["recommendation"]["hrtInBand"])
        self.assertGreater(result["olrKgCodPerM3d"], OLR_BAND["min"])
        self.assertLess(result["olrKgCodPerM3d"], OLR_BAND["max"])
        self.assertTrue(result["recommendation"]["olrInBand"])

    def test_returns_values_the_equations_panel_shows(self):
        result = run()
        self.assertAlmostEqual(result["codKgM3"], 0.5, places=10)
        self.assertAlmostEqual(result["vsKgM3"], 0.165, places=10)
        self.assertAlmostEqual(result["kHrt"], result["kPerDay"] * result["hrtDays"], places=10)
        self.assertAlmostEqual(result["yBiogasM3PerKg"], 0.35 / 0.6, places=10)
        self.assertEqual(result["operatingHoursPerYear"], 8059)


class OrganicLoading(unittest.TestCase):
    def test_loads_the_digester_with_the_cod_routed_to_it(self):
        half = run()
        whole = run({**ASSUMPTIONS, "codToDigester": 1})
        self.assertAlmostEqual(whole["olrKgCodPerM3d"], half["olrKgCodPerM3d"] * 2, places=6)
        self.assertAlmostEqual(half["deltaCodKgM3"], (FEEDSTOCK["codMgL"] / 1000) * 0.5, places=6)


class DigesterResponse(unittest.TestCase):
    def test_raises_efficiency_and_heat_demand_from_35_to_55_c(self):
        mesophilic = run()
        thermophilic = run(temp_c=55)
        self.assertEqual(thermophilic["regime"], "Thermophilic")
        self.assertGreater(thermophilic["etaDig"], mesophilic["etaDig"])
        self.assertGreater(thermophilic["qDemandKw"], mesophilic["qDemandKw"])
        self.assertGreater(thermophilic["sensibleHeatKw"], mesophilic["sensibleHeatKw"])

    def test_lengthens_residence_time_with_volume_and_increases_tank_loss(self):
        at20 = run()
        at30 = run(hrt_days=30)
        self.assertAlmostEqual(at30["volumeM3"] / at20["volumeM3"], 1.5, places=6)
        self.assertAlmostEqual(at30["hrtDays"], 30, places=6)
        self.assertGreater(at30["etaDig"], at20["etaDig"])
        self.assertGreater(at30["tankLossKw"], at20["tankLossKw"])

    def test_drops_efficiency_to_zero_outside_the_temperature_window(self):
        self.assertEqual(digester_efficiency(10, 20, ASSUMPTIONS), 0)
        self.assertAlmostEqual(digester_efficiency(35, 20, ASSUMPTIONS), 0.72 * (4.4 / 5.4), places=6)


class MethaneAndIntensity(unittest.TestCase):
    def test_scales_methane_volume_and_fuel_power_with_methane_percent(self):
        at60 = run()
        at70 = run({**ASSUMPTIONS, "methaneFraction": 0.7})
        self.assertAlmostEqual(at70["qCh4M3d"] / at60["qCh4M3d"], 0.7 / 0.6, places=6)
        self.assertAlmostEqual(at70["fuelKw"] / at60["fuelKw"], 0.7 / 0.6, places=6)
        self.assertAlmostEqual(at70["qBiogasM3d"], at60["qBiogasM3d"], places=6)

    def test_intensity_steps_between_5_and_50_mgd(self):
        self.assertAlmostEqual(electricity_intensity_kwh_per_m3(4 * M3_PER_MGD), 0.6, places=8)
        self.assertAlmostEqual(electricity_intensity_kwh_per_m3(5 * M3_PER_MGD), 0.6, places=8)
        self.assertAlmostEqual(electricity_intensity_kwh_per_m3(50 * M3_PER_MGD), 0.3, places=8)
        self.assertAlmostEqual(electricity_intensity_kwh_per_m3(80 * M3_PER_MGD), 0.3, places=8)
        self.assertAlmostEqual(electricity_intensity_kwh_per_m3(27.5 * M3_PER_MGD), 0.45, places=8)
        opening = run()
        self.assertAlmostEqual(
            opening["electricityIntensityKwhPerM3"],
            electricity_intensity_kwh_per_m3(FEEDSTOCK["flowM3d"]),
            places=8,
        )
        self.assertAlmostEqual(
            opening["pDemandKw"],
            FEEDSTOCK["flowM3d"] * opening["electricityIntensityKwhPerM3"] / 24,
            places=6,
        )


class StateElectricityPrices(unittest.TestCase):
    def test_lists_50_states_alphabetically_with_commercial_rates(self):
        self.assertEqual(len(STATE_ELECTRICITY_RATES), 50)
        names = [state["name"] for state in STATE_ELECTRICITY_RATES]
        self.assertEqual(sorted(names), names)
        self.assertAlmostEqual(commercial_usd_per_kwh("HI"), 0.4805, places=6)
        self.assertAlmostEqual(commercial_usd_per_kwh("ND"), 0.0802, places=6)
        self.assertAlmostEqual(commercial_usd_per_kwh("WY"), 0.1001, places=6)
        self.assertAlmostEqual(
            ASSUMPTIONS["electricityPriceUsdPerKwh"], commercial_usd_per_kwh(OPENING_STATE_ID), places=8
        )

    def test_raises_npv_when_the_commercial_rate_is_higher(self):
        hawaii = run({**ASSUMPTIONS, "electricityPriceUsdPerKwh": commercial_usd_per_kwh("HI")})
        dakota = run({**ASSUMPTIONS, "electricityPriceUsdPerKwh": commercial_usd_per_kwh("ND")})
        self.assertGreater(tech_by_id(hawaii, "ice")["npvUsd"], tech_by_id(dakota, "ice")["npvUsd"])


class StateClimateAndHeatPrice(unittest.TestCase):
    def test_opens_on_idaho(self):
        idaho = state_climate("ID")
        self.assertEqual(len(STATE_CLIMATES), 50)
        self.assertEqual(OPENING_STATE_ID, "ID")
        self.assertEqual(ASSUMPTIONS["ambientTempC"], 6.9)
        self.assertAlmostEqual(ASSUMPTIONS["gridEfKgPerKwh"], 0.06, places=6)
        self.assertAlmostEqual(
            ASSUMPTIONS["heatPriceUsdPerKwh"], heat_price_usd_per_kwh(idaho["commercial"]["usdPerMcf"]), places=8
        )
        self.assertEqual(idaho["commercial"], {"usdPerMcf": 6.51, "year": 2025})
        self.assertAlmostEqual(heat_price_usd_per_kwh(8.22), 8.22 / MMBTU_PER_MCF / KWH_PER_MMBTU, places=10)
        for key, value in climate_assumptions("ID", "medium").items():
            self.assertEqual(ASSUMPTIONS[key], value)

    def test_uses_the_2024_price_when_2025_is_not_published(self):
        self.assertEqual(
            gas_price_for_size("ME", "medium"), {"usdPerMcf": 14.55, "year": 2024, "sector": "commercial"}
        )
        self.assertEqual(
            gas_price_for_size("WY", "large"), {"usdPerMcf": 4.73, "year": 2024, "sector": "industrial"}
        )

    def test_prices_heat_from_industrial_gas_for_large_plants(self):
        commercial = climate_assumptions("CA", "medium")["heatPriceUsdPerKwh"]
        industrial = climate_assumptions("CA", "large")["heatPriceUsdPerKwh"]
        self.assertAlmostEqual(commercial, heat_price_usd_per_kwh(16.56), places=8)
        self.assertAlmostEqual(industrial, heat_price_usd_per_kwh(13.06), places=8)
        self.assertLess(industrial, commercial)
        self.assertAlmostEqual(climate_assumptions("CA", "massive")["heatPriceUsdPerKwh"], industrial, places=8)
        self.assertEqual(state_climate("AK")["ambientC"], -3)
        self.assertEqual(state_climate("VT")["co2GramsPerKwh"], 1)


class Economics(unittest.TestCase):
    def test_negative_npv_and_no_payback_when_savings_cannot_cover_cost(self):
        expensive = [
            {**tech, "capexPerKw": 1_000_000} if tech["id"] == "ice" else tech for tech in TECHNOLOGIES
        ]
        no_revenue = {**ASSUMPTIONS, "electricityPriceUsdPerKwh": 0, "heatPriceUsdPerKwh": 0}
        result = run(no_revenue, expensive)
        for tech in result["technologies"]:
            self.assertLess(tech["npvUsd"], 0)
            self.assertIsNone(tech["paybackYears"])
        self.assertIn("does not close", result["recommendation"]["reason"].lower())

    def test_flags_a_gas_turbine_below_500_kw_and_does_not_recommend_it(self):
        result = run(size="medium")
        turbine = tech_by_id(result, "gasTurbine")
        self.assertLess(turbine["pElKw"], 500)
        self.assertIn("500", turbine["warning"])
        self.assertIn("not recommended", turbine["warning"].lower())
        self.assertNotEqual(result["recommendation"]["technologyId"], "gasTurbine")

    def test_reports_infinite_self_sufficiency_when_heat_demand_is_zero(self):
        cold = {**ASSUMPTIONS, "processHeatKw": 0, "sludgeTempC": 30, "ambientTempC": 30}
        result = run(cold, temp_c=25)
        self.assertEqual(result["qDemandKw"], 0)
        self.assertEqual(tech_by_id(result, "ice")["thermalSelfSufficiencyPct"], float("inf"))


class ScaleCosts(unittest.TestCase):
    def test_opens_at_the_middle_of_the_medium_cost_ranges(self):
        self.assertEqual(costs_at_midpoint("ice", "medium"), {"capexPerKw": 2800, "opexPerKwh": 0.0215})
        self.assertEqual(costs_at_midpoint("microturbine", "medium"), {"capexPerKw": 3400, "opexPerKwh": 0.0165})
        self.assertEqual(costs_at_midpoint("gasTurbine", "medium"), {"capexPerKw": 3600, "opexPerKwh": 0.0185})
        self.assertEqual(costs_at_midpoint("fuelCell", "medium"), {"capexPerKw": 7250, "opexPerKwh": 0.0375})
        for tech in TECHNOLOGIES:
            costs = costs_at_midpoint(tech["id"], "medium")
            self.assertEqual(tech["capexPerKw"], costs["capexPerKw"])
            self.assertEqual(tech["opexPerKwh"], costs["opexPerKwh"])

    def test_publishes_no_cost_for_small_gas_turbine_or_massive_microturbine(self):
        self.assertIsNone(cost_band("gasTurbine", "small"))
        self.assertIsNone(cost_band("microturbine", "massive"))
        self.assertIsNotNone(cost_band("microturbine", "large"))
        self.assertIsNotNone(cost_band("gasTurbine", "large"))

    def test_keeps_a_large_plant_microturbine_and_does_not_recommend_it(self):
        cheap_micro = [
            {**tech, "capexPerKw": 0, "opexPerKwh": 0}
            if tech["id"] == "microturbine"
            else {**tech, "capexPerKw": 1_000_000}
            for tech in TECHNOLOGIES
        ]
        result = run(technologies=cheap_micro, size="large")
        micro = tech_by_id(result, "microturbine")
        self.assertIn("not recommended", micro["warning"].lower())
        others = [tech["npvUsd"] for tech in result["technologies"] if tech["id"] != "microturbine"]
        self.assertGreater(micro["npvUsd"], max(others))
        self.assertNotEqual(result["recommendation"]["technologyId"], "microturbine")


if __name__ == "__main__":
    unittest.main()
