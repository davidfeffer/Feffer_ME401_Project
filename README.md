# Wastewater CHP analysis

A local browser app for comparing combined heat and power options on a wastewater anaerobic digester. The calculation follows the systems map: feedstock and digester design produce biogas, four CHP technologies convert that biogas, and the plant energy balance produces grid offset, emissions, payback, and net present value.

Asterisks in the app match the adjustable values on the map: digester volume, residence time, digester temperature, and each CHP technology (electric efficiency, thermal efficiency, CAPEX, and OPEX).

## Run

Requires Node and Python 3.9 or newer. The Python side uses only the standard library.

```bash
npm install
npm run dev
```

Open the URL Vite prints, usually `http://localhost:5173`. `npm run dev` and `npm run preview` also start the Python calculation server on `http://127.0.0.1:8401`, and Vite forwards `/api` requests to it. To run the server on its own, use `npm run api` and start Vite with `CHP_EXTERNAL_API=1`. `CHP_PORT` changes the port and `PYTHON` changes the interpreter.

```bash
npm test        # Python unittest suite in python/tests
npm run build
```

## Layout

All calculations are in Python under `python/chp`. The browser UI in `src` is TypeScript and only collects inputs and displays results.

- `python/chp/data.py`: plant sizes, wastewater strengths, cost bands, state electricity, climate, and gas prices, and the values that reset when a selection changes
- `python/chp/model.py`: digester, biogas, energy balance, economics, and the recommendation
- `python/chp/server.py`: JSON API with `GET /api/config`, `GET /api/presets?state=&size=&strength=`, and `POST /api/analyze`
- `src/lib/api.ts`: response types and fetch helpers used by `src/App.tsx`

## Opening plant

The app opens on a medium plant with normal wastewater:

- Location: Idaho. The commercial electricity price is 9.92 ¢/kWh, from the Electric Choice state table for November 2026. Ambient temperature is 6.9°C, the state’s average annual temperature. Grid CO₂ is 0.060 kg/kWh, the 2010 eGRID state average. The heat price is about $0.021/kWh, from the 2025 commercial natural gas price of $6.51 per thousand cubic feet. Choosing another state replaces all four. A large or massive plant uses the industrial gas price instead of the commercial price.
- Plant size: Medium, flow 20,250 m³/d (the slider stays inside the selected size)
- Strength: Normal, which sets COD 500 mg/L, volatile solids 165 mg/L, and TSS 220 mg/L
- Methane content: 60%
- Residence time: 20 days (volume follows from sludge flow). The control stays at 15 days or longer.
- Digester temperature: 35°C

Plant size bands are Small 400–500 m³/d, Medium 500–40,000 m³/d, Large 40,000–100,000 m³/d, and Massive 300,000–1,000,000 m³/d. Choosing a size sets flow to the middle of that band.

Wastewater strength sets the concentrations. Weak is COD 250 mg/L and volatile solids 90 mg/L. Normal is COD 500 mg/L and volatile solids 165 mg/L. Strong is COD 1,000 mg/L and volatile solids 275 mg/L. BOD5 and total solids are shown with the strength and are not used in the energy calculation.

Volume and residence time stay linked: `HRT = V / Q_sludge`. Moving either control updates the other.

## Equations

Symbols use the systems map. Concentrations in the formulas are kg/m³ (mg/L divided by 1,000).

