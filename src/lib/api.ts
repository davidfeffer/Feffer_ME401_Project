/** Client for the Python model API in `python/chp/server.py`. All calculations happen there. */

export type PlantSizeId = 'small' | 'medium' | 'large' | 'massive'
export type StrengthId = 'weak' | 'normal' | 'strong'

export interface Feedstock {
  flowM3d: number
  codMgL: number
  vsMgL: number
}

/** Screening constants. Kinetic and yield values stay fixed in the app; the rest are editable. */
export interface Assumptions {
  vsToTs: number
  solidsCapture: number
  thickenedKgM3: number
  codToDigester: number
  yCh4M3PerKg: number
  methaneFraction: number
  lhvMethaneMjPerM3: number
  etaBio: number
  kRefPerDay: number
  theta: number
  tRefC: number
  sludgeTempC: number
  ambientTempC: number
  heatLossWPerM2K: number
  processHeatKw: number
  electricityPriceUsdPerKwh: number
  heatPriceUsdPerKwh: number
  discountRate: number
  projectLifeYears: number
  gridEfKgPerKwh: number
  capacityFactor: number
}

export interface TechCosts {
  capexPerKw: number
  /** Operating cost per kWh of electricity generated. */
  opexPerKwh: number
}

export interface TechParams extends TechCosts {
  id: string
  name: string
  /** Electric efficiency, fraction of biogas lower heating value. */
  etaEl: number
  /** Recoverable heat efficiency, fraction of biogas lower heating value. */
  etaTh: number
}

export interface TechResult extends TechParams {
  pElKw: number
  qRecKw: number
  gridOffsetPct: number
  /** Null when plant heat demand is zero and heat is recovered. */
  thermalSelfSufficiencyPct: number | null
  /** Plant heat demand minus recovered heat. Negative means surplus. */
  thermalDeficitKw: number
  usefulHeatKw: number
  co2OffsetTonnePerYear: number
  capexUsd: number
  annualOpexUsd: number
  annualSavingsUsd: number
  annualNetUsd: number
  paybackYears: number | null
  npvUsd: number
  efficiencySumOverOne: boolean
  warning: string | null
}

export interface Recommendation {
  technologyId: string | null
  name: string
  reason: string
  caution: string | null
  regime: string
  hrtInBand: boolean
  olrInBand: boolean
  hrtDays: number
  olrKgCodPerM3d: number
  npvUsd: number | null
  paybackYears: number | null
}

export interface GasPrice {
  usdPerMcf: number
  year: number
  sector: 'commercial' | 'industrial'
}

export interface Location {
  id: string
  name: string
  commercialCentsPerKwh: number
  ambientC: number
  gridEfKgPerKwh: number
  gasPrice: GasPrice
}

export interface Analysis {
  codKgM3: number
  vsKgM3: number
  tssKgM3: number
  mSolidsKgD: number
  olrKgCodPerM3d: number
  qSludgeM3d: number
  hrtDays: number
  volumeM3: number
  kPerDay: number
  kHrt: number
  etaDig: number
  deltaCodKgM3: number
  yBiogasM3PerKg: number
  qCh4M3d: number
  qBiogasM3d: number
  methaneFraction: number
  lhvMjPerM3: number
  fuelKw: number
  electricityIntensityKwhPerM3: number
  pDemandKw: number
  qDemandKw: number
  sensibleHeatKw: number
  tankLossKw: number
  surfaceAreaM2: number
  operatingHoursPerYear: number
  regime: string
  hrtInBand: boolean
  olrInBand: boolean
  technologies: TechResult[]
  recommendation: Recommendation
  location: Location
}

export interface PlantSize {
  id: PlantSizeId
  label: string
  minM3d: number
  maxM3d: number
  midpointM3d: number
}

export interface WastewaterStrength {
  id: StrengthId
  label: string
  codMgL: number
  vsMgL: number
  tssMgL: number
  bodMgL: number
  tsMgL: number
}

export interface StateRate {
  id: string
  name: string
  commercialCentsPerKwh: number
}

export interface CostBand {
  capexUsdPerKw: [number, number]
  opexUsdPerKwh: [number, number]
}

export interface Band {
  min: number
  max: number
}

export interface Config {
  states: StateRate[]
  plantSizes: PlantSize[]
  wastewaterStrengths: WastewaterStrength[]
  efficiencyBands: Record<string, { electric: [number, number]; thermal: [number, number] }>
  costBands: Record<string, Partial<Record<PlantSizeId, CostBand>>>
  hrtBand: Band
  olrBand: Band
  hrtMinDays: number
  methaneYieldAnchor: number
  opening: {
    stateId: string
    plantSize: PlantSizeId
    strength: StrengthId
    feedstock: Feedstock
    hrtDays: number
    tempC: number
    assumptions: Assumptions
    technologies: TechParams[]
  }
}

export interface Presets {
  feedstock: Feedstock
  assumptions: Pick<
    Assumptions,
    'vsToTs' | 'electricityPriceUsdPerKwh' | 'ambientTempC' | 'gridEfKgPerKwh' | 'heatPriceUsdPerKwh'
  >
  technologyCosts: Record<string, TechCosts>
}

export interface AnalyzeInputs extends Feedstock {
  stateId: string
  plantSize: PlantSizeId
  hrtDays: number
  tempC: number
  assumptions: Assumptions
  technologies: TechParams[]
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init)
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    const message = body && typeof body.error === 'string' ? body.error : response.statusText
    throw new Error(`${path} failed (${response.status}): ${message}`)
  }
  return body as T
}

export function fetchConfig(signal?: AbortSignal): Promise<Config> {
  return request('/api/config', { signal })
}

export function fetchPresets(
  stateId: string,
  plantSize: PlantSizeId,
  strength: StrengthId,
): Promise<Presets> {
  const query = new URLSearchParams({ state: stateId, size: plantSize, strength })
  return request(`/api/presets?${query}`)
}

export function analyze(inputs: AnalyzeInputs, signal?: AbortSignal): Promise<Analysis> {
  return request('/api/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(inputs),
    signal,
  })
}
