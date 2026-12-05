import { useEffect, useState } from 'react'
import Icon from '../components/Icon.jsx'
import WorkflowMap from '../components/WorkflowMap.jsx'
import { adminProgress } from '../components/workflows.js'
import { getCampaignQuizResults, getSendingProfile, listTemplates, listUsers } from '../services/api.js'

const BANDS = [
  ['low', 'Low'],
  ['medium', 'Medium'],
  ['high', 'High'],
]
const bandLabel = Object.fromEntries(BANDS)

const share = (part, whole) => (whole ? Math.round((part / whole) * 100) : null)
const plural = (count, word, pluralWord = `${word}s`) => `${count} ${count === 1 ? word : pluralWord}`
const LEGACY_FLOW = 'legacy_continuation'
const AWARENESS_FLOW = 'immediate_awareness'
const FLOW_LABELS = { [LEGACY_FLOW]: 'Legacy practice page', [AWARENESS_FLOW]: 'Immediate awareness page' }

function Kpi({ icon, label, value, total, scope }) {
  return (
    <article className="kpi">
      <span className="kpi-icon"><Icon name={icon} size={26} /></span>
      <div>
        <h2>{label}</h2>
        <p className="kpi-value">{value}{total != null && <span> of {total}</span>}</p>
        <p className="kpi-scope">{scope}</p>
      </div>
    </article>
  )
}

function statusSummary(campaigns) {
  const counts = campaigns.reduce((result, campaign) => ({ ...result, [campaign.status]: (result[campaign.status] || 0) + 1 }), {})
  const text = Object.entries(counts).map(([status, count]) => `${count} ${status}`).join(' · ')
  return text || 'None created yet'
}

function arcPath(cx, cy, outer, inner, start, end) {
  const point = (radius, angle) => [cx + radius * Math.sin(angle), cy - radius * Math.cos(angle)]
  const large = end - start > Math.PI ? 1 : 0
  const [x1, y1] = point(outer, start)
  const [x2, y2] = point(outer, end)
  const [x3, y3] = point(inner, end)
  const [x4, y4] = point(inner, start)
  return `M${x1} ${y1}A${outer} ${outer} 0 ${large} 1 ${x2} ${y2}L${x3} ${y3}A${inner} ${inner} 0 ${large} 0 ${x4} ${y4}Z`
}

// Scores from the two flows have different maximums, so say how many come from each.
function ScoreBasisNote({ users, method }) {
  const awarenessOnly = users.filter((user) => user.score_basis === AWARENESS_FLOW).length
  const mixed = users.filter((user) => user.score_basis === 'mixed').length
  if (!awarenessOnly && !mixed) return null
  return <p>
    {awarenessOnly > 0 && <>{plural(awarenessOnly, 'person has', 'people have')} scores only from immediate-awareness campaigns, which have no submission component, so those scores cannot exceed {method?.immediate_awareness_maximum ?? 55}{method && method.immediate_awareness_maximum < method.high_threshold ? ' and cannot reach High' : ''}. </>}
    {mixed > 0 && <>{plural(mixed, 'person’s score mixes', 'people’s scores mix')} both flows. </>}
    Compare scores only within the same flow.
  </p>
}

