"""Digester, biogas, plant energy balance, and CHP economics.

Inputs and results are dictionaries with camelCase keys so they map directly onto the
TypeScript types in the UI.
"""

import math
from typing import List, Optional

from .data import (
    GAS_TURBINE_MIN_KW,
    HRT_BAND,
    M3_PER_MGD,
    METHANE_YIELD_ANCHOR,
    OLR_BAND,
)


def _non_negative(value: float) -> float:
    return max(0.0, value) if math.isfinite(value) else 0.0


def _clamp01(value: float) -> float:
    if not math.isfinite(value):
        return 0.0
    return min(1.0, max(0.0, value))


def _round_half_up(value: float) -> int:
    """JavaScript Math.round. Python's round() sends halves to the even neighbour."""
    return math.floor(value + 0.5)


def _vs_to_ts(assumptions: dict) -> float:
    return assumptions["vsToTs"] if assumptions["vsToTs"] > 0 else 0.75


def electricity_intensity_kwh_per_m3(flow_m3d: float) -> float:
    """Falls from 0.60 kWh/m³ at or below 5 MGD to 0.30 kWh/m³ at or above 50 MGD, linear between."""
    q_mgd = _non_negative(flow_m3d) / M3_PER_MGD
    if q_mgd <= 5:
        return 0.6
    if q_mgd >= 50:
        return 0.3
    return 0.6 - (0.3 * (q_mgd - 5)) / 45


def sludge_flow_m3d(flow_m3d: float, vs_mg_l: float, assumptions: dict) -> float:
    """Thickened sludge flow from influent volatile solids."""
    vs_kg_m3 = _non_negative(vs_mg_l) / 1000
    tss_kg_m3 = vs_kg_m3 / _vs_to_ts(assumptions)
    captured_kg_d = _non_negative(flow_m3d) * tss_kg_m3 * _clamp01(assumptions["solidsCapture"])
    if assumptions["thickenedKgM3"] <= 0:
        return 0.0
    return captured_kg_d / assumptions["thickenedKgM3"]


def rate_constant_per_day(temp_c: float, assumptions: dict) -> float:
    """First-order rate constant with the Arrhenius shift referenced to 35°C.

    The rate is cut off outside 15–65°C, with a linear fade in the outer 10°C and 5°C.
    """
    if not math.isfinite(temp_c):
        return 0.0
    k = assumptions["kRefPerDay"] * math.pow(assumptions["theta"], temp_c - assumptions["tRefC"])
    if temp_c < 15 or temp_c > 65:
        window = 0.0
    elif temp_c < 25:
        window = (temp_c - 15) / 10
    elif temp_c > 60:
        window = (65 - temp_c) / 5
    else:
        window = 1.0
    return max(0.0, k * window)


def digester_efficiency(temp_c: float, hrt_days: float, assumptions: dict) -> float:
    """CSTR conversion of the biodegradable fraction: η = η_bio × k·HRT / (1 + k·HRT)."""
    if hrt_days <= 0:
        return 0.0
    k = rate_constant_per_day(temp_c, assumptions)
    conversion = (k * hrt_days) / (1 + k * hrt_days)
    return _non_negative(assumptions["etaBio"]) * conversion


def digester_regime(temp_c: float) -> str:
    if 50 <= temp_c <= 60:
        return "Thermophilic"
    if 32 <= temp_c <= 42:
        return "Mesophilic"
    if 42 < temp_c < 50:
        return "Transition"
    return "Outside the usual window"


def fuel_power_kw(q_biogas_m3d: float, lhv_mj_per_m3: float) -> float:
    """1 kW sustained for a day is 86.4 MJ, so MJ/d ÷ 86.4 = kW."""
    return (_non_negative(q_biogas_m3d) * _non_negative(lhv_mj_per_m3)) / 86.4


def digester_surface_m2(volume_m3: float) -> float:
    """Cylinder with height equal to diameter: lateral wall plus both ends."""
    if volume_m3 <= 0:
        return 0.0
    diameter = ((4 * volume_m3) / math.pi) ** (1 / 3)
    return 1.5 * math.pi * diameter * diameter


def net_present_value(capex_usd: float, annual_net_usd: float, discount_rate: float, years: float) -> float:
    life = max(0, _round_half_up(years))
    if life == 0:
        return -capex_usd
    if discount_rate == 0:
        return -capex_usd + annual_net_usd * life
    factor = (1 - math.pow(1 + discount_rate, -life)) / discount_rate
    return -capex_usd + annual_net_usd * factor


def _is_large(plant_size_id: str) -> bool:
    return plant_size_id in ("large", "massive")


def _technology_warning(tech: dict, p_el_kw: float, plant_size_id: str) -> Optional[str]:
    if tech["id"] == "gasTurbine" and p_el_kw < GAS_TURBINE_MIN_KW:
        return f"A gas turbine under {GAS_TURBINE_MIN_KW} kW is not recommended."
    if tech["id"] == "microturbine" and _is_large(plant_size_id):
        return "A microturbine is not recommended for a large or massive plant."
    return None


