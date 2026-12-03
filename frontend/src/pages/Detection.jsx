import { useRef, useState } from 'react'
import EmailInspection from '../components/EmailInspection.jsx'
import Icon from '../components/Icon.jsx'
import { predictUrl } from '../services/api.js'

const asPercent = (value) => `${Math.round(value * 100)}%`
const signed = (value) => `${value > 0 ? '+' : ''}${value.toFixed(3)}`

function UrlDetection({ token }) {
  const [url, setUrl] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const submit = async (event) => {
    event.preventDefault(); setLoading(true); setError(''); setResult(null)
    try { setResult(await predictUrl(token, url)) } catch (requestError) { setError(requestError.message) } finally { setLoading(false) }
  }

  const factors = result?.top_factors || []
  const largestImpact = Math.max(...factors.map((factor) => Math.abs(factor.impact)), 0.000001)
  const threshold = result?.threshold ?? 0.5

  return <>
    <form className="detection-form" onSubmit={submit}><label htmlFor="detection-url">URL to analyze</label><div><input id="detection-url" type="text" placeholder="https://example.com/account" value={url} onChange={(event) => setUrl(event.target.value)} required /><button className="primary-button" disabled={loading}>{loading ? 'Analyzing…' : 'Analyze URL'}</button></div></form>
    {error && <div className="dashboard-error" role="alert">{error}</div>}
    {loading && <p className="loading-state" role="status">Analyzing URL features…</p>}
    {result && <div className="detection-results">
      <article className={`verdict-card verdict-${result.prediction}`} aria-labelledby="verdict-heading">
        <h2 id="verdict-heading">Model prediction</h2>
        <p className="verdict-label">{result.prediction}</p>
        <div className="probability">
          <div className="probability-head"><span>Phishing probability</span><strong>{asPercent(result.phishing_probability)}</strong></div>
          <div className="probability-track" role="img" aria-label={`Phishing probability ${asPercent(result.phishing_probability)}; decision threshold ${asPercent(threshold)}`}>
            <span className="probability-fill" style={{ width: `${result.phishing_probability * 100}%` }} />
            <span className="probability-threshold" style={{ left: `${threshold * 100}%` }} title={`Decision threshold ${asPercent(threshold)}`} />
          </div>
          <div className="probability-scale"><span>0%</span><span>Threshold {asPercent(threshold)}</span><span>100%</span></div>
        </div>
        <p className="verdict-meta">{asPercent(result.confidence)} confidence{result.model_type ? ` · ${result.model_type}` : ''}</p>
      </article>
      <section className="panel" aria-labelledby="factors-heading">
        <div className="panel-heading"><div><h2 id="factors-heading">Top decision factors</h2><p className="panel-scope">SHAP contribution toward the phishing class, largest first</p></div></div>
        <div className="factor-legend" aria-hidden="true"><span><i style={{ background: 'var(--high)' }} />Increases risk</span><span><i style={{ background: 'var(--accent)' }} />Decreases risk</span></div>
        {factors.length === 0 ? <p className="empty-state">No factor explanations were returned.</p> : <div className="factor-list">{factors.map((factor) => {
          const width = (Math.abs(factor.impact) / largestImpact) * 50
          const raises = factor.impact > 0
          return <article className="factor-row" key={factor.feature}>
            <div><strong>{factor.label}</strong><small>Observed value: {String(factor.value)}</small></div>
            <div className="factor-bar" aria-hidden="true"><span className={raises ? 'raises' : 'lowers'} style={{ width: `${width}%` }} /></div>
            <span className={`factor-impact ${raises ? 'impact-risk' : 'impact-safe'}`}>{signed(factor.impact)}<br /><small>{factor.direction}</small></span>
          </article>
        })}</div>}
        <p className="method-note">This result is decision support, not proof that a URL is malicious or safe. The default model is a Random Forest trained on verified PhishTank phishing URLs and legitimate URLs from an external archive and Tranco homepages. In its final untouched test (1,000 phishing and 1,000 legitimate URLs, November 2026) it was 83.35% accurate: it missed 225 phishing URLs and flagged 108 legitimate pages. Those figures come from a balanced test of official websites and may differ in everyday use.</p>
      </section>
    </div>}
  </>
}

const MODES = [
  { id: 'url', tab: 'URL', icon: 'detection', title: 'URL detection', pill: 'Random Forest + SHAP',
    intro: 'Analyze URL text offline. PhishGuard does not visit, resolve, or download from the destination.' },
  { id: 'email', tab: 'Email', icon: 'mail', title: 'Email inspection', pill: 'Partial implementation',
    intro: 'Inspect a raw email offline. Sender details, warning signs and links are checked; nothing is visited, opened or saved.' },
]

export default function Detection({ token }) {
  const [mode, setMode] = useState('url')
  const tabs = useRef([])
  const active = MODES.find((item) => item.id === mode)

  const onKeyDown = (event) => {
    const index = MODES.findIndex((item) => item.id === mode)
    const next = { ArrowRight: (index + 1) % MODES.length, ArrowLeft: (index - 1 + MODES.length) % MODES.length, Home: 0, End: MODES.length - 1 }[event.key]
    if (next === undefined) return
    event.preventDefault()
    setMode(MODES[next].id)
    tabs.current[next]?.focus()
  }

  return <section className="workspace-page detection-page">
    <div className="page-heading"><div><h1>{active.title}</h1><p>{active.intro}</p></div><span className={`count-pill ${mode === 'email' ? 'email-partial-pill' : ''}`}>{active.pill}</span></div>
    <div className="detection-modes" role="tablist" aria-label="What to check">
      {MODES.map((item, index) => <button key={item.id} ref={(node) => { tabs.current[index] = node }} type="button" role="tab" id={`detection-tab-${item.id}`}
        aria-selected={mode === item.id} aria-controls={`detection-panel-${item.id}`} tabIndex={mode === item.id ? 0 : -1}
        onClick={() => setMode(item.id)} onKeyDown={onKeyDown}><Icon name={item.icon} size={16} />{item.tab}</button>)}
    </div>
    {MODES.map((item) => <div key={item.id} role="tabpanel" id={`detection-panel-${item.id}`} aria-labelledby={`detection-tab-${item.id}`} hidden={mode !== item.id}>
      {item.id === 'url' ? <UrlDetection token={token} /> : <EmailInspection token={token} />}
    </div>)}
  </section>
}