- `TSS` comes from the selected strength. The VS/TS ratio is VS divided by that TSS: 0.90 weak, 0.75 normal, and 0.73 strong.
- `m_solids = Q_ww × TSS` (kg/d)
- Sludge flow `Q_sludge = m_solids × solids capture / thickened concentration` (m³/d). Capture stays 0.60 and thickened sludge stays 40 kg/m³.
- `HRT = V / Q_sludge` (d)
- `OLR = Q_ww × COD × fraction routed to the digester / V_dig` (kg COD/m³·d). The default fraction is 0.50. The usual band shown in the app is 1.8–4.0 kg COD/m³·d.
- Digester efficiency is a first-order stirred tank: `η_dig = 0.72 × k(T) × HRT / (1 + k(T) × HRT)`. `k(35°C) = 0.22 d⁻¹` and `k` scales by `1.05` per degree. The rate drops to zero outside 15–65°C.
- `ΔCOD` is influent COD times the fraction routed to the digester (default 0.50).
- `Q_biogas = Q_ww × ΔCOD × η_dig × Y_biogas`. `Y_biogas` is 0.583 m³ biogas/kg COD, from a methane yield of 0.35 m³ CH₄/kg COD at 60% methane.
- `Q_CH4 = Q_biogas × x_CH4`. The user sets `x_CH4` from 50% to 70%. At 60%, methane volume matches 0.35 m³ CH₄/kg COD. A higher methane percent increases methane volume and fuel energy in proportion.
- `LHV = x_CH4 × 35.8` MJ/m³ of biogas
- Fuel power (kW) = `Q_biogas × LHV / 86.4`, because 1 kW for a day is 86.4 MJ
- `P_el = fuel × η_el` and `Q_rec = fuel × η_th` (kW)
- Electricity intensity is 0.60 kWh/m³ at or below 5 MGD, 0.30 kWh/m³ at or above 50 MGD, and a straight line between those sizes. Flow converts with 1 MGD = 3,785 m³/d.
- `P_demand = Q_ww × intensity / 24` (kW)
- Heat demand is sludge sensible heat from 15°C to `T_dig`, plus loss from a cylindrical tank with height equal to diameter (`U = 1 W/m²·K`) to the selected state’s average annual temperature, plus 15 kW of other plant heat
- `Grid offset % = (P_el / P_demand) × 100`
- `CO₂ offset = annual electricity ×` the selected state’s 2010 eGRID factor, in kg/kWh
- Simple payback = `CAPEX / annual net savings`. Payback does not close when net savings are zero or negative.
- NPV discounts that annual net over 20 years at 5%. Heat is paid only up to plant demand, at the selected state’s gas price converted from $/Mcf by dividing by 1.037 and then by 293.071. Small and medium plants use the commercial price. Large and massive plants use the industrial price. A missing 2025 price uses 2024. The cash flow uses a 0.92 capacity factor. Electricity is valued at the selected state’s commercial rate.

Default CHP performance. Efficiency sliders stay inside the band for that technology. CAPEX and OPEX follow the selected plant size and open at the middle of that size’s range.

- Internal combustion engine: electric 38–42% (opens at 40%), thermal 40–46% (opens at 45%). A medium plant opens at 2800 $/kW and 0.0215 $/kWh.
- Microturbine: electric 26–30% (opens at 28%), thermal 40–47% (opens at 45%). A medium plant opens at 3400 $/kW and 0.0165 $/kWh. A massive plant does not include a microturbine. A large plant shows one and does not recommend it.
- Gas turbine: electric 28–33% (opens at 30%), thermal 45–50% (opens at 48%). A medium plant opens at 3600 $/kW and 0.0185 $/kWh. A small plant does not include a gas turbine. Output below 500 kW stays in the comparison and is not recommended.
- Fuel cell: electric 45–52% (opens at 47%), thermal 30–38% (opens at 34%). A medium plant opens at 7250 $/kW and 0.0375 $/kWh.

## Recommendation

If any eligible technology covers plant heat, the app picks the one with the highest net present value among those. A gas turbine under 500 kW and a microturbine on a large or massive plant are not eligible. If none cover the heat demand, it picks the smallest heat deficit among the technologies closest to the best net present value. The note also states the digester regime, and whether residence time (usual band 15–30 days) and organic loading sit in band. Negative annual net savings are called out as a payback that does not close.

These defaults are for screening. They are not a vendor quote.
