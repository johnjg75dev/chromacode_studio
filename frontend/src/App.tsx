import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createReceiver, createStream, decodeBlob, formatBytes, getModels, request, sendReceiverFrame, trainModel, websocketUrl } from './api'
import Evaluation from './Evaluation'
import type { Activation, DecodeInfo, ECC, HistoryPoint, ModelArchitecture, ModelInfo, Profile, ReceiverStatus, Shape, StreamInfo, TrainJob } from './types'

const DEFAULT_PALETTE = ['#0D0D0D', '#F0F0F0', '#E8281E', '#1EC022', '#1E3DE8', '#F0D010', '#0CD8E0', '#D81CD0']
const PALETTE_NAMES = ['Ink', 'Paper', 'Signal', 'Lime', 'Royal', 'Solar', 'Aqua', 'Magenta']
const VERSION_CELL: Record<number, number> = { 1: 12, 2: 10, 3: 8, 4: 6 }
const GRID_SIZE: Record<number, number> = { 1: 32, 2: 48, 3: 64, 4: 96 }

type Tab = 'studio' | 'transmit' | 'receive' | 'ai' | 'evaluate'

function Section({ title, children, tone = 'cyan' }: { title: string; children: React.ReactNode; tone?: 'cyan' | 'violet' | 'green' }) {
  return <section className={`section ${tone}`}><div className="section-title"><span>{title}</span></div>{children}</section>
}

function Segments<T extends string | number>({ values, value, onChange, label }: { values: { value: T; label: string }[]; value: T; onChange: (value: T) => void; label?: string }) {
  return <div className="segments" aria-label={label}>{values.map(item => <button key={item.value} type="button" className={value === item.value ? 'active' : ''} onClick={() => onChange(item.value)}>{item.label}</button>)}</div>
}

function Metric({ label, value, accent }: { label: string; value: React.ReactNode; accent?: string }) {
  return <div className="metric"><span>{label}</span><strong style={accent ? { color: accent } : undefined}>{value}</strong></div>
}

function minColorDistance(colors: string[]): number {
  const rgb = colors.map(color => [1, 3, 5].map(offset => parseInt(color.slice(offset, offset + 2), 16)))
  let best = Infinity
  for (let i = 0; i < rgb.length; i++) for (let j = i + 1; j < rgb.length; j++) {
    best = Math.min(best, Math.sqrt(rgb[i].reduce((sum, channel, k) => sum + (channel - rgb[j][k]) ** 2, 0)))
  }
  return best
}

function Progress({ value, tone = 'cyan' }: { value: number; tone?: 'cyan' | 'green' | 'yellow' | 'red' | 'violet' }) {
  return <div className="progress"><i className={tone} style={{ width: `${Math.max(0, Math.min(100, value * 100))}%` }} /></div>
}

interface StudioProps {
  profile: Profile
  setProfile: React.Dispatch<React.SetStateAction<Profile>>
  stream: StreamInfo | null
  setStream: (stream: StreamInfo | null) => void
  openTab: (tab: Tab) => void
  activeModel: string
}