function RiskDistribution({ users, method }) {
  const counts = Object.fromEntries(BANDS.map(([band]) => [band, users.filter((user) => user.risk_band === band).length]))
  const total = users.length
  const size = 180
  const center = size / 2
  const outer = 84
  const inner = 52
  let cursor = 0
  // Drawn clockwise from 12 o'clock as medium, high, low so warning colors read first.
  const segments = [BANDS[1], BANDS[2], BANDS[0]].filter(([band]) => counts[band] > 0).map(([band, label]) => {
    const start = cursor
    cursor += (counts[band] / total) * Math.PI * 2
    return { band, label, start, end: cursor, percent: share(counts[band], total) }
  })

  const roundedTotal = BANDS.reduce((sum, [band]) => sum + share(counts[band], total), 0)

  return (
    <section className="panel risk-panel" aria-labelledby="risk-heading">
      <div className="panel-heading">
        <div><h2 id="risk-heading">Risk distribution</h2><p className="panel-scope">All campaigns · {plural(total, 'person', 'people')}</p></div>
      </div>
      {total === 0 ? <p className="empty-state">No results. Risk bands appear after recipients are assigned to a campaign.</p> : <>
        <div className="donut-wrap">
          <svg className="donut" viewBox={`0 0 ${size} ${size}`} role="img" aria-label={`Risk distribution: ${BANDS.map(([band, label]) => `${label} ${counts[band]}`).join(', ')} of ${plural(total, 'person', 'people')}`}>
            {segments.length === 1
              ? <><circle cx={center} cy={center} r={(outer + inner) / 2} className={`donut-ring risk-fill-${segments[0].band}`} strokeWidth={outer - inner} /><text x={center} y={center - outer + (outer - inner) / 2 + 4} className="donut-label">100%</text></>
              : segments.map((segment) => {
                const middle = (segment.start + segment.end) / 2
                const labelRadius = (outer + inner) / 2
                return <g key={segment.band}>
                  <path d={arcPath(center, center, outer, inner, segment.start, segment.end)} className={`donut-segment risk-fill-${segment.band}`}><title>{`${segment.label}: ${counts[segment.band]} (${segment.percent}%)`}</title></path>
                  {segment.end - segment.start > 0.45 && <text x={center + labelRadius * Math.sin(middle)} y={center - labelRadius * Math.cos(middle) + 4} className="donut-label">{segment.percent}%</text>}
                </g>
              })}
            <text x={center} y={center + 4} className="donut-total">{total}</text>
            <text x={center} y={center + 22} className="donut-caption">{total === 1 ? 'person' : 'people'}</text>
          </svg>
        </div>
        <ul className="risk-legend">
          <li className="legend-head" aria-hidden="true"><span /><span>Band</span><span>Share</span><span>People</span></li>
          {BANDS.map(([band, label]) => <li key={band}>
            <span className={`swatch risk-fill-${band}`} aria-hidden="true" />
            <span>{label}</span>
            <span className="legend-share">{share(counts[band], total)}%</span>
            <strong>{counts[band]}</strong>
          </li>)}
        </ul>
        <div className="risk-notes">
          {roundedTotal !== 100 && <p>Percentages rounded, so they total {roundedTotal}%.</p>}
          {method && <p>Bands use each person’s mean risk score across their campaigns: High {method.high_threshold}–100, Medium {method.medium_threshold}–{method.high_threshold - 1}, Low 0–{method.medium_threshold - 1}. Points come from clicking the link, continuing on the practice page (legacy campaigns only), incomplete training and quiz gaps.</p>}
          <ScoreBasisNote users={users} method={method} />
        </div>
      </>}
    </section>
  )
}

function axisTicks(max) {
  if (max <= 10) return Array.from({ length: max + 1 }, (_, index) => index)
  const step = Math.ceil(max / 5)
  const ticks = []
  for (let value = 0; value < max; value += step) ticks.push(value)
  return [...ticks, max]
}

function QuizResults({ campaign, token }) {
  const [state, setState] = useState({ campaignId: null, results: null, error: '' })

  useEffect(() => {
    let cancelled = false
    getCampaignQuizResults(token, campaign.campaign_id)
      .then((data) => { if (!cancelled) setState({ campaignId: campaign.campaign_id, results: data.results, error: '' }) })
      .catch((requestError) => { if (!cancelled) setState({ campaignId: campaign.campaign_id, results: null, error: requestError.message }) })
    return () => { cancelled = true }
  }, [campaign.campaign_id, campaign.quiz_responses, token])

  const current = state.campaignId === campaign.campaign_id
  const results = current ? state.results : null
  const shown = results?.slice(0, 8) || []

  return (
    <div className="quiz-strip">
      <div className="quiz-strip-label"><Icon name="quiz" size={22} /><div><h3>Quiz results</h3><span>{campaign.average_quiz_percentage == null ? 'No quiz responses after acceptance' : `${campaign.average_quiz_percentage}% average · ${plural(campaign.quiz_responses, 'response')} after acceptance, latest score each`}</span></div></div>
      <div className="quiz-chips" aria-live="polite" aria-label="Latest stored score per person, all records">
        {!current && <span className="quiz-note">Loading quiz results…</span>}
        {current && state.error && <span className="quiz-note">Quiz scores unavailable: {state.error}</span>}
        {current && results && results.length === 0 && <span className="quiz-note">No results</span>}
        {shown.map((result) => <span className="quiz-chip" key={result.quiz_id} title={`${result.percentage}%`}><Icon name="account" size={16} />{result.score}/{result.total_questions}</span>)}
        {results && results.length > shown.length && <span className="quiz-note">+{results.length - shown.length} more</span>}
      </div>
    </div>
  )
}

