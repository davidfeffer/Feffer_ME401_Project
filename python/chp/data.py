"""Plant presets, cost bands, state data, and the derivations that follow a selection.

Dictionaries use camelCase keys because they are sent to the browser as JSON.
"""

from typing import Dict, List, Optional

PLANT_SIZE_IDS = ("small", "medium", "large", "massive")

PLANT_SIZES: List[dict] = [
    {"id": "small", "label": "Small", "minM3d": 400, "maxM3d": 500, "midpointM3d": 450},
    {"id": "medium", "label": "Medium", "minM3d": 500, "maxM3d": 40_000, "midpointM3d": 20_250},
    {"id": "large", "label": "Large", "minM3d": 40_000, "maxM3d": 100_000, "midpointM3d": 70_000},
    {"id": "massive", "label": "Massive", "minM3d": 300_000, "maxM3d": 1_000_000, "midpointM3d": 650_000},
]

# Normal is the table's medium wastewater column. Ranges use the average.
WASTEWATER_STRENGTHS: List[dict] = [
    {"id": "weak", "label": "Weak", "codMgL": 250, "vsMgL": 90, "tssMgL": 100, "bodMgL": 100, "tsMgL": 350},
    {"id": "normal", "label": "Normal", "codMgL": 500, "vsMgL": 165, "tssMgL": 220, "bodMgL": 220, "tsMgL": 720},
    {"id": "strong", "label": "Strong", "codMgL": 1000, "vsMgL": 275, "tssMgL": 375, "bodMgL": 400, "tsMgL": 1200},
]

OPENING_STATE_ID = "ID"
OPENING_PLANT_SIZE = "medium"
OPENING_STRENGTH = "normal"
OPENING_TEMP_C = 35.0
OPENING_HRT_DAYS = 20.0

# 0.35 m³ CH4/kg COD is the methane yield at this biogas methane fraction.
METHANE_YIELD_ANCHOR = 0.6

# US million gallons per day, used to scale plant electricity intensity.
M3_PER_MGD = 3785

# Residence time cannot be set below this. The usual band starts here.
HRT_MIN_DAYS = 15
HRT_BAND = {"min": HRT_MIN_DAYS, "max": 30}

# Usual band for OLR = Q_ww × COD × fraction routed to the digester / V_dig, in kg COD/m³·d.
OLR_BAND = {"min": 1.8, "max": 4.0}

# Gas turbines in this screening set are a poor fit below this electric output.
GAS_TURBINE_MIN_KW = 500

# Published CAPEX ($/kW) and OPEX ($/kWh) by technology and plant size. A missing cell is not offered.
COST_BANDS: Dict[str, Dict[str, dict]] = {
    "ice": {
        "small": {"capexUsdPerKw": [3200, 4600], "opexUsdPerKwh": [0.022, 0.035]},
        "medium": {"capexUsdPerKw": [2400, 3200], "opexUsdPerKwh": [0.018, 0.025]},
        "large": {"capexUsdPerKw": [1800, 2400], "opexUsdPerKwh": [0.014, 0.02]},
        "massive": {"capexUsdPerKw": [1500, 2000], "opexUsdPerKwh": [0.012, 0.016]},
    },
    "microturbine": {
        "small": {"capexUsdPerKw": [3800, 5200], "opexUsdPerKwh": [0.015, 0.025]},
        "medium": {"capexUsdPerKw": [3000, 3800], "opexUsdPerKwh": [0.013, 0.02]},
        "large": {"capexUsdPerKw": [2600, 3200], "opexUsdPerKwh": [0.011, 0.016]},
    },
    "gasTurbine": {
        "medium": {"capexUsdPerKw": [3000, 4200], "opexUsdPerKwh": [0.015, 0.022]},
        "large": {"capexUsdPerKw": [1700, 2400], "opexUsdPerKwh": [0.009, 0.014]},
        "massive": {"capexUsdPerKw": [1200, 1800], "opexUsdPerKwh": [0.006, 0.01]},
    },
    "fuelCell": {
        "small": {"capexUsdPerKw": [7500, 11000], "opexUsdPerKwh": [0.035, 0.055]},
        "medium": {"capexUsdPerKw": [6000, 8500], "opexUsdPerKwh": [0.03, 0.045]},
        "large": {"capexUsdPerKw": [4500, 6500], "opexUsdPerKwh": [0.025, 0.038]},
        "massive": {"capexUsdPerKw": [4000, 5500], "opexUsdPerKwh": [0.022, 0.032]},
    },
}

# Slider limits for each technology, in percent. Opening values sit inside these bands.
EFFICIENCY_BANDS: Dict[str, dict] = {
    "ice": {"electric": [38, 42], "thermal": [40, 46]},
    "microturbine": {"electric": [26, 30], "thermal": [40, 47]},
    "gasTurbine": {"electric": [28, 33], "thermal": [45, 50]},
    "fuelCell": {"electric": [45, 52], "thermal": [30, 38]},
}

