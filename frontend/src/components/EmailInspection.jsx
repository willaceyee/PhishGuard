import { useRef, useState } from 'react'
import Icon from './Icon.jsx'
import { inspectEmail, predictUrl } from '../services/api.js'

// Must match EMAIL_INSPECTION_MAX_BYTES on the server.
export const MAX_EMAIL_BYTES = 1_000_000

const asPercent = (value) => `${Math.round(value * 100)}%`
const plural = (count, word, pluralWord = `${word}s`) => `${count} ${count === 1 ? word : pluralWord}`

const AUTH_METHODS = ['spf', 'dkim', 'dmarc']
const AUTH_STATUS = {
  unknown: 'Unknown',
  claimed: 'Claimed by the message',
  reported_by_trusted_server: 'Reported by your mail server',
}

const SOURCE_LABELS = { html_href: 'Link in HTML', plain_text: 'Plain text', html_text: 'Text in HTML' }
const SKIP_LABELS = {
  mailto: 'email address links', javascript: 'script links', data: 'embedded data links', tel: 'phone links',
  cid: 'embedded content links', other_scheme: 'other link types', relative_or_fragment: 'page anchors or relative links',
  invalid_url: 'invalid links',
}

function byteLength(text) {
  return new TextEncoder().encode(text).length
}

function Field({ label, value, note }) {
  return <div className="email-field">
    <dt>{label}</dt>
    <dd>{value ? <span className="email-value">{value}</span> : <span className="email-missing">Not present</span>}{note && <small>{note}</small>}</dd>
  </div>
}

function Summary({ result }) {
  const warnings = result.indicators.filter((item) => item.kind === 'indicator').length
  const info = result.indicators.length - warnings
  const flagged = result.links.results.filter((link) => link.prediction === 'phishing').length
  const urlSummary = !result.url_model.available
    ? (result.links.found ? 'Not available. Links were listed but not analysed.' : result.url_model.reason)
    : result.links.found === 0 ? 'No HTTP or HTTPS links found.'
      : `${plural(result.links.analysed, 'link')} analysed · ${flagged} predicted phishing`
  return <section className="panel email-summary" aria-labelledby="email-summary-heading">
    <div className="email-partial" role="note">
      <Icon name="alert" size={18} />
      <p><strong>Partial implementation.</strong> This is an email inspection, not a trained email classifier. There is no overall email score.</p>
    </div>
    <h2 id="email-summary-heading" className="sr-only">Inspection summary</h2>
    <dl className="email-summary-grid">
      <div><dt>Email model</dt><dd><span className="status-pill off">Not available</span><small>{result.email_model.reason}</small></dd></div>
      <div><dt>URL model</dt><dd><strong>{urlSummary}</strong><small>The existing URL model, trained on URLs only.</small></dd></div>
      <div><dt>Warning signs</dt><dd><strong>{plural(warnings, 'indicator')}{info ? ` · ${info} for information` : ''}</strong><small>Rule-based checks. They have no percentage.</small></dd></div>
      <div><dt>Not checked</dt><dd><strong>{plural(result.unavailable.length, 'item')}</strong><small>Listed at the end of the results.</small></dd></div>
    </dl>
  </section>
}

function SenderDetails({ headers, message }) {
  const from = headers.from.address
    ? `${headers.from.display_name ? `"${headers.from.display_name}" ` : ''}<${headers.from.address}>`
    : null
  return <section className="panel" aria-labelledby="email-sender-heading">
    <div className="panel-heading"><div><h2 id="email-sender-heading">Sender details</h2><p className="panel-scope">As written in the message. Not verified.</p></div></div>
    <dl className="email-fields">
      <Field label="From" value={from} />
      <Field label="Reply-To" value={headers.reply_to.join(', ')} />
      <Field label="Return-Path" value={headers.return_path} />
      <Field label="Subject" value={headers.subject} />
      <Field label="Date" value={headers.date} />
      <Field label="Received headers" value={headers.received_count ? String(headers.received_count) : null} note={headers.received_timezone_offsets.length ? `Time zones: ${headers.received_timezone_offsets.join(', ')}` : null} />
      <Field label="Format" value={[message.has_plain_text && 'plain text', message.has_html && 'HTML'].filter(Boolean).join(' and ') || null} />
      <Field label="Attachments" value={message.attachment_count ? message.attachments.map((item) => item.filename || item.content_type).join(', ') : 'None'} note={message.attachment_count ? 'Listed only. Not opened.' : null} />
    </dl>
  </section>
}