function Studio({ profile, setProfile, stream, setStream, openTab, activeModel }: StudioProps) {
  const [sourceMode, setSourceMode] = useState<'message' | 'file'>('message')
  const [message, setMessage] = useState('CHROMACODE Studio Pro · Infinite fountain stream · Start receiving at any point.')
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [test, setTest] = useState<DecodeInfo | null>(null)
  const [simulation, setSimulation] = useState({ blur: 0, brightness: 100, contrast: 100, saturation: 100 })
  const distance = useMemo(() => minColorDistance(profile.palette), [profile.palette])

  const patch = <K extends keyof Profile>(key: K, value: Profile[K]) => setProfile(current => ({ ...current, [key]: value }))
  const setColor = (index: number, color: string) => setProfile(current => ({ ...current, palette: current.palette.map((item, i) => i === index ? color.toUpperCase() : item) }))

  async function buildStream() {
    setBusy(true); setError(''); setTest(null)
    try {
      let blob: Blob
      let filename: string
      if (sourceMode === 'file') {
        if (!file) throw new Error('Choose a file first.')
        blob = file; filename = file.name
      } else {
        blob = new Blob([message], { type: 'text/plain;charset=utf-8' }); filename = 'message.txt'
      }
      const created = await createStream(blob, filename, profile, sourceMode === 'message')
      setStream(created)
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)) }
    finally { setBusy(false) }
  }

  async function selfTest() {
    if (!stream) return
    setBusy(true); setError('')
    try {
      const response = await fetch(`/api/streams/${stream.id}/frames/0.png`)
      const blob = await response.blob()
      const result = await decodeBlob(blob, stream.profile, activeModel || undefined)
      setTest(result as unknown as DecodeInfo)
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)) }
    finally { setBusy(false) }
  }

  const filter = `blur(${simulation.blur}px) brightness(${simulation.brightness}%) contrast(${simulation.contrast}%) saturate(${simulation.saturation}%)`

  return <div className="workspace studio-grid">
    <aside className="panel design-panel scroll">
      <Section title="Wire profile">
        <label className="field-label">Version / matrix</label>
        <Segments value={profile.version} onChange={version => setProfile(current => ({ ...current, version, cell_px: VERSION_CELL[version] }))} values={([1, 2, 3, 4] as const).map(v => ({ value: v, label: `V${v} ${GRID_SIZE[v]}²` }))} />
        <label className="field-label">Reed–Solomon level</label>
        <Segments value={profile.ecc} onChange={value => patch('ecc', value)} values={(['L', 'M', 'Q', 'H'] as ECC[]).map(v => ({ value: v, label: `${v} ${[7, 15, 25, 33][['L', 'M', 'Q', 'H'].indexOf(v)]}%` }))} />
        <label className="field-label">Mask</label>
        <Segments value={profile.mask} onChange={value => patch('mask', value)} values={[{ value: -1, label: 'AUTO' }, ...[0, 1, 2, 3].map(value => ({ value, label: `M${value}` }))]} />
      </Section>

      <Section title="Palette · 3 bits/cell">
        <div className="palette-grid">{profile.palette.map((color, index) => <label className="swatch" key={index} title={`${index.toString(2).padStart(3, '0')} · ${PALETTE_NAMES[index]} · ${color}`} style={{ background: color }}><input type="color" value={color} onChange={event => setColor(index, event.target.value)} /><small>{index}</small></label>)}</div>
        <div className="distance-row"><span>MIN RGB Δ</span><strong className={distance >= 180 ? 'good' : distance >= 110 ? 'warn' : 'bad'}>{Math.round(distance)} / 441</strong></div>
        <Progress value={distance / 441} tone={distance >= 180 ? 'green' : distance >= 110 ? 'yellow' : 'red'} />
        <button className="link-button" onClick={() => patch('palette', [...DEFAULT_PALETTE])}>Restore specification palette</button>
      </Section>

      <Section title="Rendering">
        <label className="field-label">Data-cell shape</label>
        <select value={profile.shape} onChange={event => patch('shape', event.target.value as Shape)}>
          {(['solid', 'circle', 'diamond', 'triangle', 'cross', 'ring', 'gradient', 'stripes'] as Shape[]).map(shape => <option key={shape} value={shape}>{shape[0].toUpperCase() + shape.slice(1)}{shape === 'solid' ? ' · spec' : ' · custom'}</option>)}
        </select>
        <Range label="Cell size" value={profile.cell_px} min={3} max={24} unit="px" onChange={value => patch('cell_px', value)} />
        <Range label="Quiet zone" value={profile.quiet_zone} min={2} max={8} unit=" cells" onChange={value => patch('quiet_zone', value)} />
      </Section>
    </aside>

    <main className="studio-center">
      <div className="source-bar">
        <Segments value={sourceMode} onChange={setSourceMode} values={[{ value: 'message', label: 'MESSAGE' }, { value: 'file', label: 'FILE · ANY SIZE' }]} />
        <span className="source-note">Input is streamed to disk; no application size cap.</span>
      </div>
      <div className="source-input">
        {sourceMode === 'message' ? <textarea value={message} onChange={event => setMessage(event.target.value)} placeholder="Type or paste a message of any length…" /> :
          <label className={`drop-zone ${file ? 'has-file' : ''}`} onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); setFile(event.dataTransfer.files[0] ?? null) }}>
            <input type="file" onChange={event => setFile(event.target.files?.[0] ?? null)} />
            <span className="drop-icon">⇧</span><strong>{file ? file.name : 'Drop a file or click to browse'}</strong><small>{file ? formatBytes(file.size) : 'Binary-safe · streamed upload · SHA-256 verified on receive'}</small>
          </label>}
        <button className="primary create-button" disabled={busy || (sourceMode === 'file' && !file)} onClick={buildStream}>{busy ? 'ENCODING…' : stream ? 'REBUILD STREAM' : 'CREATE FOUNTAIN STREAM'}</button>
      </div>
      {error && <div className="alert error">{error}</div>}

      <div className="preview-stage">
        {stream ? <>
          <div className="barcode-shell"><img style={{ filter }} src={`/api/streams/${stream.id}/frames/0.png`} alt="CHROMACODE frame 0" /></div>
          <div className="frame-caption"><span className="live-dot" /> CLEAN FRAME 00000000 · SYSTEMATIC LT</div>
        </> : <div className="empty-preview"><div className="matrix-placeholder" /><strong>No transmission loaded</strong><span>Create a message or file stream to render frame zero.</span></div>}
      </div>
      <div className="simulation-bar">
        <span>OPTICAL PREVIEW</span>
        <Range label="Blur" value={simulation.blur} min={0} max={6} unit="px" onChange={value => setSimulation(current => ({ ...current, blur: value }))} compact />
        <Range label="Light" value={simulation.brightness} min={50} max={150} unit="%" onChange={value => setSimulation(current => ({ ...current, brightness: value }))} compact />
        <Range label="Contrast" value={simulation.contrast} min={60} max={160} unit="%" onChange={value => setSimulation(current => ({ ...current, contrast: value }))} compact />
        <Range label="Color" value={simulation.saturation} min={20} max={180} unit="%" onChange={value => setSimulation(current => ({ ...current, saturation: value }))} compact />
      </div>
    </main>

    <aside className="panel analysis-panel scroll">
      <Section title="Stream analysis">
        <Metric label="State" value={stream ? 'READY' : 'IDLE'} accent={stream ? '#35e991' : undefined} />
        <Metric label="Source" value={stream ? formatBytes(stream.file_size) : '—'} />
        <Metric label="Source blocks K" value={stream?.source_blocks.toLocaleString() ?? '—'} />
        <Metric label="Droplet payload" value={stream ? formatBytes(stream.block_size) : '—'} />
        <Metric label="Infinite cycle" value={stream ? `${stream.cycle_frames.toLocaleString()} frames` : '—'} />
        <Metric label="SHA-256" value={stream ? `${stream.sha256.slice(0, 10)}…` : '—'} />
      </Section>
      <Section title="Frame capacity">
        <Metric label="Grid" value={stream ? `${stream.capacity.grid} × ${stream.capacity.grid}` : `${GRID_SIZE[profile.version]} × ${GRID_SIZE[profile.version]}`} />
        <Metric label="Data cells" value={stream?.capacity.data_cells.toLocaleString() ?? '—'} />
        <Metric label="Raw frame" value={stream ? formatBytes(stream.capacity.raw_bytes) : '—'} />
        <Metric label="After ECC" value={stream ? formatBytes(stream.capacity.post_ecc_bytes) : '—'} />
        <Metric label="Metadata" value={stream ? formatBytes(stream.capacity.metadata_bytes) : '—'} />
      </Section>
      <Section title="Integrity test" tone="green">
        <p className="microcopy">Round-trip frame 0 through PNG, finder detection, homography, calibration, classification, de-mask, RS decode and packet CRC.</p>
        <button className="secondary full" disabled={!stream || busy} onClick={selfTest}>RUN FULL SELF-TEST</button>
        {test && <div className="test-result"><strong>✓ DECODED</strong><span>Confidence {(test.confidence * 100).toFixed(1)}%</span><span>RS corrected {test.rs_corrected_symbols}</span><span>{test.geometry}</span></div>}
      </Section>
      <Section title="Actions">
        <div className="button-stack">
          <button className="primary" disabled={!stream} onClick={() => openTab('transmit')}>OPEN LIVE TRANSMITTER →</button>
          <button className="secondary" disabled={!stream} onClick={() => stream && window.open(`/api/streams/${stream.id}/frames/0.png`, '_blank')}>DOWNLOAD FRAME PNG</button>
          <a className={`secondary button-link ${!stream ? 'disabled' : ''}`} href={stream ? `/api/streams/${stream.id}/frames/0.svg` : undefined}>DOWNLOAD SPEC SVG</a>
        </div>
      </Section>
    </aside>
  </div>
}

