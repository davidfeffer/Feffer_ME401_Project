import { useEffect, useMemo, useRef, useState } from 'react'
import {
  analyze,
  fetchConfig,
  fetchPresets,
  type Analysis,
  type AnalyzeInputs,
  type Assumptions,
  type Band,
  type Config,
  type PlantSizeId,
  type Presets,
  type StrengthId,
  type TechParams,
  type TechResult,
} from './lib/api.ts'
import { formatCompactUsd, formatFixed, formatPayback, formatUsd } from './lib/format.ts'

const HRT_MAX = 45

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

function digitsFor(step: number): number {
  if (step >= 1) return 1
  if (step >= 0.1) return 1
  if (step >= 0.01) return 2
  if (step >= 0.001) return 3
  return 4
}

function roundForStep(value: number, step: number): number {
  if (!Number.isFinite(value)) return value
  return Number(value.toFixed(digitsFor(step)))
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

function regimeSentence(tempC: number, regime: string): string {
  const temp = formatFixed(tempC, 1)
  if (regime === 'Mesophilic') return `The digester is mesophilic at ${temp}°C.`
  if (regime === 'Thermophilic') return `The digester is thermophilic at ${temp}°C.`
  if (regime === 'Transition') {
    return `At ${temp}°C the digester sits between the mesophilic and thermophilic ranges.`
  }
  return `At ${temp}°C the digester is outside the usual mesophilic and thermophilic windows.`
}

function hrtSentence(analysis: Analysis, hrtBand: Band): string {
  if (analysis.hrtDays <= 0) return 'Residence time is undefined because sludge flow is zero.'
  const days = formatFixed(analysis.hrtDays, 1)
  const band = `${hrtBand.min}–${hrtBand.max}`
  if (analysis.hrtInBand) return `Residence time is ${days} days, inside the usual ${band} day band.`
  if (analysis.hrtDays < hrtBand.min) {
    return `Residence time is ${days} days, shorter than the usual ${band} day band.`
  }
  return `Residence time is ${days} days, longer than the usual ${band} day band.`
}

function olrSentence(analysis: Analysis, olrBand: Band): string {
  const olr = formatFixed(analysis.olrKgCodPerM3d, 2)
  const band = `${formatFixed(olrBand.min, 1)}–${formatFixed(olrBand.max, 1)}`
  if (analysis.olrInBand) {
    return `Organic loading is ${olr} kg COD/m³·d, inside the usual ${band} band.`
  }
  if (analysis.olrKgCodPerM3d < olrBand.min) {
    return `Organic loading is ${olr} kg COD/m³·d, below the usual ${band} band.`
  }
  return `Organic loading is ${olr} kg COD/m³·d, above the usual ${band} band.`
}

function heatBalance(deficitKw: number): string {
  if (deficitKw <= 0) return `Heat surplus ${formatFixed(-deficitKw, 0)} kW`
  return `Heat deficit ${formatFixed(deficitKw, 0)} kW`
}

function chartLabel(tech: TechResult): string {
  if (tech.id === 'ice') return 'ICE'
  return tech.name
}

function equationLines(
  flowM3d: number,
  analysis: Analysis,
  assumptions: Assumptions,
): { label: string; text: string }[] {
  return [
    {
      label: 'TSS',
      text: `VS / ${formatFixed(assumptions.vsToTs, 2)} = ${formatFixed(analysis.vsKgM3, 3)} / ${formatFixed(assumptions.vsToTs, 2)} = ${formatFixed(analysis.tssKgM3, 3)} kg/m³`,
    },
    {
      label: 'm_solids',
      text: `Q_ww × TSS = ${formatFixed(flowM3d, 0)} × ${formatFixed(analysis.tssKgM3, 3)} = ${formatFixed(analysis.mSolidsKgD, 0)} kg/d`,
    },
    {
      label: 'Q_sludge',
      text: `m_solids × ${formatFixed(assumptions.solidsCapture, 2)} / ${formatFixed(assumptions.thickenedKgM3, 0)} = ${formatFixed(analysis.qSludgeM3d, 1)} m³/d`,
    },
    {
      label: 'HRT',
      text: `V / Q_sludge = ${formatFixed(analysis.volumeM3, 0)} / ${formatFixed(analysis.qSludgeM3d, 1)} = ${formatFixed(analysis.hrtDays, 1)} d`,
    },
    {
      label: 'OLR',
      text: `Q_ww × COD × ${formatFixed(assumptions.codToDigester, 2)} / V_dig = ${formatFixed(flowM3d, 0)} × ${formatFixed(analysis.codKgM3, 3)} × ${formatFixed(assumptions.codToDigester, 2)} / ${formatFixed(analysis.volumeM3, 0)} = ${formatFixed(analysis.olrKgCodPerM3d, 2)} kg COD/m³·d`,
    },
    {
      label: 'η_dig',
      text: `${formatFixed(assumptions.etaBio, 2)} × k·HRT / (1 + k·HRT) = ${formatFixed(assumptions.etaBio, 2)} × ${formatFixed(analysis.kHrt, 2)} / (1 + ${formatFixed(analysis.kHrt, 2)}) = ${formatFixed(analysis.etaDig, 3)}`,
    },
    {
      label: 'ΔCOD',
      text: `COD × ${formatFixed(assumptions.codToDigester, 2)} = ${formatFixed(analysis.deltaCodKgM3, 3)} kg/m³`,
    },
    {
      label: 'Q_biogas',
      text: `Q_ww × ΔCOD × η_dig × ${formatFixed(analysis.yBiogasM3PerKg, 3)} = ${formatFixed(analysis.qBiogasM3d, 0)} m³/d`,
    },
    {
      label: 'Q_CH4',
      text: `Q_biogas × ${formatFixed(analysis.methaneFraction, 2)} = ${formatFixed(analysis.qCh4M3d, 0)} m³/d`,
    },
    {
      label: 'LHV',
      text: `${formatFixed(analysis.methaneFraction, 2)} × ${formatFixed(assumptions.lhvMethaneMjPerM3, 1)} = ${formatFixed(analysis.lhvMjPerM3, 2)} MJ/m³`,
    },
    {
      label: 'Fuel',
      text: `Q_biogas × LHV / 86.4 = ${formatFixed(analysis.fuelKw, 1)} kW`,
    },
    {
      label: 'P_el, Q_rec',
      text: 'fuel × η_el and fuel × η_th',
    },
    {
      label: 'P_demand',
      text: `Q_ww × ${formatFixed(analysis.electricityIntensityKwhPerM3, 3)} / 24 = ${formatFixed(analysis.pDemandKw, 1)} kW`,
    },
    {
      label: 'Q_demand',
      text: `${formatFixed(analysis.sensibleHeatKw, 1)} + ${formatFixed(analysis.tankLossKw, 1)} + ${formatFixed(assumptions.processHeatKw, 1)} = ${formatFixed(analysis.qDemandKw, 1)} kW`,
    },
    {
      label: 'Grid offset',
      text: '(P_el / P_demand) × 100',
    },
    {
      label: 'CO₂ offset',
      text: `electricity generated × ${formatFixed(assumptions.gridEfKgPerKwh, 3)} kg/kWh`,
    },
  ]
}

function Field({
  id,
  label,
  starred = false,
  value,
  min,
  max,
  step,
  unit,
  onChange,
  slider = false,
  disabled = false,
}: {
  id: string
  label: string
  starred?: boolean
  value: number
  min: number
  max: number
  step: number
  unit: string
  onChange: (value: number) => void
  slider?: boolean
  disabled?: boolean
}) {
  const commit = (raw: string) => {
    const next = Number(raw)
    if (!Number.isFinite(next)) return
    onChange(roundForStep(clamp(next, min, max), step))
  }
  const shown = Number(clamp(value, min, max).toFixed(digitsFor(step)))
  return (
    <div className="field">
      <label htmlFor={id}>
        {label}
        {starred ? (
          <abbr className="star" title="Adjustable value on the systems map">
            *
          </abbr>
        ) : null}
      </label>
      <div className="field-controls">
        {slider ? (
          <input
            type="range"
            min={min}
            max={max}
            step={step}
            value={shown}
            aria-label={`${label} slider`}
            disabled={disabled}
            onChange={(event) => commit(event.target.value)}
          />
        ) : null}
        <input
          id={id}
          data-testid={id}
          type="number"
          min={min}
          max={max}
          step={step}
          value={shown}
          disabled={disabled}
          onChange={(event) => commit(event.target.value)}
        />
        <span className="unit">{unit}</span>
      </div>
    </div>
  )
}

function Readout({ label, value, testId }: { label: string; value: string; testId?: string }) {
  return (
    <div>
      <p className="readout-label">{label}</p>
      <p className="readout-value" data-testid={testId}>
        {value}
      </p>
    </div>
  )
}

function HeatText({ deficitKw }: { deficitKw: number }) {
  const surplus = deficitKw <= 0
  return <span className={surplus ? 'surplus-text' : 'deficit-text'}>{heatBalance(deficitKw)}</span>
}

function TechCard({
  tech,
  params,
  config,
  plantSize,
  recommended,
  onChange,
}: {
  tech: TechResult
  params: TechParams
  config: Config
  plantSize: PlantSizeId
  recommended: boolean
  onChange: (patch: Partial<TechParams>) => void
}) {
  const band = config.efficiencyBands[tech.id] ?? {
    electric: [0, 80] as [number, number],
    thermal: [0, 80] as [number, number],
  }
  const costs = config.costBands[tech.id]?.[plantSize]
  if (!costs) return null
  return (
    <article className={recommended ? 'tech recommended' : 'tech'}>
      <p className="badge">{recommended ? 'Recommended' : ''}</p>
      <h3>
        {tech.name}
        <abbr className="star" title="Adjustable value on the systems map">
          *
        </abbr>
      </h3>
      <div className="pair">
        <p className="big-stat" data-testid={`pel-${tech.id}`}>
          {formatFixed(tech.pElKw, 0)} kW
          <span>Electric</span>
        </p>
        <p className="big-stat" data-testid={`qrec-${tech.id}`}>
          {formatFixed(tech.qRecKw, 0)} kW
          <span>Heat</span>
        </p>
      </div>
      <p className="meta" data-testid={`grid-${tech.id}`}>
        Grid offset {formatFixed(tech.gridOffsetPct, 0)}%
      </p>
      <p className="meta" data-testid={`heat-${tech.id}`}>
        <HeatText deficitKw={tech.thermalDeficitKw} />
      </p>
      <p className="meta">
        Thermal self-sufficiency{' '}
        {tech.thermalSelfSufficiencyPct === null
          ? 'n/a'
          : `${formatFixed(tech.thermalSelfSufficiencyPct, 0)}%`}
      </p>
      <p className="meta">CO₂ offset {formatFixed(tech.co2OffsetTonnePerYear, 0)} t/yr</p>
      <p className="npv-line" data-testid={`npv-${tech.id}`}>
        {formatUsd(tech.npvUsd)} NPV
      </p>
      <p className="meta">{formatPayback(tech.paybackYears)}</p>
      <p className="meta">Installed cost {formatUsd(tech.capexUsd)}</p>
      <Field
        id={`eta-el-${tech.id}`}
        label="Electric efficiency"
        value={params.etaEl * 100}
        min={band.electric[0]}
        max={band.electric[1]}
        step={1}
        unit="%"
        slider
        onChange={(value) => onChange({ etaEl: value / 100 })}
      />
      <Field
        id={`eta-th-${tech.id}`}
        label="Thermal efficiency"
        value={params.etaTh * 100}
        min={band.thermal[0]}
        max={band.thermal[1]}
        step={1}
        unit="%"
        slider
        onChange={(value) => onChange({ etaTh: value / 100 })}
      />
      <Field
        id={`capex-${tech.id}`}
        label="CAPEX"
        value={params.capexPerKw}
        min={costs.capexUsdPerKw[0]}
        max={costs.capexUsdPerKw[1]}
        step={50}
        unit="$/kW"
        slider
        onChange={(value) => onChange({ capexPerKw: value })}
      />
      <Field
        id={`opex-${tech.id}`}
        label="OPEX"
        value={params.opexPerKwh}
        min={costs.opexUsdPerKwh[0]}
        max={costs.opexUsdPerKwh[1]}
        step={0.0005}
        unit="$/kWh"
        slider
        onChange={(value) => onChange({ opexPerKwh: value })}
      />
      {tech.warning ? <p className="tiny-warning">{tech.warning}</p> : null}
      {tech.efficiencySumOverOne ? (
        <p className="tiny-warning">Electric and thermal efficiencies sum to more than 100%.</p>
      ) : null}
    </article>
  )
}

function BarChart({
  title,
  axisLabel,
  rows,
  reference,
  referenceLabel,
  formatValue,
  caption,
  wide = false,
}: {
  title: string
  axisLabel: string
  rows: { id: string; label: string; value: number; emphasize: boolean }[]
  reference?: number
  referenceLabel?: string
  formatValue: (value: number) => string
  caption: string
  wide?: boolean
}) {
  const width = 720
  const labelW = 132
  const valueW = 88
  const rowH = 28
  const plotX = labelW
  const plotW = width - labelW - valueW
  const plotBottom = 12 + rows.length * rowH
  const height = plotBottom + 22
  const dataMax = Math.max(0, ...rows.map((row) => row.value), reference ?? 0)
  const dataMin = Math.min(0, ...rows.map((row) => row.value), reference ?? 0)
  const span = dataMax - dataMin || 1
  const xOf = (value: number) => plotX + ((value - dataMin) / span) * plotW
  const summary = rows.map((row) => `${row.label} ${formatValue(row.value)}`).join(', ')

  return (
    <figure className={wide ? 'chart chart-wide' : 'chart'}>
      <h3>{title}</h3>
      {reference !== undefined && referenceLabel ? (
        <p className="caption">
          <span className="dash" />
          {referenceLabel}: {formatValue(reference)}
        </p>
      ) : null}
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${title}. ${summary}`}>
        {dataMin < 0 ? (
          <line className="zero-line" x1={xOf(0)} x2={xOf(0)} y1={8} y2={plotBottom} />
        ) : null}
        {reference !== undefined ? (
          <line className="reference" x1={xOf(reference)} x2={xOf(reference)} y1={8} y2={plotBottom} />
        ) : null}
        {rows.map((row, index) => {
          const y = 12 + index * rowH
          const start = xOf(Math.min(0, row.value))
          const end = xOf(Math.max(0, row.value))
          const fill = row.value < 0 ? 'var(--deficit)' : row.emphasize ? 'var(--teal)' : 'var(--bar)'
          return (
            <g key={row.id}>
              <text className="bar-label" x={8} y={y + 16}>
                {row.label}
              </text>
              <rect x={start} y={y + 4} width={Math.max(1, end - start)} height={14} fill={fill} />
              <text x={plotX + plotW + 8} y={y + 16}>
                {formatValue(row.value)}
              </text>
            </g>
          )
        })}
        <text x={plotX} y={height - 6}>
          {formatValue(dataMin)}
        </text>
        <text x={plotX + plotW} y={height - 6} textAnchor="end">
          {formatValue(dataMax)}
        </text>
        <text x={plotX + plotW / 2} y={height - 6} textAnchor="middle">
          {axisLabel}
        </text>
      </svg>
      <figcaption className="caption">{caption}</figcaption>
    </figure>
  )
}

function flowStep(span: number): number {
  if (span <= 200) return 5
  if (span <= 50_000) return 50
  if (span <= 100_000) return 100
  return 1000
}

function StatusPage({ title, message }: { title: string; message: string }) {
  return (
    <main className="page">
      <p className="eyebrow">Wastewater energy recovery</p>
      <h1>{title}</h1>
      <p className="lede">{message}</p>
    </main>
  )
}

export default function App() {
  const [config, setConfig] = useState<Config | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    fetchConfig(controller.signal)
      .then(setConfig)
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoadError(errorMessage(error))
      })
    return () => controller.abort()
  }, [])

  if (loadError) {
    return (
      <StatusPage
        title="Start the Python server"
        message={`The calculation server did not respond. Run npm run dev (or npm run api) and reload. ${loadError}`}
      />
    )
  }
  if (!config) return <StatusPage title="Loading" message="Connecting to the calculation server." />
  return <Analyzer config={config} />
}

function Analyzer({ config }: { config: Config }) {
  const opening = config.opening
  const hrtMin = config.hrtMinDays
  const [plantStateId, setPlantStateId] = useState(opening.stateId)
  const [plantSize, setPlantSize] = useState<PlantSizeId>(opening.plantSize)
  const [strength, setStrength] = useState<StrengthId>(opening.strength)
  const [feedstock, setFeedstock] = useState(opening.feedstock)
  const [hrtDays, setHrtDays] = useState(opening.hrtDays)
  const [tempC, setTempC] = useState(opening.tempC)
  const [assumptions, setAssumptions] = useState(opening.assumptions)
  const [technologies, setTechnologies] = useState(opening.technologies)
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [requestError, setRequestError] = useState<string | null>(null)
  const presetRequest = useRef(0)

  const inputs: AnalyzeInputs = useMemo(
    () => ({
      stateId: plantStateId,
      plantSize,
      ...feedstock,
      hrtDays,
      tempC,
      assumptions,
      technologies,
    }),
    [plantStateId, plantSize, feedstock, hrtDays, tempC, assumptions, technologies],
  )

  useEffect(() => {
    const controller = new AbortController()
    analyze(inputs, controller.signal)
      .then((result) => {
        setAnalysis(result)
        setRequestError(null)
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setRequestError(errorMessage(error))
      })
    return () => controller.abort()
  }, [inputs])

  const withPresets = (
    stateId: string,
    size: PlantSizeId,
    strengthId: StrengthId,
    apply: (presets: Presets) => void,
  ) => {
    const ticket = ++presetRequest.current
    fetchPresets(stateId, size, strengthId)
      .then((presets) => {
        if (ticket === presetRequest.current) apply(presets)
      })
      .catch((error: unknown) => setRequestError(errorMessage(error)))
  }

  if (!analysis) {
    return requestError ? (
      <StatusPage title="Calculation failed" message={requestError} />
    ) : (
      <StatusPage title="Loading" message="Running the opening plant." />
    )
  }

  const winner = analysis.technologies.find((tech) => tech.id === analysis.recommendation.technologyId)
  const qSludge = analysis.qSludgeM3d
  const volumeStep = Math.max(qSludge * 0.1, 0.1)
  const lines = equationLines(feedstock.flowM3d, analysis, assumptions)
  const hours = analysis.operatingHoursPerYear
  const location = analysis.location

  const patchFeed = (patch: Partial<typeof feedstock>) => {
    setFeedstock((current) => ({ ...current, ...patch }))
  }
  const patchAssumption = (key: keyof Assumptions, value: number) => {
    setAssumptions((current) => ({ ...current, [key]: value }))
  }
  const patchTech = (id: string, patch: Partial<TechParams>) => {
    setTechnologies((current) => current.map((tech) => (tech.id === id ? { ...tech, ...patch } : tech)))
  }

  const selectedSize = config.plantSizes.find((size) => size.id === plantSize) ?? config.plantSizes[1]
  const selectedStrength =
    config.wastewaterStrengths.find((row) => row.id === strength) ?? config.wastewaterStrengths[1]

  const selectState = (id: string) => {
    withPresets(id, plantSize, strength, ({ assumptions: preset }) => {
      setPlantStateId(id)
      setAssumptions((current) => ({
        ...current,
        electricityPriceUsdPerKwh: preset.electricityPriceUsdPerKwh,
        ambientTempC: preset.ambientTempC,
        gridEfKgPerKwh: preset.gridEfKgPerKwh,
        heatPriceUsdPerKwh: preset.heatPriceUsdPerKwh,
      }))
    })
  }
  const selectSize = (id: PlantSizeId) => {
    withPresets(plantStateId, id, strength, (presets) => {
      setPlantSize(id)
      setFeedstock((current) => ({ ...current, flowM3d: presets.feedstock.flowM3d }))
      setAssumptions((current) => ({
        ...current,
        heatPriceUsdPerKwh: presets.assumptions.heatPriceUsdPerKwh,
      }))
      setTechnologies((current) =>
        current.map((tech) => {
          const costs = presets.technologyCosts[tech.id]
          return costs ? { ...tech, ...costs } : tech
        }),
      )
    })
  }
  const selectStrength = (id: StrengthId) => {
    withPresets(plantStateId, plantSize, id, (presets) => {
      setStrength(id)
      setFeedstock((current) => ({
        ...current,
        codMgL: presets.feedstock.codMgL,
        vsMgL: presets.feedstock.vsMgL,
      }))
      setAssumptions((current) => ({ ...current, vsToTs: presets.assumptions.vsToTs }))
    })
  }

  const reset = () => {
    presetRequest.current++
    setPlantStateId(opening.stateId)
    setPlantSize(opening.plantSize)
    setStrength(opening.strength)
    setFeedstock(opening.feedstock)
    setHrtDays(opening.hrtDays)
    setTempC(opening.tempC)
    setAssumptions(opening.assumptions)
    setTechnologies(opening.technologies)
  }

  const chartRows = (value: (tech: TechResult) => number) =>
    analysis.technologies.map((tech) => ({
      id: tech.id,
      label: chartLabel(tech),
      value: value(tech),
      emphasize: tech.id === analysis.recommendation.technologyId,
    }))

  return (
    <main className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Wastewater energy recovery</p>
          <h1>Anaerobic digestion and combined heat and power</h1>
          <p className="lede">
            Size a digester from plant feedstock, then compare an internal combustion engine, microturbine,
            gas turbine, and fuel cell on the same biogas.
          </p>
          <p className="legend-note">
            <abbr className="star" title="Adjustable value on the systems map">
              *
            </abbr>
            Asterisks match the adjustable values on the systems map: digester volume, residence time,
            temperature, and each CHP technology.
          </p>
        </div>
        <button type="button" onClick={reset}>
          Reset to opening plant
        </button>
      </header>

      {requestError ? (
        <p className="caution" role="alert">
          The calculation server returned an error, so the results below may be out of date. {requestError}
        </p>
      ) : null}

      <section className="recommendation" aria-live="polite">
        <p className="eyebrow">Best configuration</p>
        <div className="recommendation-top">
          <h2 data-testid="recommendation-name">{analysis.recommendation.name}</h2>
          {analysis.recommendation.npvUsd !== null ? (
            <p className="npv-callout">
              <strong>{formatUsd(analysis.recommendation.npvUsd)}</strong>
              net present value
            </p>
          ) : null}
        </div>
        <p className="reason" data-testid="recommendation-reason">
          {analysis.recommendation.reason}
        </p>
        {analysis.recommendation.caution ? (
          <p className="caution">{analysis.recommendation.caution}</p>
        ) : null}
        {winner ? (
          <dl className="snapshot">
            <div>
              <dt>Grid offset</dt>
              <dd data-testid="winner-grid">{formatFixed(winner.gridOffsetPct, 0)}%</dd>
            </div>
            <div>
              <dt>Heat balance</dt>
              <dd data-testid="winner-heat">
                <HeatText deficitKw={winner.thermalDeficitKw} />
              </dd>
            </div>
            <div>
              <dt>CO₂ offset</dt>
              <dd>{formatFixed(winner.co2OffsetTonnePerYear, 0)} t/yr</dd>
            </div>
            <div>
              <dt>Payback</dt>
              <dd>{formatPayback(winner.paybackYears)}</dd>
            </div>
          </dl>
        ) : null}
        <ul className="notes">
          <li>{regimeSentence(tempC, analysis.regime)}</li>
          <li>{hrtSentence(analysis, config.hrtBand)}</li>
          <li>{olrSentence(analysis, config.olrBand)}</li>
        </ul>
      </section>

      <section className="inputs" aria-label="Plant and digester inputs">
        <article className="panel">
          <h3>Inputs and feedstock</h3>
          <div className="field">
            <label htmlFor="plant-state">Plant location</label>
            <select
              id="plant-state"
              value={plantStateId}
              onChange={(event) => selectState(event.target.value)}
            >
              {config.states.map((state) => (
                <option key={state.id} value={state.id}>
                  {state.name}
                </option>
              ))}
            </select>
          </div>
          <p className="link-note" data-testid="electricity-price">
            Commercial electricity price {formatFixed(location.commercialCentsPerKwh, 2)} ¢/kWh.
            Electric Choice state average, November 2026.
          </p>
          <p className="readout-label">Plant size</p>
          <div className="choices" role="radiogroup" aria-label="Plant size">
            {config.plantSizes.map((size) => (
              <button
                key={size.id}
                type="button"
                role="radio"
                aria-checked={plantSize === size.id}
                className={plantSize === size.id ? 'choice selected' : 'choice'}
                onClick={() => selectSize(size.id)}
              >
                {size.label}
              </button>
            ))}
          </div>
          <Field
            id="flow"
            label="Wastewater flow"
            slider
            value={feedstock.flowM3d}
            min={selectedSize.minM3d}
            max={selectedSize.maxM3d}
            step={flowStep(selectedSize.maxM3d - selectedSize.minM3d)}
            unit="m³/d"
            onChange={(value) => patchFeed({ flowM3d: value })}
          />
          <p className="readout-label">Wastewater strength</p>
          <div className="choices" role="radiogroup" aria-label="Wastewater strength">
            {config.wastewaterStrengths.map((row) => (
              <button
                key={row.id}
                type="button"
                role="radio"
                aria-checked={strength === row.id}
                className={strength === row.id ? 'choice selected' : 'choice'}
                onClick={() => selectStrength(row.id)}
              >
                {row.label}
              </button>
            ))}
          </div>
          <div className="readouts">
            <Readout label="COD" value={`${formatFixed(selectedStrength.codMgL, 0)} mg/L`} />
            <Readout label="Volatile solids" value={`${formatFixed(selectedStrength.vsMgL, 0)} mg/L`} />
            <Readout label="TSS" value={`${formatFixed(selectedStrength.tssMgL, 0)} mg/L`} />
            <Readout label="BOD5" value={`${formatFixed(selectedStrength.bodMgL, 0)} mg/L`} />
            <Readout label="Total solids" value={`${formatFixed(selectedStrength.tsMgL, 0)} mg/L`} />
            <Readout label="Solids mass" value={`${formatFixed(analysis.mSolidsKgD, 0)} kg/d`} />
          </div>
        </article>

        <article className="panel emphasis">
          <h3>Anaerobic digester</h3>
          <Field
            id="volume-m3"
            label="Volume"
            starred
            slider
            value={hrtDays * qSludge}
            min={qSludge * hrtMin}
            max={Math.max(qSludge * HRT_MAX, qSludge * hrtMin + volumeStep)}
            step={volumeStep}
            unit="m³"
            disabled={qSludge <= 0}
            onChange={(value) => {
              if (qSludge <= 0) return
              setHrtDays(roundForStep(clamp(value / qSludge, hrtMin, HRT_MAX), 0.1))
            }}
          />
          <Field
            id="hrt-days"
            label="Residence time"
            starred
            slider
            value={hrtDays}
            min={hrtMin}
            max={HRT_MAX}
            step={0.1}
            unit="days"
            onChange={setHrtDays}
          />
          <Field
            id="temp-c"
            label="Digester temperature"
            starred
            slider
            value={tempC}
            min={10}
            max={70}
            step={0.5}
            unit="°C"
            onChange={setTempC}
          />
          <p className="link-note">
            Volume and residence time stay linked by sludge flow of {formatFixed(qSludge, 1)} m³/d.
            HRT = V / Q_sludge. Residence time stays at {hrtMin} days or longer.
          </p>
          <div className="readouts">
            <Readout
              label="Digester efficiency"
              value={formatFixed(analysis.etaDig, 3)}
              testId="eta-dig"
            />
            <Readout label="Rate constant" value={`${formatFixed(analysis.kPerDay, 3)} /d`} />
            <Readout
              label="OLR"
              value={`${formatFixed(analysis.olrKgCodPerM3d, 2)} kg/m³·d`}
              testId="olr"
            />
            <Readout label="Regime" value={analysis.regime} testId="regime" />
          </div>
        </article>

        <article className="panel">
          <h3>Biogas</h3>
          <Field
            id="methane-pct"
            label="Methane content"
            slider
            value={assumptions.methaneFraction * 100}
            min={50}
            max={70}
            step={1}
            unit="%"
            onChange={(value) => patchAssumption('methaneFraction', value / 100)}
          />
          <div className="readouts">
            <Readout
              label="Biogas flow"
              value={`${formatFixed(analysis.qBiogasM3d, 0)} m³/d`}
              testId="biogas-flow"
            />
            <Readout label="Methane flow" value={`${formatFixed(analysis.qCh4M3d, 0)} m³/d`} />
            <Readout label="Energy content, LHV" value={`${formatFixed(analysis.lhvMjPerM3, 2)} MJ/m³`} />
            <Readout label="Fuel energy" value={`${formatFixed(analysis.fuelKw, 1)} kW`} testId="fuel-kw" />
          </div>
          <p className="link-note">
            Biogas volume uses {formatFixed(analysis.yBiogasM3PerKg, 3)} m³ per kg COD. Methane volume is
            that biogas times the selected methane content.
          </p>
        </article>
      </section>

      <section className="demand" aria-label="Plant energy demand">
        <div>
          <h3>Electricity demand</h3>
          <p className="figure" data-testid="power-demand">
            {formatFixed(analysis.pDemandKw, 0)} kW
          </p>
          <p className="note" data-testid="electricity-intensity">
            P_demand = Q_ww × {formatFixed(analysis.electricityIntensityKwhPerM3, 3)} kWh/m³ / 24 h.
            Intensity falls from 0.60 kWh/m³ below 5 MGD to 0.30 kWh/m³ above 50 MGD.
          </p>
        </div>
        <div>
          <h3>Heat demand</h3>
          <p className="figure" data-testid="heat-demand">
            {formatFixed(analysis.qDemandKw, 0)} kW
          </p>
          <p className="note">
            Sensible heat {formatFixed(analysis.sensibleHeatKw, 1)} kW, tank loss{' '}
            {formatFixed(analysis.tankLossKw, 1)} kW, other plant heat{' '}
            {formatFixed(assumptions.processHeatKw, 0)} kW. Temperature and volume change the first two.
          </p>
        </div>
      </section>

      <section>
        <div className="section-head">
          <h3>Equations</h3>
          <p>
            Biogas volume is Q_ww × ΔCOD × η_dig × Y_biogas. Methane volume is that biogas times the
            selected methane content. ΔCOD is the selected strength’s COD times the share routed to the
            digester. BOD5 and total solids describe the wastewater and are not used in the energy math.
          </p>
        </div>
        <ul className="equations">
          {lines.map((line) => (
            <li key={line.label}>
              <span>{line.label}</span>
              <span>{line.text}</span>
            </li>
          ))}
        </ul>
      </section>

      <section>
        <div className="section-head">
          <h3>CHP comparative analysis</h3>
          <p>
            These technologies use the same biogas. Electric efficiency, thermal efficiency, CAPEX, and
            OPEX are the adjustments for each starred technology. Useful heat is credited only up to plant
            demand.
          </p>
        </div>
        <div className="tech-grid">
          {analysis.technologies.map((tech) => {
            const params = technologies.find((row) => row.id === tech.id) ?? tech
            return (
              <TechCard
                key={tech.id}
                tech={tech}
                params={params}
                config={config}
                plantSize={plantSize}
                recommended={tech.id === analysis.recommendation.technologyId}
                onChange={(patch) => patchTech(tech.id, patch)}
              />
            )
          })}
        </div>
      </section>

      <section>
        <div className="section-head">
          <h3>Energy balances and plant offsets</h3>
          <p>Teal marks the recommended technology. The dashed line is plant demand.</p>
        </div>
        <div className="chart-grid">
          <BarChart
            title="Electric output by technology"
            axisLabel="Power (kW)"
            rows={chartRows((tech) => tech.pElKw)}
            reference={analysis.pDemandKw}
            referenceLabel="Plant electricity demand"
            formatValue={(value) => `${formatFixed(value, 0)} kW`}
            caption="Steady output from the current digester design. Grid offset is electric output divided by plant demand."
          />
          <BarChart
            title="Recovered heat by technology"
            axisLabel="Heat (kW)"
            rows={chartRows((tech) => tech.qRecKw)}
            reference={analysis.qDemandKw}
            referenceLabel="Plant heat demand"
            formatValue={(value) => `${formatFixed(value, 0)} kW`}
            caption="Steady recovered heat. Output above the dashed line is surplus that is not given a cash credit."
          />
          <BarChart
            title="Net present value by technology"
            axisLabel="NPV (USD)"
            wide
            rows={chartRows((tech) => tech.npvUsd)}
            formatValue={formatCompactUsd}
            caption={`${assumptions.projectLifeYears}-year net present value at a ${formatFixed(assumptions.discountRate * 100, 1)}% discount rate, using ${formatFixed(hours, 0)} operating hours per year.`}
          />
        </div>
      </section>

      <details className="assumptions">
        <summary>Assumptions and plant constants</summary>
        <p className="note">
          Electricity price, ambient temperature, and grid CO₂ follow the selected state. Heat price
          follows the state and the plant size. The methane yield anchor is{' '}
          {formatFixed(assumptions.yCh4M3PerKg, 2)} m³ CH₄/kg COD at{' '}
          {formatFixed(config.methaneYieldAnchor * 100, 0)}% methane. The digester rate is{' '}
          {formatFixed(assumptions.kRefPerDay, 2)} d⁻¹ at {formatFixed(assumptions.tRefC, 0)}°C with a{' '}
          {formatFixed(assumptions.theta, 2)} temperature coefficient. The cash flow uses {formatFixed(hours, 0)}{' '}
          hours per year.
        </p>
        <div className="readouts" data-testid="state-assumptions">
          <Readout
            label="Ambient temperature"
            value={`${formatFixed(location.ambientC, 1)} °C`}
            testId="ambient-temp"
          />
          <Readout
            label="Grid CO₂"
            value={`${formatFixed(location.gridEfKgPerKwh, 3)} kg/kWh`}
            testId="grid-ef"
          />
          <Readout
            label="Heat price"
            value={`$${formatFixed(assumptions.heatPriceUsdPerKwh, 4)}/kWh`}
            testId="heat-price"
          />
        </div>
        <p className="link-note" data-testid="state-assumption-note">
          {`Ambient temperature is the average annual temperature for ${location.name}, 1971–2000. Grid CO₂ is the 2010 eGRID state average. Heat price uses the EIA ${location.gasPrice.year} ${location.gasPrice.sector} natural gas price, ${formatFixed(location.gasPrice.usdPerMcf, 2)} $/Mcf${location.gasPrice.year === 2024 ? '. The 2025 price is not published' : ''}.`}
        </p>
        <div className="assumption-grid">
          <Field id="solids-capture" label="Solids capture" value={assumptions.solidsCapture * 100} min={10} max={100} step={1} unit="%" onChange={(value) => patchAssumption('solidsCapture', value / 100)} />
          <Field id="thickened" label="Thickened sludge" value={assumptions.thickenedKgM3} min={10} max={80} step={1} unit="kg/m³" onChange={(value) => patchAssumption('thickenedKgM3', value)} />
          <Field id="cod-capture" label="COD routed to digester" value={assumptions.codToDigester * 100} min={10} max={100} step={1} unit="%" onChange={(value) => patchAssumption('codToDigester', value / 100)} />
          <Field id="sludge-temp" label="Sludge temperature" value={assumptions.sludgeTempC} min={0} max={30} step={1} unit="°C" onChange={(value) => patchAssumption('sludgeTempC', value)} />
          <Field id="u-value" label="Tank heat loss U" value={assumptions.heatLossWPerM2K} min={0} max={5} step={0.1} unit="W/m²·K" onChange={(value) => patchAssumption('heatLossWPerM2K', value)} />
          <Field id="process-heat" label="Other plant heat" value={assumptions.processHeatKw} min={0} max={200} step={1} unit="kW" onChange={(value) => patchAssumption('processHeatKw', value)} />
          <Field id="discount" label="Discount rate" value={assumptions.discountRate * 100} min={0} max={20} step={0.5} unit="%" onChange={(value) => patchAssumption('discountRate', value / 100)} />
          <Field id="life" label="Project life" value={assumptions.projectLifeYears} min={1} max={40} step={1} unit="years" onChange={(value) => patchAssumption('projectLifeYears', value)} />
          <Field id="capacity" label="Capacity factor" value={assumptions.capacityFactor * 100} min={50} max={100} step={1} unit="%" onChange={(value) => patchAssumption('capacityFactor', value / 100)} />
        </div>
      </details>

      <p className="footer-note">
        Yields, efficiencies, and prices are screening defaults for comparing configurations. They are not a
        vendor quote or a final design.
      </p>
    </main>
  )
}
