import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import WorkflowMap from './WorkflowMap.jsx'
import { WORKFLOWS } from './workflows.js'

const stepButton = (name) => screen.getByRole('button', { name: new RegExp(`^Step \\d+: ${name}$`) })
const detail = () => document.querySelector('.workflow-detail:not(.workflow-detail-sizer)')

beforeEach(() => localStorage.clear())
afterEach(() => cleanup())

describe('Workflow map', () => {
  it('reserves the tallest step with hidden, inert copies so the panel never resizes', () => {
    render(<WorkflowMap onNavigate={vi.fn()} />)
    const copies = document.querySelectorAll('.workflow-detail-sizer')
    expect(copies).toHaveLength(WORKFLOWS.reduce((total, item) => total + item.steps.length, 0))
    copies.forEach((copy) => {
      expect(copy).toHaveAttribute('aria-hidden', 'true')
      expect(copy).toHaveAttribute('inert')
    })
    expect(screen.getAllByRole('button', { name: 'Next step' })).toHaveLength(1)
  })

  it('shows the eight administrator steps in order with the first one selected', () => {
    render(<WorkflowMap onNavigate={vi.fn()} />)
    const steps = within(screen.getByRole('list', { name: 'Run a simulation steps' })).getAllByRole('button')
    expect(steps.map((step) => step.querySelector('.workflow-label').textContent)).toEqual([
      'Add users', 'Approve recipient emails', 'Prepare a template', 'Choose Mailpit or Gmail',
      'Create a campaign', 'Assign recipients', 'Preview and confirm', 'Review results',
    ])
    expect(steps[0]).toHaveAttribute('aria-current', 'step')
    expect(detail()).toHaveTextContent('Step 1 of 8')
  })

  it('opens the related page without doing anything else', () => {
    const onNavigate = vi.fn()
    render(<WorkflowMap onNavigate={onNavigate} />)
    fireEvent.click(stepButton('Choose Mailpit or Gmail'))
    expect(detail()).toHaveTextContent('Gmail sends real email')
    expect(detail()).toHaveTextContent('The Gmail address is the sender')
    fireEvent.click(screen.getByRole('button', { name: 'Open Sending profiles' }))
    expect(onNavigate).toHaveBeenCalledTimes(1)
    expect(onNavigate).toHaveBeenCalledWith('sendingProfiles')
  })

  it('states which steps send nothing and which one sends email', () => {
    render(<WorkflowMap onNavigate={vi.fn()} />)
    fireEvent.click(stepButton('Approve recipient emails'))
    expect(detail()).toHaveTextContent('Approving sends nothing')
    fireEvent.click(stepButton('Create a campaign'))
    expect(detail()).toHaveTextContent('Creating a campaign does not send anything')
    fireEvent.click(stepButton('Preview and confirm'))
    expect(detail()).toHaveTextContent('This is the step that sends campaign email')
  })

  it('moves between steps with arrow, Home and End keys', () => {
    render(<WorkflowMap onNavigate={vi.fn()} />)
    fireEvent.keyDown(stepButton('Add users'), { key: 'ArrowRight' })
    expect(stepButton('Approve recipient emails')).toHaveAttribute('aria-current', 'step')
    expect(stepButton('Approve recipient emails')).toHaveFocus()
    fireEvent.keyDown(stepButton('Approve recipient emails'), { key: 'End' })
    expect(stepButton('Review results')).toHaveFocus()
    fireEvent.keyDown(stepButton('Review results'), { key: 'Home' })
    expect(stepButton('Add users')).toHaveAttribute('tabindex', '0')
    expect(stepButton('Review results')).toHaveAttribute('tabindex', '-1')
  })

  it('switches workflows with tabs and arrow keys', () => {
    render(<WorkflowMap onNavigate={vi.fn()} />)
    const adminTab = screen.getByRole('tab', { name: 'Run a simulation' })
    fireEvent.keyDown(adminTab, { key: 'ArrowRight' })
    const recipientTab = screen.getByRole('tab', { name: 'What recipients see' })
    expect(recipientTab).toHaveAttribute('aria-selected', 'true')
    expect(recipientTab).toHaveFocus()
    expect(screen.getByRole('tabpanel')).toHaveAttribute('aria-labelledby', recipientTab.id)
    expect(within(screen.getByRole('list', { name: 'What recipients see steps' })).getAllByRole('button')).toHaveLength(5)
    fireEvent.click(stepButton('Controlled simulation'))
    expect(detail()).toHaveTextContent('never asks for or accepts credentials')
    expect(within(detail()).queryByRole('button', { name: /^Open/ })).not.toBeInTheDocument()
    fireEvent.keyDown(recipientTab, { key: 'ArrowLeft' })
    fireEvent.keyDown(screen.getByRole('tab', { name: 'Run a simulation' }), { key: 'ArrowLeft' })
    expect(screen.getByRole('tab', { name: 'Check a URL' })).toHaveAttribute('aria-selected', 'true')
  })

  it('explains that URL detection is offline and opens Detection', () => {
    const onNavigate = vi.fn()
    render(<WorkflowMap onNavigate={onNavigate} />)
    fireEvent.click(screen.getByRole('tab', { name: 'Check a URL' }))
    fireEvent.click(stepButton('Analyze it'))
    expect(detail()).toHaveTextContent('does not visit the website')
    fireEvent.click(screen.getByRole('button', { name: 'Open Detection' }))
    expect(onNavigate).toHaveBeenCalledWith('detection')
  })

  it('remembers when the guide is hidden', () => {
    const { unmount } = render(<WorkflowMap onNavigate={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Hide guide' }))
    expect(screen.queryByRole('tablist')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Show guide' })).toHaveAttribute('aria-expanded', 'false')
    unmount()
    render(<WorkflowMap onNavigate={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Show guide' })).toBeInTheDocument()
  })

  it('links every actionable step to an existing dashboard page', () => {
    const pages = new Set(['overview', 'users', 'templates', 'campaigns', 'detection', 'sendingProfiles'])
    WORKFLOWS.flatMap((workflow) => workflow.steps).filter((step) => step.page)
      .forEach((step) => expect(pages.has(step.page)).toBe(true))
  })
})