function Range({ label, value, min, max, unit, onChange, compact = false, step = 1 }: { label: string; value: number; min: number; max: number; unit: string; onChange: (value: number) => void; compact?: boolean; step?: number }) {
  return <label className={`range-row ${compact ? 'compact' : ''}`}><span>{label}</span><input type="range" min={min} max={max} step={step} value={value} onChange={event => onChange(Number(event.target.value))} /><output>{value}{unit}</output></label>
}

function Transmit({ stream, fps, setFps }: { stream: StreamInfo | null; fps: number; setFps: (fps: number) => void }) {
  const [running, setRunning] = useState(false)
  const [frameId, setFrameId] = useState(0)
  const [startAt, setStartAt] = useState(0)
  const [degree, setDegree] = useState(1)
  const [mask, setMask] = useState(0)
  const [imageUrl, setImageUrl] = useState(stream ? `/api/streams/${stream.id}/frames/0.png` : '')
  const [error, setError] = useState('')
  const socketRef = useRef<WebSocket | null>(null)
  const objectUrlRef = useRef('')
  const displayRef = useRef<HTMLDivElement>(null)

  const stop = useCallback(() => { socketRef.current?.close(); socketRef.current = null; setRunning(false) }, [])
  useEffect(() => () => { stop(); if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current) }, [stop])
  useEffect(() => { if (!running && stream) setImageUrl(`/api/streams/${stream.id}/frames/${Math.max(0, startAt)}.png`) }, [stream, startAt, running])

  function start() {
    if (!stream) return
    stop(); setError(''); setRunning(true)
    const ws = new WebSocket(websocketUrl(`/ws/transmit/${stream.id}?fps=${fps}&start=${Math.max(0, startAt)}`))
    ws.binaryType = 'blob'; socketRef.current = ws
    ws.onmessage = event => {
      if (typeof event.data === 'string') {
        const data = JSON.parse(event.data) as { type: string; frame_id?: number; degree?: number; mask?: number }
        if (data.type === 'frame') { setFrameId(data.frame_id ?? 0); setDegree(data.degree ?? 1); setMask(data.mask ?? 0) }
      } else {
        if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current)
        objectUrlRef.current = URL.createObjectURL(event.data as Blob); setImageUrl(objectUrlRef.current)
      }
    }
    ws.onerror = () => setError('Transmitter WebSocket failed. Is the API running?')
    ws.onclose = () => setRunning(false)
  }

  if (!stream) return <EmptyState title="No stream to transmit" text="Create a message or file stream in Studio first." />
  const systematic = frameId % stream.cycle_frames < stream.source_blocks
  return <div className="transmit-page">
    <div className="tx-toolbar">
      <div className="tx-status"><span className={running ? 'live-dot' : 'idle-dot'} /><strong>{running ? 'ON AIR' : 'READY'}</strong></div>
      <label>START FRAME <input type="number" min={0} value={startAt} disabled={running} onChange={event => setStartAt(Math.max(0, Number(event.target.value)))} /></label>
      <Range label="RATE" value={fps} min={1} max={30} unit=" fps" onChange={setFps} compact />
      <button className={running ? 'danger' : 'primary'} onClick={running ? stop : start}>{running ? '■ STOP' : '▶ START INFINITE LOOP'}</button>
      <button className="secondary" onClick={() => displayRef.current?.requestFullscreen()}>⛶ FULLSCREEN</button>
      <a className="secondary button-link" href={`/api/streams/${stream.id}/frames/${frameId}.png`} download>↓ CURRENT PNG</a>
    </div>
    {error && <div className="alert error floating">{error}</div>}
    <div className="tx-display" ref={displayRef}>
      <img src={imageUrl} alt={`CHROMACODE transmission frame ${frameId}`} />
      <div className="tx-hud top"><span>CHROMACODE / {stream.id.slice(0, 8)}</span><span>V{stream.profile.version}-{stream.profile.ecc}</span></div>
      <div className="tx-hud bottom"><span>FRAME {frameId.toString().padStart(10, '0')}</span><span className={systematic ? 'systematic' : 'repair'}>{systematic ? 'SYSTEMATIC' : `LT REPAIR · d=${degree}`}</span><span>MASK M{mask}</span><span>{fps} FPS</span></div>
    </div>
  </div>
}