function DeliveryLine({ campaign }) {
  const { delivery } = campaign
  return <p className="delivery-line">
    {plural(campaign.recipient_count, 'assignment')} · {delivery.accepted} accepted by the mail server
    {delivery.delivery_issue > 0 && <> · {plural(delivery.delivery_issue, 'delivery issue')}</>}
    {delivery.not_sent > 0 && <> · {delivery.not_sent} not sent</>}
  </p>
}

const OUTSIDE = [
  ['before_acceptance', 'Recorded before the email was accepted'],
  ['no_acceptance', 'Recorded with no accepted email'],
  ['timing_not_recorded', 'Recorded without a time'],
]
const OUTCOME_WORDS = {
  clicked: ['click', 'clicks'],
  submitted: ['practice-page continuation', 'practice-page continuations'],
  training_completed: ['quiz submission', 'quiz submissions'],
}

// Activity kept visible but out of every rate (see the metric definitions).
function OutsideRates({ rates }) {
  const lines = OUTSIDE.map(([key, label]) => [label, Object.entries(rates?.[key] || {})
    .filter(([, count]) => count > 0)
    .map(([outcome, count]) => plural(count, ...OUTCOME_WORDS[outcome]))]).filter(([, parts]) => parts.length)
  if (!lines.length) return null
  return <div className="outside-rates" role="note" aria-labelledby="outside-rates-heading">
    <h3 id="outside-rates-heading"><Icon name="info" size={16} />Not counted in the rates</h3>
    <ul>{lines.map(([label, parts]) => <li key={label}>{label}: {parts.join(', ')}</li>)}</ul>
  </div>
}

function CampaignOutcomes({ campaigns, token }) {
  const [selectedId, setSelectedId] = useState(null)
  const campaign = campaigns.find((item) => item.campaign_id === selectedId) || campaigns[0]

  if (!campaign) {
    return <section className="panel outcomes-panel" aria-labelledby="outcomes-heading">
      <div className="panel-heading"><div><h2 id="outcomes-heading">Campaign outcomes</h2><p className="panel-scope">No campaign selected</p></div></div>
      <p className="empty-state">No campaigns yet. Create one on Campaigns and assign approved recipients to start collecting outcomes.</p>
    </section>
  }

  const max = campaign.delivery.accepted
  // Only the legacy practice page has a continuation step; elsewhere the row is not applicable, not 0%.
  const noContinuation = campaign.continuation?.applicable === false
  const rows = [
    ['Accepted by the mail server', max, 'assigned'],
    ['Clicked', campaign.unique_clicked, 'clicked'],
    ['Continued on the practice page', campaign.unique_submitted, 'submitted'],
    ['Training completed (quiz submitted)', campaign.training_completed, 'training'],
  ]
  const ticks = axisTicks(max)

  return (
    <section className="panel outcomes-panel" aria-labelledby="outcomes-heading">
      <div className="panel-heading">
        <div><h2 id="outcomes-heading">{campaign.campaign_name}</h2><p className="panel-scope">Selected campaign · <span className="status-text">{campaign.status}</span>{FLOW_LABELS[campaign.participant_flow] && <> · {FLOW_LABELS[campaign.participant_flow]}</>}</p></div>
        {campaigns.length > 1 && <div className="campaign-select">
          <label htmlFor="overview-campaign">Campaign</label>
          <select id="overview-campaign" value={campaign.campaign_id} onChange={(event) => setSelectedId(Number(event.target.value))}>
            {campaigns.map((item) => <option key={item.campaign_id} value={item.campaign_id}>{item.campaign_name}</option>)}
          </select>
        </div>}
      </div>
      <DeliveryLine campaign={campaign} />
      {campaign.recipient_count === 0 ? <p className="empty-state">No recipients assigned to this campaign yet.</p>
        : max === 0 ? <p className="empty-state">No emails accepted by the mail server yet, so rates are unavailable.</p> : <>
        <div className="bar-chart" role="img" aria-label={`${campaign.campaign_name}: ${rows.map(([label, value, tone]) => `${label} ${tone === 'submitted' && noContinuation ? 'not applicable' : value}`).join(', ')}, out of ${max} accepted emails`}>
          {rows.map(([label, value, tone]) => {
            if (tone === 'submitted' && noContinuation) {
              return <div className="bar-row" key={label} title={`${label}: not applicable, this campaign has no practice-page step`}>
                <span className="bar-label">{label}</span>
                <div className="bar-track bar-na">Not applicable: no practice-page step</div>
                <span className="bar-share" />
              </div>
            }
            const width = (value / max) * 100
            const inside = width >= 80
            const percent = share(value, max)
            return <div className="bar-row" key={label} title={`${label}: ${value} of ${max} accepted emails (${percent}%)`}>
              <span className="bar-label">{label}</span>
              <div className="bar-track">
                {ticks.map((tick) => <span key={tick} className="bar-gridline" style={{ left: `${(tick / max) * 100}%` }} />)}
                {value > 0 && <span className={`bar-fill bar-${tone}`} style={{ width: `${width}%` }}>{inside && <span className="bar-value inside">{value}</span>}</span>}
                {!inside && <span className="bar-value" style={{ left: `calc(${width}% + ${value > 0 ? 8 : 4}px)` }}>{value}</span>}
              </div>
              <span className="bar-share">{tone === 'assigned' ? '' : `${percent}%`}</span>
            </div>
          })}
          <div className="bar-row bar-axis" aria-hidden="true">
            <span />
            <div className="bar-track">{ticks.map((tick) => <span key={tick} className="bar-tick" style={{ left: `${(tick / max) * 100}%` }}>{tick}</span>)}</div>
            <span />
          </div>
        </div>
        <p className="chart-note">Out of recipient assignments whose email the mail server accepted, counting only activity at or after acceptance. Accepted is not confirmed inbox delivery. A recorded click shows the link was requested; an email security scanner can produce the same record. Training is marked complete when the quiz is submitted; a recorded submission is activity, not proof that a person took the quiz, because automated tools can also submit forms.{noContinuation && ' This campaign uses the immediate awareness page, which has no practice-page step.'}</p>
      </>}
      <OutsideRates rates={campaign.outside_rates} />
      <QuizResults campaign={campaign} token={token} />
    </section>
  )
}