# Opening electric and thermal efficiencies. Costs come from the plant size.
TECHNOLOGIES: List[dict] = [
    {"id": "ice", "name": "Internal combustion engine", "etaEl": 0.4, "etaTh": 0.45},
    {"id": "microturbine", "name": "Microturbine", "etaEl": 0.28, "etaTh": 0.45},
    {"id": "gasTurbine", "name": "Gas turbine", "etaEl": 0.3, "etaTh": 0.48},
    {"id": "fuelCell", "name": "Fuel cell", "etaEl": 0.47, "etaTh": 0.34},
]

# Commercial electricity rates by state, cents per kWh.
# Electric Choice, "Electricity Rates by State", updated November 4, 2026:
# https://www.electricchoice.com/electricity-prices-by-state/
# A treatment plant is a commercial customer, so the residential column is not used.
STATE_ELECTRICITY_RATES: List[dict] = [
    {"id": state_id, "name": name, "commercialCentsPerKwh": cents}
    for state_id, name, cents in [
        ("AL", "Alabama", 14.67),
        ("AK", "Alaska", 23.42),
        ("AZ", "Arizona", 12.47),
        ("AR", "Arkansas", 11.54),
        ("CA", "California", 27.33),
        ("CO", "Colorado", 14.19),
        ("CT", "Connecticut", 19.62),
        ("DE", "Delaware", 14.4),
        ("FL", "Florida", 11.47),
        ("GA", "Georgia", 11.91),
        ("HI", "Hawaii", 48.05),
        ("ID", "Idaho", 9.92),
        ("IL", "Illinois", 14.53),
        ("IN", "Indiana", 14.15),
        ("IA", "Iowa", 12.79),
        ("KS", "Kansas", 12.27),
        ("KY", "Kentucky", 12.4),
        ("LA", "Louisiana", 11.64),
        ("ME", "Maine", 22.24),
        ("MD", "Maryland", 16.84),
        ("MA", "Massachusetts", 24.52),
        ("MI", "Michigan", 16.63),
        ("MN", "Minnesota", 13.68),
        ("MS", "Mississippi", 13.83),
        ("MO", "Missouri", 12.71),
        ("MT", "Montana", 13.48),
        ("NE", "Nebraska", 8.82),
        ("NV", "Nevada", 9.83),
        ("NH", "New Hampshire", 21.22),
        ("NJ", "New Jersey", 18.47),
        ("NM", "New Mexico", 10.82),
        ("NY", "New York", 23.56),
        ("NC", "North Carolina", 10.51),
        ("ND", "North Dakota", 8.02),
        ("OH", "Ohio", 13.77),
        ("OK", "Oklahoma", 9.9),
        ("OR", "Oregon", 10.59),
        ("PA", "Pennsylvania", 13.33),
        ("RI", "Rhode Island", 22.7),
        ("SC", "South Carolina", 11.62),
        ("SD", "South Dakota", 11.35),
        ("TN", "Tennessee", 13.94),
        ("TX", "Texas", 8.66),
        ("UT", "Utah", 10.99),
        ("VT", "Vermont", 21.22),
        ("VA", "Virginia", 10.99),
        ("WA", "Washington", 11.77),
        ("WV", "West Virginia", 11.09),
        ("WI", "Wisconsin", 14.05),
        ("WY", "Wyoming", 10.01),
    ]
]

