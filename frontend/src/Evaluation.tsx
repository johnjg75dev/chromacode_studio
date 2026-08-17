import { useEffect, useMemo, useRef, useState } from 'react'
import { startEvaluation, websocketUrl } from './api'
import type { ConditionMetrics, EvaluationClassifier, EvaluationCondition, EvaluationJob, EvaluationResult } from './evaluationTypes'
import type { ModelInfo, Profile } from './types'

function EvalSection({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="eval-section"><div className="eval-section-title"><span>{title}</span></div>{children}</section>
}

function EvalRange({ label, value, min, max, step = 1, unit = '', onChange }: { label: string; value: number; min: number; max: number; step?: number; unit?: string; onChange: (value: number) => void }) {
  return <label className="eval-range"><span>{label}</span><input type="range" min={min} max={max} step={step} value={value} onChange={event => onChange(Number(event.target.value))} /><output>{value}{unit}</output></label>
}

function pct(value: number, digits = 1) { return `${(value * 100).toFixed(digits)}%` }
function scoreColor(value: number) {
  const hue = Math.max(0, Math.min(135, value * 135))
  return `hsl(${hue} 72% 48%)`
}
function deltaColor(value: number) {
  if (Math.abs(value) < 0.001) return 'rgba(88,112,137,.16)'
  const alpha = Math.min(.8, .15 + Math.abs(value) * 4)
  return value > 0 ? `rgba(53,233,145,${alpha})` : `rgba(255,102,84,${alpha})`
}

function ConfusionMatrix({ metrics, colors }: { metrics: ConditionMetrics; colors: string[] }) {
  const rowMax = metrics.confusion.map(row => Math.max(1, row.reduce((sum, value) => sum + value, 0)))
  return <div className="confusion-wrap">
    <div className="confusion-grid" style={{ gridTemplateColumns: '26px repeat(8, minmax(25px, 1fr))' }}>
      <i />{colors.map((color, index) => <b key={index} style={{ color }}>{index}</b>)}
      {metrics.confusion.map((row, r) => <div className="confusion-row" key={r} style={{ display: 'contents' }}>
        <b style={{ color: colors[r] }}>{r}</b>
        {row.map((value, c) => {
          const normalized = value / rowMax[r]
          const correct = r === c
          return <span key={c} title={`True ${r} → predicted ${c}: ${value} (${pct(normalized)})`} style={{ background: correct ? `rgba(53,233,145,${.08 + normalized * .75})` : `rgba(255,102,84,${normalized * .8})` }}><strong>{value}</strong><small>{pct(normalized, 0)}</small></span>
        })}
      </div>)}
    </div>
    <div className="axis-note">ROWS = TRUE COLOR · COLUMNS = PREDICTED COLOR</div>
  </div>
}

function CalibrationPlot({ metrics }: { metrics: ConditionMetrics }) {
  const width = 340, height = 145, pad = 22
  const points = metrics.calibration_bins.filter(bin => bin.count > 0).map(bin => {
    const x = pad + bin.confidence * (width - pad * 2)
    const y = height - pad - bin.accuracy * (height - pad * 2)
    return `${x},${y}`
  }).join(' ')
  return <svg className="calibration-chart" viewBox={`0 0 ${width} ${height}`}>
    <line className="perfect" x1={pad} y1={height - pad} x2={width - pad} y2={pad} />
    {[0, .25, .5, .75, 1].map(value => <g key={value}><line x1={pad} x2={width - pad} y1={height - pad - value * (height - pad * 2)} y2={height - pad - value * (height - pad * 2)} /><text x="2" y={height - pad - value * (height - pad * 2) + 3}>{Math.round(value * 100)}</text></g>)}
    <polyline points={points} />
    {metrics.calibration_bins.filter(bin => bin.count > 0).map((bin, index) => <circle key={index} cx={pad + bin.confidence * (width - pad * 2)} cy={height - pad - bin.accuracy * (height - pad * 2)} r={Math.max(2, Math.min(6, Math.sqrt(bin.count) / 3))}><title>{`Confidence ${pct(bin.confidence)} · Accuracy ${pct(bin.accuracy)} · n=${bin.count}`}</title></circle>)}
  </svg>
}

function RobustnessChart({ result, family }: { result: EvaluationResult; family: string }) {
  const conditions = result.conditions.filter(condition => family === 'all' ? true : condition.family === family)
  const width = 900, height = 230, left = 36, right = 12, top = 14, bottom = 40
  const palette = ['#18d8ef', '#35e991', '#f6c94a', '#9b70ff', '#ff6654', '#e9f1fa', '#ff5ec4']
  const x = (index: number) => left + index / Math.max(1, conditions.length - 1) * (width - left - right)
  const y = (value: number) => top + (1 - value) * (height - top - bottom)
  return <div className="robustness-chart-wrap"><svg className="robustness-chart" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
    {[0, .25, .5, .75, 1].map(value => <g key={value}><line x1={left} x2={width - right} y1={y(value)} y2={y(value)} /><text x="2" y={y(value) + 3}>{Math.round(value * 100)}</text></g>)}
    {result.classifiers.map((classifier, classifierIndex) => {
      const points = conditions.map((condition, index) => `${x(index)},${y(classifier.conditions[condition.id].accuracy)}`).join(' ')
      return <polyline key={classifier.id} points={points} style={{ stroke: palette[classifierIndex % palette.length] }}><title>{classifier.name}</title></polyline>
    })}
    {conditions.map((condition, index) => <text className="x-label" key={condition.id} x={x(index)} y={height - 5} transform={`rotate(-35 ${x(index)} ${height - 5})`}>{condition.label}</text>)}
  </svg><div className="chart-model-legend">{result.classifiers.map((classifier, index) => <span key={classifier.id}><i style={{ background: palette[index % palette.length] }} />{classifier.name} · R{classifier.spatial_radius} {classifier.context_side}×{classifier.context_side}</span>)}</div></div>
}

function MetricStrip({ metrics }: { metrics: ConditionMetrics }) {
  const items = [
    ['Accuracy', pct(metrics.accuracy, 2)], ['Balanced', pct(metrics.balanced_accuracy, 2)],
    ['Macro F1', pct(metrics.macro_f1, 2)], ['Top-2', pct(metrics.top2_accuracy, 2)],
    ['ECE', metrics.ece.toFixed(4)], ['Log loss', metrics.log_loss.toFixed(4)],
    ['Brier', metrics.brier_score.toFixed(4)], ['Confidence', pct(metrics.mean_confidence, 1)],
    ['Margin', metrics.mean_margin.toFixed(3)], ['Latency', `${metrics.microseconds_per_sample.toFixed(2)} μs/sample`],
  ]
  return <div className="eval-metric-strip">{items.map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
}

export default function Evaluation({ profile, models, activeModel, setActiveModel }: { profile: Profile; models: ModelInfo[]; activeModel: string; setActiveModel: (id: string) => void }) {
  const [selectedModels, setSelectedModels] = useState<string[]>(() => models.map(model => model.id))
  const [includeBaseline, setIncludeBaseline] = useState(true)
  const [samples, setSamples] = useState(150)
  const [limits, setLimits] = useState({ noise: 64, cast: 0.35, bleed: 0.4, calibration: 40 })
  const [job, setJob] = useState<EvaluationJob | null>(null)
  const [error, setError] = useState('')
  const [selectedClassifier, setSelectedClassifier] = useState('')
  const [selectedCondition, setSelectedCondition] = useState('baseline')
  const [family, setFamily] = useState('all')
  const socketRef = useRef<WebSocket | null>(null)

  useEffect(() => {
    setSelectedModels(current => {
      const valid = current.filter(id => models.some(model => model.id === id))
      const additions = models.map(model => model.id).filter(id => !valid.includes(id))
      return [...valid, ...additions]
    })
  }, [models])
  useEffect(() => () => socketRef.current?.close(), [])

  async function run() {
    setError('')
    try {
      const created = await startEvaluation({
        profile, model_ids: selectedModels, include_deterministic: includeBaseline,
        samples_per_class: samples, max_noise: limits.noise,
        max_color_cast: limits.cast, max_contamination: limits.bleed,
        max_calibration_error: limits.calibration,
      })
      setJob(created)
      const ws = new WebSocket(websocketUrl(`/ws/evaluations/${created.id}`)); socketRef.current = ws
      ws.onmessage = event => {
        const update = JSON.parse(String(event.data)) as EvaluationJob
        setJob(update)
        if (update.state === 'complete' && update.result) {
          setSelectedClassifier(update.result.leaderboard[0]?.id ?? update.result.classifiers[0]?.id ?? '')
          setSelectedCondition('baseline')
          ws.close()
        }
      }
      ws.onerror = () => setError('Evaluation progress socket disconnected.')
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)) }
  }

  const result = job?.result
  const classifier = result?.classifiers.find(item => item.id === selectedClassifier) ?? result?.classifiers[0]
  const condition = result?.conditions.find(item => item.id === selectedCondition) ?? result?.conditions[0]
  const metrics = classifier && condition ? classifier.conditions[condition.id] : null
  const families = useMemo(() => result ? ['all', ...Array.from(new Set(result.conditions.map(item => item.family)))] : ['all'], [result])
  const selectedCount = selectedModels.length + (includeBaseline ? 1 : 0)

  return <div className="evaluation-layout">
    <aside className="evaluation-config eval-scroll">
      <EvalSection title="Classifiers under test">
        <label className="eval-check baseline"><input type="checkbox" checked={includeBaseline} onChange={event => setIncludeBaseline(event.target.checked)} /><span className="classifier-icon deterministic">◆</span><div><strong>Deterministic baseline</strong><small>Affine correction + nearest RGB</small></div></label>
        {models.map(model => <label className="eval-check" key={model.id}><input type="checkbox" checked={selectedModels.includes(model.id)} onChange={event => setSelectedModels(current => event.target.checked ? [...current, model.id] : current.filter(id => id !== model.id))} /><span className="classifier-icon">◇</span><div><strong>{model.architecture_label}</strong><small>R{model.spatial_radius} {model.context_side}×{model.context_side} · D{model.depth} · W{model.width} · {model.parameters.toLocaleString()} params · test {pct(model.test_accuracy)}</small></div></label>)}
        {!models.length && <p className="eval-note">Train two or more models in AI Trainer for a comparative report. The deterministic baseline can still be profiled by itself.</p>}
        <div className="selection-count">{selectedCount} CLASSIFIER{selectedCount === 1 ? '' : 'S'} SELECTED</div>
      </EvalSection>
      <EvalSection title="Evaluation resolution">
        <EvalRange label="Samples / class / condition" value={samples} min={25} max={1000} step={25} onChange={setSamples} />
        <div className="eval-workload"><span>CONDITIONS</span><strong>32</strong><span>EST. PREDICTIONS</span><strong>{(selectedCount * 32 * samples * 8).toLocaleString()}</strong></div>
      </EvalSection>
      <EvalSection title="Stress envelope">
        <EvalRange label="Sensor noise σ" value={limits.noise} min={8} max={120} step={4} onChange={noise => setLimits(current => ({ ...current, noise }))} />
        <EvalRange label="Color cast" value={limits.cast} min={0.05} max={0.8} step={0.05} onChange={cast => setLimits(current => ({ ...current, cast }))} />
        <EvalRange label="Cell bleed" value={limits.bleed} min={0.05} max={0.7} step={0.05} unit="" onChange={bleed => setLimits(current => ({ ...current, bleed }))} />
        <EvalRange label="Calibration σ" value={limits.calibration} min={4} max={100} step={4} onChange={calibration => setLimits(current => ({ ...current, calibration }))} />
        <p className="eval-note">Each classifier sees the exact same seeded samples across exposure, white balance, gamma, blur/cell bleed, calibration, compression and compound degradation families.</p>
      </EvalSection>
      <button className="eval-run" disabled={selectedCount === 0 || (job != null && !['complete', 'failed'].includes(job.state))} onClick={run}>▶ RUN COMPARATIVE EVALUATION</button>
      {job && <div className="eval-progress-card"><div><span>{job.state.toUpperCase()}</span><strong>{Math.round(job.progress * 100)}%</strong></div><div className="eval-progress"><i style={{ width: `${job.progress * 100}%` }} /></div><small>{job.current_classifier ?? 'Preparing datasets'}{job.current_condition ? ` · ${job.current_condition}` : ''}</small><small>{job.completed_steps} / {job.total_steps || '—'} benchmark steps</small></div>}
      {error && <div className="eval-error">{error}</div>}
    </aside>

    <main className="evaluation-main eval-scroll">
      {!result ? <div className="evaluation-empty"><div className="eval-radar">◎</div><h2>CONDITION-AWARE MODEL LAB</h2><p>Run a seeded benchmark to compare every classifier at per-condition, per-color, confidence-calibration and latency level.</p><div className="empty-capabilities"><span>32 optical conditions</span><span>8×8 confusion matrices</span><span>Precision / recall / F1</span><span>Pairwise wins and losses</span><span>Confidence calibration</span><span>Robustness curves</span></div></div> : <>
        <header className="evaluation-report-header"><div><span>COMPARATIVE REPORT</span><h2>{result.classifiers.length} CLASSIFIERS · {result.conditions.length} CONDITIONS · {result.total_predictions.toLocaleString()} PREDICTIONS</h2></div><a href={`/api/evaluations/${result.evaluation_id}/download`} className="eval-download">↓ FULL JSON</a></header>

        <EvalSection title="Robustness leaderboard">
          <div className="leaderboard-table"><div className="leaderboard-head"><span>#</span><span>Classifier</span><span>Context</span><span>Robustness</span><span>Overall</span><span>Macro F1</span><span>Worst case</span><span>ECE ↓</span><span>Latency ↓</span></div>{result.leaderboard.map((row, index) => <button key={row.id} className={selectedClassifier === row.id ? 'selected' : ''} onClick={() => setSelectedClassifier(row.id)}><b>{index + 1}</b><span>{row.name}</span><span className="context-cell">R{row.spatial_radius} · {2 * row.spatial_radius + 1}×{2 * row.spatial_radius + 1}</span><strong style={{ color: scoreColor(row.robustness_score) }}>{pct(row.robustness_score, 2)}</strong><span>{pct(row.overall_accuracy, 2)}</span><span>{pct(row.macro_f1, 2)}</span><span>{pct(row.worst_accuracy, 2)}</span><span>{row.ece.toFixed(4)}</span><span>{row.microseconds_per_sample.toFixed(2)} μs</span></button>)}</div>
        </EvalSection>

        <EvalSection title="Accuracy by exact optical condition">
          <div className="condition-heatmap"><div className="heatmap-header"><span>CLASSIFIER</span>{result.conditions.map(item => <button key={item.id} className={selectedCondition === item.id ? 'selected' : ''} onClick={() => setSelectedCondition(item.id)} title={`${item.family} · severity ${pct(item.severity)}`}>{item.label}</button>)}</div>{result.classifiers.map(item => <div className="heatmap-row" key={item.id}><button className={selectedClassifier === item.id ? 'selected name' : 'name'} onClick={() => setSelectedClassifier(item.id)}>{item.name} · R{item.spatial_radius}</button>{result.conditions.map(conditionItem => { const value = item.conditions[conditionItem.id].accuracy; return <button key={conditionItem.id} className={selectedCondition === conditionItem.id ? 'selected score' : 'score'} onClick={() => { setSelectedClassifier(item.id); setSelectedCondition(conditionItem.id) }} style={{ background: `color-mix(in srgb, ${scoreColor(value)} ${20 + value * 65}%, #0e1725)` }} title={`${item.name}\n${conditionItem.label}\nAccuracy ${pct(value, 2)}\nF1 ${pct(item.conditions[conditionItem.id].macro_f1, 2)}`}>{pct(value, 0)}</button>})}</div>)}</div>
        </EvalSection>

        <EvalSection title="Degradation response curves">
          <div className="family-filter">{families.map(item => <button key={item} className={family === item ? 'active' : ''} onClick={() => setFamily(item)}>{item.toUpperCase()}</button>)}</div>
          <RobustnessChart result={result} family={family} />
        </EvalSection>

        <EvalSection title="Pairwise advantage matrix · row minus column">
          <div className="pairwise-grid" style={{ gridTemplateColumns: `180px repeat(${result.classifiers.length}, minmax(82px,1fr))` }}><i />{result.classifiers.map(item => <b key={item.id}>{item.name}</b>)}{result.classifiers.map(row => <div key={row.id} style={{ display: 'contents' }}><strong>{row.name}</strong>{result.classifiers.map(column => { const pair = result.pairwise.find(item => item.row === row.id && item.column === column.id)!; return <span key={column.id} style={{ background: deltaColor(pair.mean_delta) }} title={`${row.name} vs ${column.name}\nWins ${pair.wins} · ties ${pair.ties} · losses ${pair.losses}`}><b>{pair.mean_delta >= 0 ? '+' : ''}{(pair.mean_delta * 100).toFixed(2)}</b><small>{pair.wins}W/{pair.losses}L</small></span>})}</div>)}</div>
        </EvalSection>
      </>}
    </main>

    <aside className="evaluation-detail eval-scroll">
      <EvalSection title="Microscope view">
        {result && classifier && condition && metrics ? <>
          <label className="eval-select-label">CLASSIFIER<select value={classifier.id} onChange={event => setSelectedClassifier(event.target.value)}>{result.classifiers.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <label className="eval-select-label">CONDITION<select value={condition.id} onChange={event => setSelectedCondition(event.target.value)}>{result.conditions.map(item => <option key={item.id} value={item.id}>{item.family} · {item.label}</option>)}</select></label>
          <div className="condition-card"><div><span>{condition.family.toUpperCase()}</span><strong>{condition.label}</strong></div><b>SEVERITY {pct(condition.severity, 0)}</b>{Object.entries(condition).filter(([key]) => !['id', 'label', 'family', 'severity'].includes(key)).map(([key, value]) => <small key={key}>{key.replace('_', ' ')} <strong>{typeof value === 'number' ? value.toFixed(3) : value}</strong></small>)}</div>
          <div className="spatial-model-card"><span>SPATIAL RECEPTIVE NEIGHBORHOOD</span><strong>R{classifier.spatial_radius} · {classifier.context_side} × {classifier.context_side}</strong><small>{classifier.context_side ** 2} cells · {classifier.input_dim} flattened features</small></div>
          <MetricStrip metrics={metrics} />
          {classifier.id !== 'deterministic' ? <button className="use-decoder" onClick={() => setActiveModel(classifier.id)}>{activeModel === classifier.id ? '✓ ACTIVE IN DECODER' : 'USE THIS MODEL IN DECODER'}</button> : <button className="use-decoder baseline" onClick={() => setActiveModel('')}>{!activeModel ? '✓ DETERMINISTIC DECODER ACTIVE' : 'USE DETERMINISTIC DECODER'}</button>}
        </> : <p className="eval-note">Complete an evaluation to inspect a classifier and condition.</p>}
      </EvalSection>
      {metrics && result && <>
        <EvalSection title="8 × 8 confusion matrix"><ConfusionMatrix metrics={metrics} colors={result.classes.map(item => item.color)} /></EvalSection>
        <EvalSection title="Per-color precision / recall / F1">
          <div className="per-class-detail"><div className="per-class-head"><span>Color</span><span>P</span><span>R</span><span>F1</span><span>FP</span><span>FN</span></div>{metrics.per_class.map(item => <div key={item.class_id}><b style={{ background: result.classes[item.class_id].color }}>{item.class_id}</b><span>{pct(item.precision, 1)}</span><span>{pct(item.recall, 1)}</span><strong style={{ color: scoreColor(item.f1) }}>{pct(item.f1, 1)}</strong><span>{item.false_positives}</span><span>{item.false_negatives}</span></div>)}</div>
        </EvalSection>
        <EvalSection title="Confidence calibration · accuracy vs confidence"><CalibrationPlot metrics={metrics} /><div className="calibration-summary"><span>ECE <strong>{metrics.ece.toFixed(4)}</strong></span><span>Brier <strong>{metrics.brier_score.toFixed(4)}</strong></span><span>Mean margin <strong>{metrics.mean_margin.toFixed(4)}</strong></span></div></EvalSection>
      </>}
    </aside>
  </div>
}