// Precise, recorded states only. None of these labels claims a person is safe.
function personFacts(user) {
  const of = (count) => `${count} of ${user.campaigns_assessed}`
  return [
    user.clicked_campaigns ? ['cursor', `Clicked the link (${of(user.clicked_campaigns)})`] : ['info', 'No click recorded'],
    user.submitted_campaigns > 0 && ['alert', `Continued on the practice page (${user.submitted_campaigns} of ${user.assessment_flows?.[LEGACY_FLOW] ?? user.campaigns_assessed} legacy)`],
    ['training', `Training completed ${of(user.completed_training)}`],
    ['quiz', user.average_quiz_percentage == null ? 'No quiz result' : `Quiz average ${user.average_quiz_percentage}%`],
    user.score_basis === AWARENESS_FLOW && ['info', 'Awareness-page campaigns only: no submission component, maximum 55'],
    user.score_basis === 'mixed' && ['info', 'Score mixes both flows: not directly comparable'],
  ].filter(Boolean)
}

function CoachingPriorities({ users, method }) {
  return (
    <section className="panel coaching-panel" aria-labelledby="coaching-heading">
      <div className="panel-heading">
        <div><h2 id="coaching-heading">Coaching priorities</h2><p className="panel-scope">All campaigns · highest risk score first</p></div>
      </div>
      {users.length === 0 ? <p className="empty-state">No results. Risk scores appear after recipients are assigned to a campaign.</p> : <>
        {/* Only the cards scroll; tabIndex lets keyboard users focus and scroll the region. */}
        <div className="coaching-scroll" role="region" aria-label={`Coaching priorities, ${plural(users.length, 'person', 'people')}`} tabIndex={0}>
        <ol className="coaching-list">
          {users.map((user) => <li key={user.user_id} className="coaching-item">
            <div className="coaching-top">
              <span className="coaching-avatar" aria-hidden="true"><Icon name="account" size={20} /></span>
              <div className="coaching-name"><strong>{user.name}</strong><span>{user.department || 'No department'} · {plural(user.campaigns_assessed, 'campaign')}</span></div>
              <span className={`risk-badge risk-${user.risk_band}`}>{bandLabel[user.risk_band]}</span>
            </div>
            <div className="score-row">
              <div className="score-track" aria-hidden="true"><span className="score-fill" style={{ width: `${user.risk_score}%` }} /></div>
              <strong className="score-value">{user.risk_score}</strong>
            </div>
            <span className="score-caption">Risk score (0–100)<span className="sr-only">: {user.risk_score}, {bandLabel[user.risk_band]}</span></span>
            <ul className="coaching-facts" aria-label={`What was recorded for ${user.name}`}>{personFacts(user).map(([icon, text]) => <li key={text}><Icon name={icon} size={14} />{text}</li>)}</ul>
          </li>)}
        </ol>
        </div>
        {method && <details className="method-note">
          <summary>How risk scores are calculated</summary>
          <p>Per campaign: click {method.weights.clicked}, simulated submission {method.weights.submitted} (legacy practice-page campaigns only), incomplete training {method.weights.training_incomplete}, and quiz gap up to {method.weights.quiz_gap_maximum} points. A person’s score is the mean across their campaigns. High is {method.high_threshold} or more; Medium is {method.medium_threshold}–{method.high_threshold - 1}.</p>
        </details>}
      </>}
    </section>
  )
}