function EmptyState({ title, text }: { title: string; text: string }) {
  return <div className="empty-state"><div className="empty-symbol">▦</div><h2>{title}</h2><p>{text}</p></div>
}

interface ReceiveProps { profile: Profile; models: ModelInfo[]; activeModel: string; setActiveModel: (id: string) => void }
function Receive({ profile, models, activeModel, setActiveModel }: ReceiveProps) {
  const [receiver, setReceiver] = useState<ReceiverStatus | null>(null)
  const [lastDecode, setLastDecode] = useState<DecodeInfo | null>(null)
  const [scanning, setScanning] = useState(false)
  const [scanFps, setScanFps] = useState(3)
  const [logs, setLogs] = useState<string[]>(['Receiver idle. Start the camera or import frame images.'])
  const [error, setError] = useState('')
  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const mediaRef = useRef<MediaStream | null>(null)
  const wsRef = useRef<WebSocket | null>(null)
  const pendingRef = useRef(false)

  const log = useCallback((message: string) => setLogs(current => [`${new Date().toLocaleTimeString()}  ${message}`, ...current].slice(0, 40)), [])

  async function newReceiver(): Promise<ReceiverStatus> {
    const created = await createReceiver(profile, activeModel || null)
    setReceiver(created); setLastDecode(null); setError(''); log(`Receiver ${created.id.slice(0, 8)} created`)
    return created
  }

  const stopCamera = useCallback(() => {
    wsRef.current?.close(); wsRef.current = null
    mediaRef.current?.getTracks().forEach(track => track.stop()); mediaRef.current = null
    if (videoRef.current) videoRef.current.srcObject = null
    setScanning(false); pendingRef.current = false
  }, [])
  useEffect(() => () => stopCamera(), [stopCamera])

  async function startCamera() {
    try {
      setError('')
      if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) throw new Error('Camera access requires HTTPS or localhost.')
      const current = receiver?.complete || !receiver ? await newReceiver() : receiver
      const media = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false })
      mediaRef.current = media
      if (videoRef.current) { videoRef.current.srcObject = media; await videoRef.current.play() }
      const ws = new WebSocket(websocketUrl(`/ws/receive/${current.id}`)); wsRef.current = ws
      ws.onopen = () => { setScanning(true); log('Camera scanner connected') }
      ws.onmessage = event => {
        pendingRef.current = false
        const payload = JSON.parse(String(event.data)) as { type: string; message?: string; decode?: DecodeInfo; receiver?: ReceiverStatus }
        if (payload.receiver) setReceiver(payload.receiver)
        if (payload.type === 'decoded' && payload.decode) { setLastDecode(payload.decode); log(`Frame ${payload.decode.droplet_id} decoded · d=${payload.decode.degree} · ${payload.decode.rs_corrected_symbols} RS corrections`) }
        if (payload.type === 'error') log(`Rejected frame · ${payload.message}`)
      }
      ws.onerror = () => { setError('Receiver WebSocket failed.'); stopCamera() }
      ws.onclose = () => setScanning(false)
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); stopCamera() }
  }

  useEffect(() => {
    if (!scanning) return
    const timer = window.setInterval(() => {
      const video = videoRef.current, canvas = canvasRef.current, ws = wsRef.current
      if (!video || !canvas || !ws || ws.readyState !== WebSocket.OPEN || pendingRef.current || !video.videoWidth) return
      const maxWidth = 1280
      const scale = Math.min(1, maxWidth / video.videoWidth)
      canvas.width = Math.round(video.videoWidth * scale); canvas.height = Math.round(video.videoHeight * scale)
      canvas.getContext('2d')?.drawImage(video, 0, 0, canvas.width, canvas.height)
      canvas.toBlob(blob => { if (blob && ws.readyState === WebSocket.OPEN) { pendingRef.current = true; ws.send(blob) } }, 'image/jpeg', 0.88)
    }, 1000 / scanFps)
    return () => clearInterval(timer)
  }, [scanning, scanFps])

  async function importFrames(files: FileList | null) {
    if (!files?.length) return
    setError('')
    try {
      const current = receiver?.complete || !receiver ? await newReceiver() : receiver
      for (const file of Array.from(files)) {
        try {
          const result = await sendReceiverFrame(current.id, file)
          setReceiver(result.receiver); setLastDecode(result.decode as unknown as DecodeInfo)
          log(`${file.name}: frame ${(result.decode as unknown as DecodeInfo).droplet_id} accepted`)
          if (result.receiver.complete) break
        } catch (reason) { log(`${file.name}: ${reason instanceof Error ? reason.message : String(reason)}`) }
      }
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)) }
  }

  return <div className="receive-grid workspace">
    <main className="camera-pane">
      <div className="rx-toolbar">
        <button className={scanning ? 'danger' : 'primary'} onClick={scanning ? stopCamera : startCamera}>{scanning ? '■ STOP CAMERA' : '● START CAMERA SCAN'}</button>
        <label className="file-button secondary">IMPORT FRAMES<input type="file" accept="image/*" multiple onChange={event => importFrames(event.target.files)} /></label>
        <button className="secondary" onClick={() => { stopCamera(); void newReceiver() }}>NEW RECEIVER</button>
        <Range label="SCAN" value={scanFps} min={1} max={8} unit=" fps" onChange={setScanFps} compact />
        <label className="decoder-picker"><span>DECODER</span><select value={activeModel} disabled={scanning} onChange={event => { setActiveModel(event.target.value); setReceiver(null); setLastDecode(null); log(event.target.value ? `Decoder model ${event.target.value.slice(0, 8)} selected` : 'Deterministic decoder selected') }}><option value="">Deterministic · affine + nearest RGB</option>{models.map(model => <option key={model.id} value={model.id}>{model.architecture_label} · R{model.spatial_radius} {model.context_side}×{model.context_side} · D{model.depth}/W{model.width} · {(model.test_accuracy * 100).toFixed(1)}%</option>)}</select></label>
      </div>
      {error && <div className="alert error floating">{error}</div>}
      <div className="camera-view">
        <video ref={videoRef} muted playsInline />
        <canvas ref={canvasRef} className="capture-canvas" />
        {!scanning && <div className="camera-placeholder"><div className="focus-reticle"><i /><i /><i /><i /></div><strong>CAMERA RECEIVER</strong><span>Point at any frame in the infinite loop. No need to wait for frame zero.</span></div>}
        {scanning && <div className="scan-overlay"><div className="scan-line" /><span>AUTO FINDER DETECTION · LIVE</span></div>}
      </div>
    </main>
    <aside className="panel receiver-panel scroll">
      <Section title="Fountain recovery" tone="green">
        <div className={`receive-state ${receiver?.complete ? 'complete' : scanning ? 'active' : ''}`}><span>{receiver?.complete ? '✓' : scanning ? '●' : '○'}</span><strong>{receiver?.complete ? 'COMPLETE + VERIFIED' : scanning ? 'RECEIVING' : receiver ? 'READY' : 'NOT STARTED'}</strong></div>
        <Progress value={receiver?.progress ?? 0} tone={receiver?.complete ? 'green' : 'cyan'} />
        <div className="progress-label"><span>{receiver?.recovered_blocks.toLocaleString() ?? 0} blocks</span><strong>{((receiver?.progress ?? 0) * 100).toFixed(2)}%</strong><span>{receiver?.source_blocks.toLocaleString() ?? '—'} total</span></div>
        <Metric label="Frames decoded" value={receiver?.frames_decoded ?? 0} />
        <Metric label="Rejected" value={receiver?.bad_frames ?? 0} accent={receiver?.bad_frames ? '#ff735f' : undefined} />
        <Metric label="Duplicates" value={receiver?.duplicates ?? 0} />
        <Metric label="Active equations" value={receiver?.repair_equations ?? 0} />
        <Metric label="Decoder" value={activeModel ? models.find(model => model.id === activeModel)?.architecture_label ?? activeModel.slice(0, 8) : 'Deterministic'} accent={activeModel ? '#9b70ff' : '#18d8ef'} />
      </Section>
      <Section title="Recovered object">
        <Metric label="Filename" value={receiver?.filename ?? '—'} />
        <Metric label="Size" value={formatBytes(receiver?.file_size)} />
        <Metric label="Stream" value={receiver?.stream_id ? `${receiver.stream_id.slice(0, 12)}…` : '—'} />
        {receiver?.complete && <a className="primary button-link full download-ready" href={`/api/receivers/${receiver.id}/download`}>↓ DOWNLOAD VERIFIED FILE</a>}
      </Section>
      <Section title="Last optical decode">
        <Metric label="Droplet" value={lastDecode ? `#${lastDecode.droplet_id}` : '—'} />
        <Metric label="Degree" value={lastDecode?.degree ?? '—'} />
        <Metric label="Confidence" value={lastDecode ? `${(lastDecode.confidence * 100).toFixed(1)}%` : '—'} />
        <Metric label="Calibration RMSE" value={lastDecode ? lastDecode.calibration_rmse.toFixed(2) : '—'} />
        <Metric label="RS corrections" value={lastDecode?.rs_corrected_symbols ?? '—'} />
        <Metric label="Geometry" value={lastDecode?.geometry ?? '—'} />
      </Section>
      <Section title="Receiver log"><div className="terminal-log">{logs.map((line, index) => <div key={index}>{line}</div>)}</div></Section>
    </aside>
  </div>
}