function Authentication({ authentication }) {
  return <section className="panel" aria-labelledby="email-auth-heading">
    <div className="panel-heading"><div><h2 id="email-auth-heading">Authentication results</h2><p className="panel-scope">SPF, DKIM and DMARC lines found in the message</p></div></div>
    <ul className="email-auth-list">
      {AUTH_METHODS.filter((method) => authentication.summary[method]).map((method) => [method, authentication.summary[method]]).map(([method, item]) => <li key={method}>
        <strong>{method.toUpperCase()}</strong>
        <span className={`email-auth-status ${item.status}`}>{AUTH_STATUS[item.status]}</span>
        <span className="email-auth-result">{item.results.length ? item.results.join(', ') : 'No result in the message'}</span>
      </li>)}
    </ul>
    {authentication.dkim_signatures.length > 0 && <p className="email-small">DKIM signature domain{authentication.dkim_signatures.length > 1 ? 's' : ''}: {authentication.dkim_signatures.map((item) => item.domain || 'unknown').join(', ')} (signature not checked)</p>}
    <details className="method-note">
      <summary>Why these are not verified</summary>
      <p>Anyone who handled or forwarded a message can add or change these lines, so PhishGuard treats them as claims. Checking SPF or DKIM properly needs live lookups when the email arrives, and PhishGuard works offline. A missing result means unknown, not failed.</p>
      {!authentication.trusted_authserv_ids_configured && <p>No trusted receiving server is configured, so every result is shown as claimed.</p>}
    </details>
  </section>
}

function WarningSigns({ indicators }) {
  return <section className="panel" aria-labelledby="email-signs-heading">
    <div className="panel-heading"><div><h2 id="email-signs-heading">Warning signs</h2><p className="panel-scope">Rule-based. A sign is a reason to look closer, not proof of phishing.</p></div></div>
    {indicators.length === 0 ? <p className="empty-state">No rule-based warning signs were found. This does not mean the email is safe.</p>
      : <ul className="email-signs">{indicators.map((item) => <li key={item.code} className={`email-sign ${item.kind}`}>
        <Icon name={item.kind === 'indicator' ? 'alert' : 'info'} size={17} />
        <div><span className="email-sign-kind">{item.kind === 'indicator' ? 'Warning sign' : 'For information'}</span><p>{item.text}</p></div>
      </li>)}</ul>}
  </section>
}

function LinkFactors({ token, url }) {
  const [state, setState] = useState({ status: 'idle', factors: [], error: '' })
  const explain = async () => {
    setState({ status: 'loading', factors: [], error: '' })
    try {
      const result = await predictUrl(token, url)
      setState({ status: 'done', factors: result.top_factors || [], error: '' })
    } catch (requestError) {
      setState({ status: 'error', factors: [], error: requestError.message })
    }
  }
  if (state.status === 'idle') return <button type="button" className="text-button email-explain" onClick={explain}>Explain this link</button>
  if (state.status === 'loading') return <p className="email-factors" role="status">Calculating URL factors…</p>
  if (state.status === 'error') return <p className="email-factors" role="alert">Explanation unavailable: {state.error}</p>
  return <div className="email-factors">
    <strong>Top URL factors (SHAP)</strong>
    <ul>{state.factors.map((factor) => <li key={factor.feature || factor.label}><strong>{factor.label}</strong> ({String(factor.value)}): {factor.direction}</li>)}</ul>
  </div>
}