// Loads the records the workflow guide reports on. A source that fails stays
// undefined, so its steps show no status instead of a guess.
function useSetupRecords(token, loadedAt) {
  const [records, setRecords] = useState({})
  useEffect(() => {
    let cancelled = false
    const settle = (promise, pick) => promise.then(pick, () => undefined)
    Promise.all([
      settle(listUsers(token), (result) => result.users),
      settle(listTemplates(token), (result) => result.templates),
      settle(getSendingProfile(token), (result) => result.profile),
    ]).then(([users, templates, profile]) => { if (!cancelled) setRecords({ users, templates, profile }) })
    return () => { cancelled = true }
  }, [token, loadedAt])
  return records
}

// The guide sits below the analytics; move focus with the scroll so keyboard
// and screen-reader users land on it too.
function jumpToGuide(event) {
  const guide = document.getElementById('workflow-guide')
  if (!guide) return
  event.preventDefault()
  guide.scrollIntoView({ block: 'start' })
  guide.focus({ preventScroll: true })
}

export default function Overview({ data, error, loading, loadedAt, onNavigate, onRefresh, token }) {
  const records = useSetupRecords(token, loadedAt)
  const summary = data?.summary
  const quizResponses = data?.campaigns.reduce((total, campaign) => total + campaign.quiz_responses, 0) ?? 0
  const accepted = summary?.delivery.accepted
  // No accepted email means no denominator: the rate is unavailable, not 0%.
  const rate = (value, scope = 'Of accepted emails, after acceptance') => (accepted
    ? { value, total: accepted, scope }
    : { value: 'Unavailable', scope: 'No emails accepted yet' })

  return (
    <section className="overview-page" aria-labelledby="page-title">
      <div className="page-heading">
        <div>
          <h1 id="page-title">Awareness overview</h1>
          <p className="page-subtitle">All campaigns{loadedAt && <> · Updated <time dateTime={loadedAt.toISOString()}>{loadedAt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</time></>}</p>
          <a className="guide-link" href="#workflow-guide" onClick={jumpToGuide}>New here? See the workflow</a>
        </div>
        {onRefresh && <button type="button" className="secondary-button compact" onClick={() => { if (!loading) onRefresh() }} aria-disabled={loading || undefined}><Icon name="refresh" size={16} />{loading ? 'Refreshing…' : 'Refresh'}</button>}
      </div>
      {error && <div className="dashboard-error" role="alert">Unable to load campaign analytics: {error}</div>}
      {loading && !data && <p className="loading-state" role="status">Loading campaign analytics…</p>}
      {data && <>
        <section className="kpi-grid" aria-label="Summary metrics">
          <Kpi icon="campaigns" label="Campaigns" value={summary.total_campaigns} scope={statusSummary(data.campaigns)} />
          <Kpi icon="mail" label="Emails accepted" value={summary.delivery.accepted} total={summary.total_recipients} scope={`By the mail server, not confirmed inbox delivery · ${plural(summary.total_recipients, 'assignment')}, ${plural(summary.people_assigned, 'person', 'people')}`} />
          <Kpi icon="cursor" label="Clicked" {...rate(summary.unique_clicked)} />
          <Kpi icon="training" label="Training completed" {...rate(summary.training_completed, 'Quiz submitted after acceptance')} />
          <Kpi icon="quiz" label="Average quiz" value={summary.average_quiz_percentage == null ? 'Unavailable' : `${summary.average_quiz_percentage}%`} scope={quizResponses ? `Across ${plural(quizResponses, 'quiz response')} after acceptance` : 'No quiz responses after acceptance'} />
        </section>
        <div className="overview-grid">
          <RiskDistribution users={data.user_risks} method={data.risk_method} />
          <CampaignOutcomes campaigns={data.campaigns} token={token} />
          <CoachingPriorities users={data.user_risks} method={data.risk_method} />
        </div>
      </>}
      <WorkflowMap onNavigate={onNavigate} progress={adminProgress({ ...records, summary: data?.summary })} />
    </section>
  )
}