function TrainingChart({ history }: { history: HistoryPoint[] }) {
  const width = 720, height = 210, pad = 24
  if (!history.length) return <div className="chart-empty">Training metrics will appear here.</div>
  const points = (key: 'loss' | 'train_accuracy' | 'test_accuracy') => history.map((item, index) => {
    const x = pad + index / Math.max(1, history.length - 1) * (width - pad * 2)
    const raw = item[key]
    const normalized = key === 'loss' ? Math.min(1, raw / Math.max(1, ...history.map(h => h.loss))) : raw
    const y = height - pad - normalized * (height - pad * 2)
    return `${x},${y}`
  }).join(' ')
  return <svg className="training-chart" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
    {[0, .25, .5, .75, 1].map(v => <line key={v} x1={pad} x2={width - pad} y1={pad + v * (height - pad * 2)} y2={pad + v * (height - pad * 2)} />)}
    <polyline className="loss-line" points={points('loss')} /><polyline className="train-line" points={points('train_accuracy')} /><polyline className="test-line" points={points('test_accuracy')} />
  </svg>
}

function estimateParameters(config: { architecture: ModelArchitecture; depth: number; width: number; ffnRatio: number; heads: number; latentDim: number; spatialRadius: number }): number {
  const { architecture, depth, width, ffnRatio, latentDim, spatialRadius } = config
  const ffn = Math.max(width, Math.round(width * ffnRatio))
  const contextCells = (2 * spatialRadius + 1) ** 2
  const inputDim = contextCells * 9
  const tokenCount = contextCells
  const dense = (input: number, output: number) => input * output + output
  const head = dense(width, 8)
  if (architecture === 'mlp') return dense(inputDim, width) + Math.max(0, depth - 1) * dense(width, width) + head
  if (architecture === 'residual_ffn') return dense(inputDim, width) + depth * (dense(width, ffn) + dense(ffn, width)) + head
  const token = dense(9, width) + tokenCount * width
  const attention = architecture === 'mha_transformer'
    ? 4 * dense(width, width)
    : dense(width, width) + dense(width, latentDim) + 2 * dense(latentDim, width) + dense(width, width)
  return token + depth * (attention + dense(width, ffn) + dense(ffn, width)) + head
}