def _can_recommend(tech: dict, plant_size_id: str) -> bool:
    if tech["pElKw"] <= 0 or not math.isfinite(tech["npvUsd"]):
        return False
    if tech["id"] == "gasTurbine" and tech["pElKw"] < GAS_TURBINE_MIN_KW:
        return False
    if tech["id"] == "microturbine" and _is_large(plant_size_id):
        return False
    return True


def evaluate_technology(
    tech: dict,
    fuel_kw: float,
    p_demand_kw: float,
    q_demand_kw: float,
    assumptions: dict,
    plant_size_id: str,
) -> dict:
    eta_el = _non_negative(tech["etaEl"])
    eta_th = _non_negative(tech["etaTh"])
    p_el_kw = fuel_kw * eta_el
    q_rec_kw = fuel_kw * eta_th
    grid_offset_pct = (p_el_kw / p_demand_kw) * 100 if p_demand_kw > 0 else 0.0
    if q_demand_kw > 0:
        thermal_self_sufficiency_pct = (q_rec_kw / q_demand_kw) * 100
    else:
        thermal_self_sufficiency_pct = math.inf if q_rec_kw > 0 else 0.0
    thermal_deficit_kw = q_demand_kw - q_rec_kw
    useful_heat_kw = min(q_rec_kw, q_demand_kw)

    hours = 8760 * _clamp01(assumptions["capacityFactor"])
    annual_elec_kwh = p_el_kw * hours
    annual_heat_kwh = useful_heat_kw * hours
    annual_savings_usd = annual_elec_kwh * _non_negative(
        assumptions["electricityPriceUsdPerKwh"]
    ) + annual_heat_kwh * _non_negative(assumptions["heatPriceUsdPerKwh"])
    annual_opex_usd = annual_elec_kwh * _non_negative(tech["opexPerKwh"])
    annual_net_usd = annual_savings_usd - annual_opex_usd
    capex_usd = _non_negative(tech["capexPerKw"]) * p_el_kw
    payback_years = capex_usd / annual_net_usd if annual_net_usd > 0 else None
    npv_usd = net_present_value(
        capex_usd, annual_net_usd, assumptions["discountRate"], assumptions["projectLifeYears"]
    )
    co2_offset_tonne_per_year = (annual_elec_kwh * _non_negative(assumptions["gridEfKgPerKwh"])) / 1000

    return {
        "id": tech["id"],
        "name": tech["name"],
        "etaEl": eta_el,
        "etaTh": eta_th,
        "capexPerKw": _non_negative(tech["capexPerKw"]),
        "opexPerKwh": _non_negative(tech["opexPerKwh"]),
        "pElKw": p_el_kw,
        "qRecKw": q_rec_kw,
        "gridOffsetPct": grid_offset_pct,
        "thermalSelfSufficiencyPct": thermal_self_sufficiency_pct,
        "thermalDeficitKw": thermal_deficit_kw,
        "usefulHeatKw": useful_heat_kw,
        "co2OffsetTonnePerYear": co2_offset_tonne_per_year,
        "capexUsd": capex_usd,
        "annualOpexUsd": annual_opex_usd,
        "annualSavingsUsd": annual_savings_usd,
        "annualNetUsd": annual_net_usd,
        "paybackYears": payback_years,
        "npvUsd": npv_usd,
        "efficiencySumOverOne": eta_el + eta_th > 1,
        "warning": _technology_warning(tech, p_el_kw, plant_size_id),
    }


def _in_band(value: float, band: dict) -> bool:
    return band["min"] <= value <= band["max"]


def recommend(
    technologies: List[dict],
    regime: str,
    hrt_days: float,
    olr: float,
    plant_size_id: str,
) -> dict:
    base = {
        "regime": regime,
        "hrtInBand": _in_band(hrt_days, HRT_BAND),
        "olrInBand": _in_band(olr, OLR_BAND),
        "hrtDays": hrt_days,
        "olrKgCodPerM3d": olr,
    }
    viable = [tech for tech in technologies if _can_recommend(tech, plant_size_id)]
    if not viable:
        return {
            **base,
            "technologyId": None,
            "name": "No configuration",
            "reason": "No technology is recommended at these settings.",
            "caution": None,
            "npvUsd": None,
            "paybackYears": None,
        }

    covering = [tech for tech in viable if tech["thermalDeficitKw"] <= 0]
    if covering:
        winner = covering[0]
        for tech in covering[1:]:
            if tech["npvUsd"] > winner["npvUsd"]:
                winner = tech
        reason = (
            f"{winner['name']} covers plant heat and has the highest net present value "
            "of the technologies that do."
        )
    else:
        best_npv = max(tech["npvUsd"] for tech in viable)
        slack = max(50_000.0, abs(best_npv) * 0.05)
        best_group = [tech for tech in viable if tech["npvUsd"] >= best_npv - slack]
        winner = best_group[0]
        for tech in best_group[1:]:
            if tech["thermalDeficitKw"] < winner["thermalDeficitKw"] - 0.5:
                winner = tech
            elif (
                abs(tech["thermalDeficitKw"] - winner["thermalDeficitKw"]) <= 0.5
                and tech["npvUsd"] > winner["npvUsd"]
            ):
                winner = tech
        reason = (
            f"No technology covers plant heat. {winner['name']} has the smallest heat deficit "
            "among the strongest net present values."
        )

    if winner["annualNetUsd"] <= 0:
        reason += " Annual net savings are negative, so simple payback does not close."

    return {
        **base,
        "technologyId": winner["id"],
        "name": winner["name"],
        "reason": reason,
        "caution": winner["warning"],
        "npvUsd": winner["npvUsd"],
        "paybackYears": winner["paybackYears"],
    }