function Links({ links, urlModel, token }) {
  return <section className="panel" aria-labelledby="email-links-heading">
    <div className="panel-heading"><div><h2 id="email-links-heading">Links found</h2><p className="panel-scope">Checked by the offline URL model. Links are never opened.</p></div><span className="count-pill">{links.found} found</span></div>
    {links.results.length === 0 ? <p className="empty-state">No HTTP or HTTPS links were found.</p>
      : <ol className="email-links">{links.results.map((link) => <li key={link.url} className="email-link">
        <div className="email-link-main">
          <code>{link.url}</code>
          <small>{SOURCE_LABELS[link.source] || link.source}{link.display_text ? ` · shown as “${link.display_text}”` : ''}</small>
        </div>
        {link.prediction
          ? <div className="email-link-verdict">
            <span className={`email-verdict ${link.prediction}`}>{link.prediction}</span>
            <span className="email-probability">{asPercent(link.phishing_probability)} phishing probability</span>
          </div>
          : <span className="email-link-verdict email-missing">{urlModel.available ? 'Not analysed' : 'URL model unavailable'}</span>}
        {link.prediction && <LinkFactors token={token} url={link.url} />}
      </li>)}</ol>}
    {links.skipped.length > 0 && <p className="email-small">Skipped: {links.skipped.map((item) => `${item.count} ${SKIP_LABELS[item.reason] || item.reason}`).join(', ')}.</p>}
  </section>
}

function NotChecked({ unavailable, defects }) {
  return <section className="panel" aria-labelledby="email-unavailable-heading">
    <div className="panel-heading"><div><h2 id="email-unavailable-heading">Not checked or unavailable</h2><p className="panel-scope">Missing evidence means unknown, not safe and not failed.</p></div></div>
    <ul className="email-unavailable">
      {unavailable.map((item) => <li key={item.code}>{item.text}</li>)}
      {defects.length > 0 && <li>The message structure had problems ({defects.join(', ')}). Results may be incomplete.</li>}
      {unavailable.length === 0 && defects.length === 0 && <li>Nothing was skipped.</li>}
    </ul>
  </section>
}

export default function EmailInspection({ token }) {
  const [raw, setRaw] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const fileInput = useRef(null)
  const size = byteLength(raw)

  const loadFile = async (event) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setError('')
    if (file.size > MAX_EMAIL_BYTES) { setError('The file is larger than 1,000 KB.'); return }
    setRaw(await file.text())
    setResult(null)
  }

  const submit = async (event) => {
    event.preventDefault()
    if (size > MAX_EMAIL_BYTES) { setError('The email is larger than 1,000 KB.'); return }
    setLoading(true); setError(''); setResult(null)
    try { setResult(await inspectEmail(token, raw)) } catch (requestError) { setError(requestError.message) } finally { setLoading(false) }
  }

  return <>
    <form className="detection-form email-form" onSubmit={submit}>
      <label htmlFor="email-raw">Raw email (headers and body)</label>
      <p className="email-help" id="email-raw-help">Use your mail app’s “Show original” or “View source” option and paste everything, or open a saved .eml file.</p>
      <textarea id="email-raw" aria-describedby="email-raw-help email-raw-size" value={raw} onChange={(event) => setRaw(event.target.value)} rows={10} spellCheck={false} placeholder={'From: Sender <sender@example.com>\nSubject: …\n\nMessage text…'} required />
      <div className="email-form-actions">
        <span id="email-raw-size" className={size > MAX_EMAIL_BYTES ? 'email-size over' : 'email-size'}>{Math.ceil(size / 1000).toLocaleString()} KB of 1,000 KB</span>
        <input ref={fileInput} id="email-file" type="file" accept=".eml,.txt,message/rfc822" className="sr-only" onChange={loadFile} />
        <button type="button" className="secondary-button compact" onClick={() => fileInput.current?.click()}><Icon name="mail" size={16} />Open .eml file</button>
        {raw && <button type="button" className="secondary-button compact" onClick={() => { setRaw(''); setResult(null); setError('') }}>Clear</button>}
        <button className="primary-button" disabled={loading}>{loading ? 'Inspecting…' : 'Inspect email'}</button>
      </div>
      <p className="email-privacy"><Icon name="check" size={15} />Inspected offline and not saved. Links are not visited, images are not loaded, attachments are not opened and nothing is sent.</p>
    </form>
    {error && <div className="dashboard-error" role="alert">{error}</div>}
    {loading && <p className="loading-state" role="status">Inspecting the email…</p>}
    {result && <div className="email-results" aria-live="polite">
      <Summary result={result} />
      <div className="email-columns">
        <SenderDetails headers={result.headers} message={result.message} />
        <Authentication authentication={result.authentication} />
      </div>
      <WarningSigns indicators={result.indicators} />
      <Links links={result.links} urlModel={result.url_model} token={token} />
      <NotChecked unavailable={result.unavailable} defects={result.parse_defects} />
    </div>}
  </>
}