function AITrainer({ profile, models, setModels, activeModel, setActiveModel }: { profile: Profile; models: ModelInfo[]; setModels: (models: ModelInfo[]) => void; activeModel: string; setActiveModel: (id: string) => void }) {
  const [config, setConfig] = useState({
    architecture: 'mlp' as ModelArchitecture, depth: 2, width: 48, ffnRatio: 4,
    heads: 4, latentDim: 16, activation: 'gelu' as Activation,
    spatialRadius: 0, psfSigma: 2,
    epochs: 30, samples: 500, batchSize: 256, learningRate: 0.01,
    weightDecay: 0.0001, gradientClip: 5, noise: 24, brightness: 30, temperature: 20,
  })
  const [job, setJob] = useState<TrainJob | null>(null)
  const [error, setError] = useState('')
  const socketRef = useRef<WebSocket | null>(null)
  useEffect(() => () => socketRef.current?.close(), [])
  const patchNumber = (key: keyof typeof config, value: number) => setConfig(current => ({ ...current, [key]: value }))
  const isAttention = config.architecture === 'mha_transformer' || config.architecture === 'mla_transformer'
  const isMLA = config.architecture === 'mla_transformer'
  const estimatedParameters = estimateParameters(config)
  const ffnWidth = Math.max(config.width, Math.round(config.width * config.ffnRatio))
  const contextSide = 2 * config.spatialRadius + 1
  const contextCells = contextSide ** 2
  const inputDim = contextCells * 9
  const architectureLabel: Record<ModelArchitecture, string> = {
    mlp: 'DEEP MLP', residual_ffn: 'RESIDUAL FFN',
    mha_transformer: 'MHA TRANSFORMER', mla_transformer: 'MLA TRANSFORMER',
  }

  function selectArchitecture(architecture: ModelArchitecture) {
    setConfig(current => ({ ...current, architecture }))
  }

  function setWidth(width: number) {
    setConfig(current => ({ ...current, width, latentDim: Math.min(current.latentDim, width * 2) }))
  }

  async function train() {
    setError('')
    try {
      const created = await trainModel({
        profile, architecture: config.architecture, depth: config.depth, width: config.width,
        ffn_ratio: config.ffnRatio, attention_heads: config.heads, latent_dim: config.latentDim,
        activation: config.activation, spatial_radius: config.spatialRadius, psf_sigma: config.psfSigma,
        epochs: config.epochs, samples_per_class: config.samples,
        batch_size: config.batchSize, learning_rate: config.learningRate,
        weight_decay: config.weightDecay, gradient_clip: config.gradientClip,
        noise: config.noise, brightness: config.brightness / 100,
        temperature: config.temperature / 100,
      })
      setJob(created)
      const ws = new WebSocket(websocketUrl(`/ws/models/jobs/${created.id}`)); socketRef.current = ws
      ws.onmessage = async event => {
        const update = JSON.parse(String(event.data)) as TrainJob
        setJob(update)
        if (update.state === 'complete') {
          const fresh = await getModels(); setModels(fresh)
          if (update.model_id) setActiveModel(update.model_id)
          ws.close()
        }
      }
      ws.onerror = () => setError('Training status socket disconnected.')
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)) }
  }

  async function removeModel(id: string) {
    await request(`/api/models/${id}`, { method: 'DELETE' })
    if (activeModel === id) setActiveModel('')
    setModels(await getModels())
  }

  const latest = job?.history.at(-1)
  const diagram = config.architecture === 'mlp'
    ? `${inputDim} (${contextSide}² CELLS) → ${config.width} × ${config.depth} → 8`
    : config.architecture === 'residual_ffn'
      ? `${inputDim} → ${config.width} → [${config.width}·${ffnWidth}·${config.width}] × ${config.depth} → 8`
      : `${contextCells} CELL TOKENS → ${config.width}D · ${config.heads}H × ${config.depth} → CENTER → 8`

  return <div className="workspace ai-grid">
    <aside className="panel ai-config scroll">
      <Section title="Architecture family" tone="violet">
        <Segments value={config.architecture} onChange={selectArchitecture} values={[
          { value: 'mlp' as ModelArchitecture, label: 'MLP' },
          { value: 'residual_ffn' as ModelArchitecture, label: 'RES FFN' },
          { value: 'mha_transformer' as ModelArchitecture, label: 'MHA' },
          { value: 'mla_transformer' as ModelArchitecture, label: 'MLA' },
        ]} />
        <div className="architecture"><span className="architecture-name">{architectureLabel[config.architecture]}</span>{diagram}<strong>{isMLA ? 'LOW-RANK LATENT K/V ATTENTION' : isAttention ? 'SPATIAL RGB / CALIBRATED / CHROMA TOKENS' : 'SPATIAL RGB + CALIBRATED CHROMA CLASSIFIER'}</strong></div>
        <div className="spatial-context-control" title="Radius 0 evaluates only the target cell (1×1). Radius 1 evaluates a 3×3 neighborhood. Radius 2 evaluates a 5×5 neighborhood. Up to radius 5 evaluates an 11×11 neighborhood.">
          <Range label="Spatial context radius" value={config.spatialRadius} min={0} max={5} unit="" onChange={value => patchNumber('spatialRadius', value)} />
          <div className="context-readout"><span>R{config.spatialRadius}</span><strong>{contextSide} × {contextSide} CELLS</strong><small>{contextCells} cells · {inputDim} features</small></div>
          <p>0 = 1×1 target cell · 1 = 3×3 grid · 2 = 5×5 grid</p>
        </div>
        <Range label="Depth" value={config.depth} min={1} max={12} unit=" layers" onChange={value => patchNumber('depth', value)} />
        <Range label="Width" value={config.width} min={16} max={256} step={8} unit="" onChange={setWidth} />
        {config.architecture !== 'mlp' && <Range label="FFN ratio" value={config.ffnRatio} min={1} max={8} step={0.5} unit="×" onChange={value => patchNumber('ffnRatio', value)} />}
        {isAttention && <>
          <label className="field-label">Attention heads</label>
          <Segments value={config.heads} onChange={value => patchNumber('heads', value)} values={[1, 2, 4, 8].map(value => ({ value, label: `${value}H` }))} />
        </>}
        {isMLA && <Range label="KV latent" value={config.latentDim} min={4} max={Math.min(128, config.width * 2)} step={4} unit="D" onChange={value => patchNumber('latentDim', value)} />}
        <label className="field-label">Activation</label>
        <Segments value={config.activation} onChange={activation => setConfig(current => ({ ...current, activation }))} values={(['relu', 'gelu', 'silu'] as Activation[]).map(value => ({ value, label: value.toUpperCase() }))} />
        <div className="parameter-estimate"><span>EST. PARAMETERS</span><strong>{estimatedParameters.toLocaleString()}</strong><small>{config.architecture === 'mlp' ? `${config.depth} dense hidden layers` : `FFN hidden ${ffnWidth}`}</small></div>
      </Section>

      <Section title="Optimizer + schedule" tone="violet">
        <Range label="Epochs" value={config.epochs} min={5} max={200} unit="" onChange={value => patchNumber('epochs', value)} />
        <Range label="Samples / color" value={config.samples} min={100} max={5000} step={100} unit="" onChange={value => patchNumber('samples', value)} />
        <Range label="Batch size" value={config.batchSize} min={32} max={1024} step={32} unit="" onChange={value => patchNumber('batchSize', value)} />
        <Range label="Learn rate" value={config.learningRate} min={0.001} max={0.1} step={0.001} unit="" onChange={value => patchNumber('learningRate', value)} />
        <Range label="Weight decay" value={config.weightDecay} min={0} max={0.01} step={0.0001} unit="" onChange={value => patchNumber('weightDecay', value)} />
        <Range label="Grad clip" value={config.gradientClip} min={0.5} max={20} step={0.5} unit="" onChange={value => patchNumber('gradientClip', value)} />
      </Section>

      <Section title="Whole-screen camera simulation" tone="violet">
        <Range label="PSF blur σ" value={config.psfSigma} min={0} max={8} step={0.25} unit="px" onChange={value => patchNumber('psfSigma', value)} />
        <Range label="Sensor noise" value={config.noise} min={0} max={80} unit="" onChange={value => patchNumber('noise', value)} />
        <Range label="Brightness" value={config.brightness} min={0} max={60} unit="%" onChange={value => patchNumber('brightness', value)} />
        <Range label="Color cast" value={config.temperature} min={0} max={60} unit="%" onChange={value => patchNumber('temperature', value)} />
        <p className="microcopy">Training renders complete valid barcodes, then applies PSF blur, illumination gradients, gamma, white balance, quantization, sensor noise and calibration error to the whole screen before spatial patches are extracted.</p>
      </Section>
      <button className="primary full train-button" disabled={!!job && !['complete', 'failed'].includes(job.state)} onClick={train}>◇ GENERATE + TRAIN {architectureLabel[config.architecture]}</button>
      {error && <div className="alert error">{error}</div>}
    </aside>

    <main className="ai-center scroll">
      <div className="ai-header"><div><span>TRAINING RUN · {architectureLabel[job?.architecture ?? config.architecture]}</span><strong>{job ? job.id.slice(0, 12) : 'NO ACTIVE JOB'}</strong></div><div className={`job-state ${job?.state ?? ''}`}>{job?.state.toUpperCase() ?? 'IDLE'}</div></div>
      <Progress value={job?.progress ?? 0} tone="violet" />
      <div className="chart-legend"><span className="loss">LOSS</span><span className="train">TRAIN ACC</span><span className="test">TEST ACC</span></div>
      <TrainingChart history={job?.history ?? []} />
      <div className="ai-metrics">
        <div><span>EPOCH</span><strong>{job ? `${job.epoch} / ${job.epochs}` : '—'}</strong></div>
        <div><span>LOSS</span><strong>{latest?.loss.toFixed(4) ?? '—'}</strong></div>
        <div><span>TRAIN</span><strong>{latest ? `${(latest.train_accuracy * 100).toFixed(1)}%` : '—'}</strong></div>
        <div><span>TEST</span><strong>{latest ? `${(latest.test_accuracy * 100).toFixed(1)}%` : '—'}</strong></div>
      </div>
      <Section title="Model data path" tone="violet">
        <div className="pipeline"><div><b>01</b><span>49-cell calibration</span></div><i>→</i><div><b>02</b><span>Affine RGB correction</span></div><i>→</i><div><b>03</b><span>Raw / corrected / chroma tokens</span></div><i>→</i><div><b>04</b><span>{architectureLabel[config.architecture]}</span></div><i>→</i><div><b>05</b><span>RS + fountain</span></div></div>
        <p className="microcopy">MHA projects three optical feature tokens into Q/K/V heads. MLA compresses shared K/V information into a configurable latent dimension before head expansion. The model remains optional; structural cells always use the deterministic decoder.</p>
      </Section>
    </main>

    <aside className="panel model-list scroll">
      <Section title="Saved models" tone="green">
        <label className="field-label">Active receiver model</label>
        <select value={activeModel} onChange={event => setActiveModel(event.target.value)}><option value="">Deterministic baseline</option>{models.map(model => <option value={model.id} key={model.id}>{model.architecture_label} · R{model.spatial_radius} {model.context_side}×{model.context_side} · D{model.depth}/W{model.width} · {(model.test_accuracy * 100).toFixed(1)}%</option>)}</select>
        <div className="models">{models.map(model => <div className={`model-card ${activeModel === model.id ? 'selected' : ''}`} key={model.id}>
          <div className="model-title"><strong>{model.name}</strong><span>{model.id.slice(0, 8)} · {model.activation.toUpperCase()}</span></div>
          <div className="model-badges"><b>{model.architecture_label}</b><b>R{model.spatial_radius} · {model.context_side}×{model.context_side}</b><b>D{model.depth}</b><b>W{model.width}</b>{model.attention_heads > 0 && <b>{model.attention_heads}H</b>}{model.latent_dim > 0 && <b>KV{model.latent_dim}</b>}</div>
          <Metric label="Spatial input" value={`${model.context_side}×${model.context_side} · ${model.input_dim} features`} />
          <Metric label="Test accuracy" value={`${(model.test_accuracy * 100).toFixed(2)}%`} accent="#35e991" />
          <Metric label="Parameters" value={model.parameters.toLocaleString()} />
          {model.architecture !== 'mlp' && <Metric label="FFN expansion" value={`${model.ffn_ratio}×`} />}
          <Metric label="Samples" value={model.samples.toLocaleString()} />
          <div className="model-actions"><button onClick={() => setActiveModel(model.id)}>USE</button><button onClick={() => void removeModel(model.id)}>DELETE</button></div>
        </div>)}</div>
        {!models.length && <p className="microcopy">No models trained yet. Choose MLP, residual FFN, MHA or MLA and configure its topology above. The deterministic calibrated decoder remains fully functional.</p>}
      </Section>
    </aside>
  </div>
}
export default function App() {
  const [tab, setTab] = useState<Tab>('studio')
  const [profile, setProfile] = useState<Profile>({ version: 1, ecc: 'M', mask: -1, palette: [...DEFAULT_PALETTE], cell_px: 12, quiet_zone: 2, shape: 'solid' })
  const [stream, setStream] = useState<StreamInfo | null>(null)
  const [fps, setFps] = useState(5)
  const [models, setModels] = useState<ModelInfo[]>([])
  const [activeModel, setActiveModel] = useState('')
  useEffect(() => { getModels().then(setModels).catch(() => undefined) }, [])

  return <div className="app-shell">
    <header className="topbar">
      <div className="brand"><span className="brand-mark">▦</span><div><strong>CHROMACODE</strong><small>STUDIO PRO · v1.0</small></div></div>
      <div className="top-separator" />
      <div className="profile-chip"><span>PROFILE</span><strong>V{profile.version} · {profile.ecc} ECC · {profile.shape.toUpperCase()}</strong></div>
      {stream && <div className="stream-chip"><span className="live-dot" /><div><small>STREAM READY</small><strong>{stream.filename}</strong></div></div>}
      <div className="top-spacer" />
      <div className="signal"><span>SIGNAL</span><Progress value={1} tone="green" /><strong>100%</strong></div>
      <div className="model-chip">DECODER · {activeModel ? `AI ${activeModel.slice(0, 8)}` : 'DETERMINISTIC'}</div>
    </header>
    <nav className="tabs">{([
      ['studio', 'DESIGN + ENCODE'], ['transmit', 'TRANSMIT'], ['receive', 'CAMERA RECEIVE'], ['ai', 'AI TRAINER'], ['evaluate', 'MODEL EVALUATION'],
    ] as [Tab, string][]).map(([value, label], index) => <button key={value} className={tab === value ? 'active' : ''} onClick={() => setTab(value)}><b>0{index + 1}</b>{label}</button>)}</nav>
    <div className="app-main">
      {tab === 'studio' && <Studio profile={profile} setProfile={setProfile} stream={stream} setStream={setStream} openTab={setTab} activeModel={activeModel} />}
      {tab === 'transmit' && <Transmit stream={stream} fps={fps} setFps={setFps} />}
      {tab === 'receive' && <Receive profile={profile} models={models} activeModel={activeModel} setActiveModel={setActiveModel} />}
      {tab === 'ai' && <AITrainer profile={profile} models={models} setModels={setModels} activeModel={activeModel} setActiveModel={setActiveModel} />}
      {tab === 'evaluate' && <Evaluation profile={profile} models={models} activeModel={activeModel} setActiveModel={setActiveModel} />}
    </div>
    <footer><span>CHROMACODE OPEN SPECIFICATION · 8-COLOR / 3-BIT CELLS</span><span>SYSTEMATIC LT FOUNTAIN · START-ANYWHERE RECEIVE</span><span>API <i /> ONLINE</span></footer>
  </div>
}