# State assumptions that follow the plant location.
#
# Ambient °C: Current Results average annual temperature, NOAA 1971–2000.
# https://www.currentresults.com/Weather/US/average-annual-state-temperatures.php
#
# CO2 g/kWh: HOMER average grid factor, eGRID 2010. The SO2, NOx, and marginal tables are not used.
# https://homerenergy.com/products/pro/docs/latest/us_grid_emissions_factors.html
#
# Gas $/Mcf: EIA annual prices. Commercial is for small and medium plants.
# Industrial is for large and massive plants. A missing 2025 price uses 2024.
# https://www.eia.gov/dnav/ng/ng_pri_sum_a_EPG0_PCS_DMcf_a.htm
# https://www.eia.gov/dnav/ng/ng_pri_sum_a_EPG0_PIN_DMcf_a.htm
STATE_CLIMATES: List[dict] = [
    {
        "id": state_id,
        "ambientC": ambient,
        "co2GramsPerKwh": co2,
        "commercial": {"usdPerMcf": commercial[0], "year": commercial[1]},
        "industrial": {"usdPerMcf": industrial[0], "year": industrial[1]},
    }
    for state_id, ambient, co2, commercial, industrial in [
        ("AL", 17.1, 511, (13.4, 2025), (5.52, 2025)),
        ("AK", -3.0, 493, (11.98, 2025), (6.52, 2025)),
        ("AZ", 15.7, 496, (9.39, 2025), (4.31, 2025)),
        ("AR", 15.8, 538, (10.7, 2025), (9.09, 2025)),
        ("CA", 15.2, 232, (16.56, 2025), (13.06, 2025)),
        ("CO", 7.3, 825, (9.09, 2025), (8.04, 2025)),
        ("CT", 9.4, 279, (10.71, 2025), (8.14, 2025)),
        ("DE", 12.9, 698, (12.17, 2025), (12.38, 2025)),
        ("FL", 21.5, 557, (12.19, 2025), (6.94, 2025)),
        ("GA", 17.5, 583, (10.06, 2025), (6.21, 2025)),
        ("HI", 21.1, 700, (39.04, 2025), (27.85, 2025)),
        ("ID", 6.9, 60, (6.51, 2025), (4.15, 2025)),
        ("IL", 11.0, 487, (9.63, 2025), (7.05, 2025)),
        ("IN", 10.9, 908, (8.64, 2025), (5.53, 2024)),
        ("IA", 8.8, 737, (8.27, 2025), (5.77, 2024)),
        ("KS", 12.4, 754, (11.9, 2025), (4.29, 2024)),
        ("KY", 13.1, 940, (11.06, 2025), (3.66, 2024)),
        ("LA", 19.1, 508, (12.57, 2025), (4.49, 2025)),
        ("ME", 5.0, 219, (14.55, 2024), (8.13, 2025)),
        ("MD", 12.3, 612, (13.12, 2024), (12.07, 2024)),
        ("MA", 8.8, 482, (17.5, 2025), (14.87, 2025)),
        ("MI", 6.9, 637, (9.53, 2025), (8.03, 2025)),
        ("MN", 5.1, 591, (8.46, 2024), (6.63, 2025)),
        ("MS", 17.4, 510, (12.46, 2025), (5.43, 2025)),
        ("MO", 12.5, 832, (12.14, 2024), (7.56, 2025)),
        ("MT", 5.9, 678, (8.59, 2025), (6.82, 2025)),
        ("NE", 9.3, 660, (8.45, 2025), (5.59, 2025)),
        ("NV", 9.9, 478, (7.51, 2025), (10.69, 2024)),
        ("NH", 6.6, 253, (13.47, 2025), (10.0, 2025)),
        ("NJ", 11.5, 280, (11.58, 2024), (8.62, 2024)),
        ("NM", 11.9, 821, (6.34, 2025), (5.63, 2024)),
        ("NY", 7.4, 287, (11.47, 2025), (11.86, 2025)),
        ("NC", 15.0, 536, (12.71, 2025), (5.47, 2024)),
        ("ND", 4.7, 887, (7.14, 2025), (3.44, 2025)),
        ("OH", 10.4, 800, (8.29, 2025), (7.73, 2024)),
        ("OK", 15.3, 671, (10.34, 2025), (4.03, 2025)),
        ("OR", 9.1, 183, (12.21, 2025), (6.55, 2025)),
        ("PA", 9.3, 532, (12.57, 2025), (9.19, 2024)),
        ("RI", 10.1, 454, (17.69, 2024), (13.05, 2024)),
        ("SC", 16.9, 413, (11.73, 2025), (4.88, 2024)),
        ("SD", 7.3, 352, (7.63, 2025), (6.24, 2025)),
        ("TN", 14.2, 518, (10.45, 2025), (6.31, 2025)),
        ("TX", 18.2, 577, (10.98, 2025), (3.72, 2025)),
        ("UT", 9.2, 830, (8.31, 2025), (6.05, 2025)),
        ("VT", 6.1, 1, (7.76, 2025), (4.94, 2025)),
        ("VA", 12.8, 471, (11.18, 2025), (4.35, 2024)),
        ("WA", 9.1, 136, (14.3, 2025), (12.13, 2024)),
        ("WV", 11.0, 893, (10.62, 2025), (3.93, 2024)),
        ("WI", 6.2, 707, (8.29, 2025), (6.72, 2025)),
        ("WY", 5.6, 948, (8.22, 2025), (4.73, 2024)),
    ]
]

# Average heat content of pipeline natural gas, MMBtu per Mcf.
MMBTU_PER_MCF = 1.037

# Thermal kilowatt-hours in one MMBtu.
KWH_PER_MMBTU = 293.071


def _find(rows: List[dict], row_id: str, kind: str) -> dict:
    for row in rows:
        if row["id"] == row_id:
            return row
    raise KeyError(f"Unknown {kind}: {row_id}")


def plant_size(size_id: str) -> dict:
    return _find(PLANT_SIZES, size_id, "plant size")


def wastewater_strength(strength_id: str) -> dict:
    return _find(WASTEWATER_STRENGTHS, strength_id, "wastewater strength")


