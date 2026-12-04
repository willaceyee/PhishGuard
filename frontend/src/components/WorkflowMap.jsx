import { useEffect, useRef, useState } from 'react'
import Icon from './Icon.jsx'
import { PAGE_LABELS, WORKFLOWS } from './workflows.js'

const NOTE_ICONS = { info: 'info', safe: 'check', caution: 'alert' }
const STORAGE_KEY = 'phishguard_workflow_hidden'
const COMPACT_QUERY = '(max-width: 760px)'

function readHidden() {
  try { return localStorage.getItem(STORAGE_KEY) === '1' } catch { return false }
}

function useCompact() {
  const [compact, setCompact] = useState(() => typeof window !== 'undefined' && Boolean(window.matchMedia?.(COMPACT_QUERY).matches))
  useEffect(() => {
    const query = window.matchMedia?.(COMPACT_QUERY)
    if (!query) return undefined
    const update = () => setCompact(query.matches)
    update()
    query.addEventListener?.('change', update)
    return () => query.removeEventListener?.('change', update)
  }, [])
  return compact
}

function StepDetail({ workflow, index, onNavigate, onMove, sizer = false }) {
  const step = workflow.steps[index]
  const count = workflow.steps.length
  const target = step.page && onNavigate
  return (
    <div className={`workflow-detail${sizer ? ' workflow-detail-sizer' : ''}`} {...(sizer ? { 'aria-hidden': true, inert: true } : { id: `workflow-detail-${workflow.id}`, 'aria-live': 'polite' })}>
      <p className="workflow-detail-title"><strong>{step.label}</strong><span>Step {index + 1} of {count}</span></p>
      <div className="workflow-detail-part">
        <h3><Icon name="arrow" size={14} />{workflow.actor}</h3>
        <p>{step.action}</p>
      </div>
      <div className="workflow-detail-part">
        <h3><Icon name="check" size={14} />What happens next</h3>
        <p>{step.next}</p>
      </div>
      {step.note
        ? <p className={`workflow-note workflow-note-${step.note[0]}`}><Icon name={NOTE_ICONS[step.note[0]]} size={16} /><span>{step.note[1]}</span></p>
        : <span className="workflow-note-spacer" aria-hidden="true" />}
      <div className="workflow-detail-action">
        <span className="workflow-pager">
          <button type="button" className="workflow-pager-button" aria-label="Previous step" onClick={() => onMove(index - 1)} disabled={index === 0}><Icon name="chevronLeft" size={16} /></button>
          <button type="button" className="workflow-pager-button" aria-label="Next step" onClick={() => onMove(index + 1)} disabled={index === count - 1}><Icon name="chevronRight" size={16} /></button>
        </span>
        {target
          ? <button type="button" className="workflow-open" onClick={() => onNavigate(step.page)}>{step.button || `Open ${PAGE_LABELS[step.page]}`}<Icon name="arrow" size={16} /></button>
          : !step.page && <span className="workflow-offstage">Happens on the recipient’s side</span>}
      </div>
    </div>
  )
}