def analyze(
    plant: dict,
    assumptions: dict,
    technologies: List[dict],
    plant_size_id: str = "medium",
) -> dict:
    """Run the full screening calculation.

    `plant` holds flowM3d, codMgL, vsMgL, hrtDays, and tempC. Digester volume follows from
    residence time and sludge flow.
    """
    temp_c = plant["tempC"]
    flow_m3d = _non_negative(plant["flowM3d"])
    cod_kg_m3 = _non_negative(plant["codMgL"]) / 1000
    vs_kg_m3 = _non_negative(plant["vsMgL"]) / 1000
    tss_kg_m3 = vs_kg_m3 / _vs_to_ts(assumptions)
    m_solids_kg_d = flow_m3d * tss_kg_m3
    q_sludge_m3d = sludge_flow_m3d(flow_m3d, plant["vsMgL"], assumptions)
    volume_m3 = _non_negative(_non_negative(plant["hrtDays"]) * q_sludge_m3d)
    hrt_days = volume_m3 / q_sludge_m3d if q_sludge_m3d > 0 and volume_m3 > 0 else 0.0
    delta_cod_kg_m3 = cod_kg_m3 * _clamp01(assumptions["codToDigester"])
    olr = (flow_m3d * delta_cod_kg_m3) / volume_m3 if volume_m3 > 0 else 0.0

    k_per_day = rate_constant_per_day(temp_c, assumptions)
    eta_dig = digester_efficiency(temp_c, hrt_days, assumptions)
    methane_fraction = _clamp01(assumptions["methaneFraction"])
    y_biogas = _non_negative(assumptions["yCh4M3PerKg"]) / METHANE_YIELD_ANCHOR
    q_biogas_m3d = flow_m3d * delta_cod_kg_m3 * eta_dig * y_biogas
    q_ch4_m3d = q_biogas_m3d * methane_fraction
    lhv_mj_per_m3 = methane_fraction * _non_negative(assumptions["lhvMethaneMjPerM3"])
    fuel_kw = fuel_power_kw(q_biogas_m3d, lhv_mj_per_m3)

    intensity = electricity_intensity_kwh_per_m3(flow_m3d)
    p_demand_kw = (flow_m3d * intensity) / 24
    sensible_heat_kw = (q_sludge_m3d * 4186 * max(0.0, temp_c - assumptions["sludgeTempC"])) / 86400
    surface_area_m2 = digester_surface_m2(volume_m3)
    tank_loss_kw = (
        _non_negative(assumptions["heatLossWPerM2K"])
        * surface_area_m2
        * max(0.0, temp_c - assumptions["ambientTempC"])
    ) / 1000
    q_demand_kw = sensible_heat_kw + tank_loss_kw + _non_negative(assumptions["processHeatKw"])
    regime = digester_regime(temp_c)

    results = [
        evaluate_technology(tech, fuel_kw, p_demand_kw, q_demand_kw, assumptions, plant_size_id)
        for tech in technologies
    ]

    return {
        "codKgM3": cod_kg_m3,
        "vsKgM3": vs_kg_m3,
        "tssKgM3": tss_kg_m3,
        "mSolidsKgD": m_solids_kg_d,
        "olrKgCodPerM3d": olr,
        "qSludgeM3d": q_sludge_m3d,
        "hrtDays": hrt_days,
        "volumeM3": volume_m3,
        "kPerDay": k_per_day,
        "kHrt": k_per_day * hrt_days,
        "etaDig": eta_dig,
        "deltaCodKgM3": delta_cod_kg_m3,
        "yBiogasM3PerKg": y_biogas,
        "qCh4M3d": q_ch4_m3d,
        "qBiogasM3d": q_biogas_m3d,
        "methaneFraction": methane_fraction,
        "lhvMjPerM3": lhv_mj_per_m3,
        "fuelKw": fuel_kw,
        "electricityIntensityKwhPerM3": intensity,
        "pDemandKw": p_demand_kw,
        "qDemandKw": q_demand_kw,
        "sensibleHeatKw": sensible_heat_kw,
        "tankLossKw": tank_loss_kw,
        "surfaceAreaM2": surface_area_m2,
        "operatingHoursPerYear": _round_half_up(8760 * assumptions["capacityFactor"]),
        "regime": regime,
        "hrtInBand": _in_band(hrt_days, HRT_BAND),
        "olrInBand": _in_band(olr, OLR_BAND),
        "technologies": results,
        "recommendation": recommend(results, regime, hrt_days, olr, plant_size_id),
    }