def state_electricity_rate(state_id: str) -> dict:
    return _find(STATE_ELECTRICITY_RATES, state_id, "state electricity rate")


def state_climate(state_id: str) -> dict:
    return _find(STATE_CLIMATES, state_id, "state climate")


def commercial_usd_per_kwh(state_id: str) -> float:
    return state_electricity_rate(state_id)["commercialCentsPerKwh"] / 100


def cost_band(tech_id: str, size_id: str) -> Optional[dict]:
    return COST_BANDS.get(tech_id, {}).get(size_id)


def costs_at_midpoint(tech_id: str, size_id: str) -> Optional[dict]:
    band = cost_band(tech_id, size_id)
    if band is None:
        return None
    capex = band["capexUsdPerKw"]
    opex = band["opexUsdPerKwh"]
    return {
        "capexPerKw": (capex[0] + capex[1]) / 2,
        "opexPerKwh": (opex[0] + opex[1]) / 2,
    }


def gas_price_for_size(state_id: str, size_id: str) -> dict:
    """Large and massive plants buy industrial gas. Small and medium buy commercial gas."""
    row = state_climate(state_id)
    if size_id in ("large", "massive"):
        return {**row["industrial"], "sector": "industrial"}
    return {**row["commercial"], "sector": "commercial"}


def heat_price_usd_per_kwh(usd_per_mcf: float) -> float:
    """$/Mcf → $/MMBtu → $/kWh of heat."""
    usd_per_mmbtu = usd_per_mcf / MMBTU_PER_MCF
    return usd_per_mmbtu / KWH_PER_MMBTU


def climate_assumptions(state_id: str, size_id: str) -> dict:
    row = state_climate(state_id)
    gas = gas_price_for_size(state_id, size_id)
    return {
        "ambientTempC": row["ambientC"],
        "gridEfKgPerKwh": row["co2GramsPerKwh"] / 1000,
        "heatPriceUsdPerKwh": heat_price_usd_per_kwh(gas["usdPerMcf"]),
    }


def location(state_id: str, size_id: str) -> dict:
    """Everything the UI shows about the selected state."""
    rate = state_electricity_rate(state_id)
    climate = state_climate(state_id)
    return {
        "id": state_id,
        "name": rate["name"],
        "commercialCentsPerKwh": rate["commercialCentsPerKwh"],
        "ambientC": climate["ambientC"],
        "gridEfKgPerKwh": climate["co2GramsPerKwh"] / 1000,
        "gasPrice": gas_price_for_size(state_id, size_id),
    }


def technologies_for_size(size_id: str) -> List[dict]:
    """Opening technologies with costs at the middle of the plant size's range."""
    result = []
    for tech in TECHNOLOGIES:
        costs = costs_at_midpoint(tech["id"], size_id)
        if costs is not None:
            result.append({**tech, **costs})
        else:
            result.append({**tech, "capexPerKw": 0.0, "opexPerKwh": 0.0})
    return result


def default_assumptions() -> dict:
    strength = wastewater_strength(OPENING_STRENGTH)
    return {
        "vsToTs": strength["vsMgL"] / strength["tssMgL"],
        "solidsCapture": 0.6,
        "thickenedKgM3": 40,
        "codToDigester": 0.5,
        "yCh4M3PerKg": 0.35,
        "methaneFraction": 0.6,
        "lhvMethaneMjPerM3": 35.8,
        "etaBio": 0.72,
        "kRefPerDay": 0.22,
        "theta": 1.05,
        "tRefC": 35,
        "sludgeTempC": 15,
        "heatLossWPerM2K": 1,
        "processHeatKw": 15,
        "electricityPriceUsdPerKwh": commercial_usd_per_kwh(OPENING_STATE_ID),
        **climate_assumptions(OPENING_STATE_ID, OPENING_PLANT_SIZE),
        "discountRate": 0.05,
        "projectLifeYears": 20,
        "capacityFactor": 0.92,
    }


def presets(state_id: str, size_id: str, strength_id: str) -> dict:
    """Values that reset when the state, plant size, or wastewater strength changes."""
    size = plant_size(size_id)
    strength = wastewater_strength(strength_id)
    return {
        "feedstock": {
            "flowM3d": size["midpointM3d"],
            "codMgL": strength["codMgL"],
            "vsMgL": strength["vsMgL"],
        },
        "assumptions": {
            "vsToTs": strength["vsMgL"] / strength["tssMgL"],
            "electricityPriceUsdPerKwh": commercial_usd_per_kwh(state_id),
            **climate_assumptions(state_id, size_id),
        },
        "technologyCosts": {
            tech["id"]: costs_at_midpoint(tech["id"], size_id)
            for tech in TECHNOLOGIES
            if cost_band(tech["id"], size_id) is not None
        },
    }