export default function WorkflowMap({ onNavigate, progress }) {
  const [hidden, setHidden] = useState(readHidden)
  const [workflowIndex, setWorkflowIndex] = useState(0)
  const [stepIndex, setStepIndex] = useState(0)
  const compact = useCompact()
  const tabs = useRef([])
  const steps = useRef([])
  const workflow = WORKFLOWS[workflowIndex]
  const count = workflow.steps.length

  const toggleHidden = () => {
    setHidden((value) => {
      try { localStorage.setItem(STORAGE_KEY, value ? '0' : '1') } catch { /* storage unavailable */ }
      return !value
    })
  }

  const selectWorkflow = (index, focus = false) => {
    setWorkflowIndex(index)
    setStepIndex(0)
    if (focus) tabs.current[index]?.focus()
  }

  const selectStep = (index, focus = false) => {
    const next = Math.min(count - 1, Math.max(0, index))
    setStepIndex(next)
    if (focus) steps.current[next]?.focus()
  }

  const onTabKey = (event) => {
    const last = WORKFLOWS.length - 1
    const moves = { ArrowRight: workflowIndex === last ? 0 : workflowIndex + 1, ArrowLeft: workflowIndex === 0 ? last : workflowIndex - 1, Home: 0, End: last }
    if (!(event.key in moves)) return
    event.preventDefault()
    selectWorkflow(moves[event.key], true)
  }

  const onStepKey = (event) => {
    const moves = { ArrowRight: stepIndex + 1, ArrowDown: stepIndex + 1, ArrowLeft: stepIndex - 1, ArrowUp: stepIndex - 1, Home: 0, End: count - 1 }
    if (!(event.key in moves)) return
    event.preventDefault()
    selectStep(moves[event.key], true)
  }

  const phaseStarts = {}
  let position = 0
  workflow.phases?.forEach(([name, length]) => { phaseStarts[position] = name; position += length })

  const detail = <StepDetail workflow={workflow} index={stepIndex} onNavigate={onNavigate} onMove={(index) => selectStep(index)} />

  return (
    <section className={`workflow-map ${hidden ? 'is-hidden' : ''}`} id="workflow-guide" tabIndex={-1} aria-labelledby="workflow-heading">
      <div className="workflow-head">
        <div className="workflow-title">
          <h2 id="workflow-heading">How PhishGuard works</h2>
          <p>{hidden ? 'Step-by-step guide to running simulations and checking URLs.' : workflow.summary}</p>
        </div>
        {!hidden && <div className="workflow-tabs" role="tablist" aria-label="Workflows">
          {WORKFLOWS.map((item, index) => (
            <button key={item.id} ref={(node) => { tabs.current[index] = node }} type="button" role="tab" id={`workflow-tab-${item.id}`}
              aria-selected={index === workflowIndex} aria-controls="workflow-panel" tabIndex={index === workflowIndex ? 0 : -1}
              onClick={() => selectWorkflow(index)} onKeyDown={onTabKey}>
              <Icon name={item.icon} size={16} /><span>{item.tab}</span>
            </button>
          ))}
        </div>}
        <button type="button" className="workflow-toggle" aria-expanded={!hidden} aria-controls="workflow-panel" onClick={toggleHidden}>
          {hidden ? 'Show guide' : 'Hide guide'}
        </button>
      </div>
      {!hidden && <div className="workflow-body" id="workflow-panel" role="tabpanel" aria-labelledby={`workflow-tab-${workflow.id}`}>
        {workflow.phases && <div className="workflow-phases" aria-hidden="true" style={{ gridTemplateColumns: workflow.phases.map(([, length]) => `${length}fr`).join(' ') }}>
          {workflow.phases.map(([name]) => <span key={name}>{name}</span>)}
        </div>}
        <ol className="workflow-steps" aria-label={`${workflow.tab} steps`} style={{ '--workflow-steps': count }}>
          {workflow.steps.map((step, index) => {
            const current = index === stepIndex
            const status = workflow.id === 'admin' ? progress?.[index] : null
            const statusId = `workflow-status-${workflow.id}-${index}`
            return (
              <li key={step.label} className={phaseStarts[index] ? 'workflow-phase-start' : undefined} data-phase={phaseStarts[index]}>
                <button ref={(node) => { steps.current[index] = node }} type="button"
                  className={`workflow-step ${step.sends ? 'sends' : ''}`} aria-current={current ? 'step' : undefined} aria-label={`Step ${index + 1}: ${step.label}`} aria-describedby={status ? statusId : undefined}
                  aria-controls={`workflow-detail-${workflow.id}`} tabIndex={current ? 0 : -1}
                  onClick={() => selectStep(index)} onKeyDown={onStepKey}>
                  <span className="workflow-node"><Icon name={step.icon} size={20} /><span className="workflow-number" aria-hidden="true">{index + 1}</span></span>
                  <span className="workflow-label">{step.label}
                    {status && <span className={`workflow-status ${status.done ? 'has-record' : ''}`} id={statusId}>
                      {status.done != null && <Icon name={status.done ? 'check' : 'circle'} size={14} />}{status.text}
                    </span>}
                  </span>
                </button>
                {compact && current && detail}
              </li>
            )
          })}
        </ol>
        {/* Invisible copies of every step share the grid cell, so the box is always as tall as the longest step and never jumps. */}
        {!compact && <div className="workflow-detail-stack">
          {WORKFLOWS.flatMap((item) => item.steps.map((_, index) => <StepDetail key={`${item.id}-${index}`} workflow={item} index={index} onNavigate={onNavigate} onMove={() => {}} sizer />))}
          {detail}
        </div>}
      </div>}
    </section>
  )
}
