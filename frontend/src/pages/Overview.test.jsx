import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import Overview from './Overview.jsx'
import { getCampaignQuizResults } from '../services/api.js'

vi.mock('../services/api.js', () => ({
  getCampaignQuizResults: vi.fn(),
  listUsers: vi.fn(() => Promise.resolve({ users: [{ simulation_email_approved: true }, { simulation_email_approved: false }] })),
  listTemplates: vi.fn(() => Promise.reject(new Error('offline'))),
  getSendingProfile: vi.fn(() => Promise.resolve({ profile: null })),
}))

const NO_OUTSIDE = { before_acceptance: { clicked: 0, submitted: 0, training_completed: 0 }, no_acceptance: { clicked: 0, submitted: 0, training_completed: 0 }, timing_not_recorded: { clicked: 0, submitted: 0, training_completed: 0 } }

const campaign = (overrides) => ({
  campaign_id: 1, campaign_name: 'Quarterly awareness exercise', status: 'completed',
  recipient_count: 3, unique_clicked: 2, unique_submitted: 1, training_completed: 2,
  delivery: { accepted: 3, delivery_issue: 0, not_sent: 0, acceptance_records: 3, delivery_issue_records: 0 },
  outside_rates: NO_OUTSIDE,
  click_through_rate: 66.7, submission_rate: 33.3, training_completion_rate: 66.7,
  quiz_responses: 2, average_quiz_percentage: 90, ...overrides,
})

const user = (overrides) => ({
  user_id: 1, name: 'Alex Morgan', email: 'alex@example.test', department: 'Finance', risk_score: 72, risk_band: 'high',
  campaigns_assessed: 1, clicked_campaigns: 1, submitted_campaigns: 1, completed_training: 1, average_quiz_percentage: 80, ...overrides,
})

const data = (overrides = {}) => ({
  summary: {
    total_campaigns: 1, total_users: 3, total_recipients: 3, people_assigned: 3, unique_clicked: 2, unique_submitted: 1,
    delivery: { accepted: 3, delivery_issue: 0, not_sent: 0, acceptance_records: 3, delivery_issue_records: 0 },
    outside_rates: NO_OUTSIDE,
    click_through_rate: 66.7, submission_rate: 33.3, training_completed: 2, training_completion_rate: 66.7,
    average_quiz_percentage: 90, high_risk_users: 1,
  },
  campaigns: [campaign()],
  user_risks: [
    user(),
    user({ user_id: 2, name: 'Priya Shah', department: 'Operations', risk_score: 55, risk_band: 'medium' }),
    user({ user_id: 3, name: 'Jordan Lee', department: 'Technology', risk_score: 0, risk_band: 'low' }),
  ],
  risk_method: { high_threshold: 60, medium_threshold: 30, weights: { clicked: 25, submitted: 45, training_incomplete: 20, quiz_gap_maximum: 10 } },
  ...overrides,
})

const kpi = (label) => screen.getByRole('heading', { level: 2, name: label }).closest('article')
const barRow = (label) => screen.getByText(label, { selector: '.bar-label' }).closest('.bar-row')

beforeEach(() => {
  getCampaignQuizResults.mockResolvedValue({ results: [
    { quiz_id: 1, score: 4, total_questions: 5, percentage: 80 },
    { quiz_id: 2, score: 5, total_questions: 5, percentage: 100 },
  ] })
})
afterEach(() => { cleanup(); vi.resetAllMocks() })

describe('Awareness overview', () => {
  it('shows summary counts with denominators and scope labels', async () => {
    render(<Overview data={data()} token="t" />)
    expect(kpi('Campaigns')).toHaveTextContent('1')
    expect(kpi('Campaigns')).toHaveTextContent('1 completed')
    expect(kpi('Emails accepted')).toHaveTextContent('3 of 3')
    expect(kpi('Emails accepted')).toHaveTextContent('not confirmed inbox delivery')
    expect(kpi('Clicked')).toHaveTextContent('2 of 3')
    expect(kpi('Training completed')).toHaveTextContent('2 of 3')
    expect(kpi('Average quiz')).toHaveTextContent('90%')
    expect(kpi('Average quiz')).toHaveTextContent('Across 2 quiz responses after acceptance')
    await screen.findByText('4/5')
  })

  it('distinguishes assignments from people when someone is in several campaigns', async () => {
    const overview = data({ summary: { ...data().summary, total_recipients: 4 } })
    render(<Overview data={overview} token="t" />)
    expect(kpi('Emails accepted')).toHaveTextContent('3 of 4')
    expect(kpi('Emails accepted')).toHaveTextContent('4 assignments, 3 people')
    await screen.findByText('4/5')
  })

  it('draws the selected campaign outcomes on a common count scale', async () => {
    render(<Overview data={data()} token="t" />)
    expect(barRow('Accepted by the mail server')).toHaveTextContent('3')
    expect(barRow('Clicked')).toHaveTextContent('267%')
    expect(barRow('Continued on the practice page')).toHaveTextContent('133%')
    expect(barRow('Training completed (quiz submitted)')).toHaveTextContent('267%')
    expect(screen.getByRole('img', { name: 'Quarterly awareness exercise: Accepted by the mail server 3, Clicked 2, Continued on the practice page 1, Training completed (quiz submitted) 2, out of 3 accepted emails' })).toBeInTheDocument()
    expect(screen.getByText(/3 assignments · 3 accepted by the mail server/)).toBeInTheDocument()
    expect(screen.queryByRole('note', { name: 'Not counted in the rates' })).not.toBeInTheDocument()
    expect(await screen.findByText('5/5')).toBeInTheDocument()
    expect(getCampaignQuizResults).toHaveBeenCalledWith('t', 1)
  })

  it('shows continuation as not applicable for immediate-awareness campaigns', async () => {
    const awareness = campaign({ participant_flow: 'immediate_awareness', unique_submitted: 0, submission_rate: null, continuation: { applicable: false, accepted: 0 } })
    render(<Overview data={data({ campaigns: [awareness] })} token="t" />)
    expect(barRow('Continued on the practice page')).toHaveTextContent('Not applicable')
    expect(barRow('Continued on the practice page')).not.toHaveTextContent('0%')
    expect(screen.getByText(/Immediate awareness page/)).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Continued on the practice page not applicable/ })).toBeInTheDocument()
    expect(screen.getByText(/not proof that a person took the quiz/)).toBeInTheDocument()
    await screen.findByText('5/5')
  })

  it('labels legacy campaigns and keeps their continuation rate', async () => {
    render(<Overview data={data({ campaigns: [campaign({ participant_flow: 'legacy_continuation', continuation: { applicable: true, accepted: 3 } })] })} token="t" />)
    expect(screen.getByText(/Legacy practice page/)).toBeInTheDocument()
    expect(barRow('Continued on the practice page')).toHaveTextContent('133%')
    await screen.findByText('5/5')
  })

  it('discloses that awareness-only and mixed scores are not comparable', async () => {
    const method = { high_threshold: 60, medium_threshold: 30, immediate_awareness_maximum: 55, weights: { clicked: 25, submitted: 45, training_incomplete: 20, quiz_gap_maximum: 10 } }
    render(<Overview data={data({ risk_method: method, user_risks: [
      user({ score_basis: 'immediate_awareness', risk_score: 55, risk_band: 'medium' }),
      user({ user_id: 2, name: 'Priya Shah', score_basis: 'mixed' }),
    ] })} token="t" />)
    expect(screen.getByText(/1 person has scores only from immediate-awareness campaigns.*cannot exceed 55 and cannot reach High/)).toBeInTheDocument()
    expect(screen.getByText(/1 person’s score mixes both flows/)).toBeInTheDocument()
    expect(screen.getAllByText(/Compare scores only within the same flow/).length).toBeGreaterThan(0)
    await screen.findByText('5/5')
  })

  it('lists coaching priorities by risk score with band labels', async () => {
    render(<Overview data={data()} token="t" />)
    const list = screen.getByRole('heading', { name: 'Coaching priorities' }).closest('section').querySelector('ol')
    const names = [...list.children].map((item) => item.querySelector('strong').textContent)
    expect(names).toEqual(['Alex Morgan', 'Priya Shah', 'Jordan Lee'])
    expect(screen.getAllByText('Risk score (0–100)')).toHaveLength(3)
    const alex = screen.getByText('Alex Morgan').closest('li')
    expect(alex).toHaveTextContent('High')
    expect(alex).toHaveTextContent('72')
    await screen.findByText('4/5')
  })

  it('reports workflow progress from saved records and leaves unknown steps blank', async () => {
    render(<Overview data={data()} token="t" />)
    const step = (name) => screen.getByRole('button', { name: new RegExp(`^Step \\d+: ${name}$`) })
    await vi.waitFor(() => expect(step('Approve recipient emails')).toHaveAccessibleDescription('1 of 2 approved'))
    expect(step('Add users')).toHaveAccessibleDescription('2 people added')
    expect(step('Prepare a template')).toHaveAccessibleDescription('')
    expect(step('Choose Mailpit or Gmail')).toHaveAccessibleDescription('Mailpit only')
    expect(step('Assign recipients')).toHaveAccessibleDescription('3 assigned')
    expect(step('Preview and confirm')).toHaveAccessibleDescription('3 accepted by the mail server')
    expect(step('Review results')).toHaveAccessibleDescription('')
    expect(screen.queryByText(/You are here/)).not.toBeInTheDocument()
    await screen.findByText('4/5')
  })

  it('puts analytics first and links to the guide below them', async () => {
    const { container } = render(<Overview data={data()} token="t" />)
    const order = [...container.querySelectorAll('.kpi-grid, .overview-grid, #workflow-guide')].map((node) => node.className.split(' ')[0])
    expect(order).toEqual(['kpi-grid', 'overview-grid', 'workflow-map'])
    const link = screen.getByRole('link', { name: 'New here? See the workflow' })
    expect(link).toHaveAttribute('href', '#workflow-guide')
    Element.prototype.scrollIntoView = vi.fn()
    fireEvent.click(link)
    expect(document.activeElement).toBe(container.querySelector('#workflow-guide'))
    await screen.findByText('4/5')
  })

  it('labels each panel scope and explains rounded risk shares from the stored formula', async () => {
    const bands = ['low', 'medium', 'medium', 'medium', 'medium', 'high']
    render(<Overview data={data({ user_risks: bands.map((risk_band, index) => user({ user_id: index + 1, name: `P${index}`, risk_band })) })} token="t" />)
    const risk = screen.getByRole('heading', { name: 'Risk distribution' }).closest('section')
    expect(risk).toHaveTextContent('All campaigns · 6 people')
    expect(risk).toHaveTextContent('Percentages rounded, so they total 101%.')
    expect(risk).toHaveTextContent('High 60–100, Medium 30–59, Low 0–29')
    expect(screen.getByRole('heading', { name: 'Quarterly awareness exercise' }).closest('section')).toHaveTextContent('Selected campaign · completed')
    expect(screen.getByRole('heading', { name: 'Coaching priorities' }).closest('section')).toHaveTextContent('All campaigns · highest risk score first')
    await screen.findByText('4/5')
  })

  it('omits the rounding note when the shares total 100%', async () => {
    const bands = ['low', 'medium', 'high', 'high']
    render(<Overview data={data({ user_risks: bands.map((risk_band, index) => user({ user_id: index + 1, name: `P${index}`, risk_band })) })} token="t" />)
    expect(screen.queryByText(/Percentages rounded/)).not.toBeInTheDocument()
    await screen.findByText('4/5')
  })

  it('keeps every coaching card, in risk order, inside one labelled focusable scroll region', async () => {
    const many = Array.from({ length: 30 }, (_, index) => user({ user_id: index + 1, name: `Person ${index + 1}`, risk_score: 90 - index }))
    render(<Overview data={data({ user_risks: many })} token="t" />)
    const region = screen.getByRole('region', { name: 'Coaching priorities, 30 people' })
    expect(region).toHaveAttribute('tabindex', '0')
    expect(region).not.toContainElement(screen.getByRole('heading', { name: 'Coaching priorities' }))
    const names = [...region.querySelector('ol').children].map((item) => item.querySelector('strong').textContent)
    expect(names).toEqual(many.map((item) => item.name))
    expect(region).not.toContainElement(screen.getByText('How risk scores are calculated'))
    await screen.findByText('4/5')
  })

  it('describes each person with recorded facts, never as safe', async () => {
    render(<Overview data={data({ user_risks: [user({ name: 'Jordan Lee', clicked_campaigns: 0, submitted_campaigns: 0, average_quiz_percentage: null })] })} token="t" />)
    const facts = screen.getByRole('list', { name: 'What was recorded for Jordan Lee' })
    expect(facts).toHaveTextContent('No click recorded')
    expect(facts).toHaveTextContent('Training completed 1 of 1')
    expect(facts).toHaveTextContent('No quiz result')
    expect(facts).not.toHaveTextContent(/practice page|safe/i)
    await screen.findByText('4/5')
  })

  it('keeps zero values distinct from missing results', async () => {
    getCampaignQuizResults.mockResolvedValue({ results: [] })
    const overview = data({
      summary: { ...data().summary, unique_clicked: 0, training_completed: 0, average_quiz_percentage: null },
      campaigns: [campaign({ unique_clicked: 0, unique_submitted: 0, training_completed: 0, quiz_responses: 0, average_quiz_percentage: null })],
    })
    render(<Overview data={overview} token="t" />)
    expect(kpi('Clicked')).toHaveTextContent('0 of 3')
    expect(kpi('Average quiz')).toHaveTextContent('Unavailable')
    expect(kpi('Average quiz')).toHaveTextContent('No quiz responses after acceptance')
    expect(barRow('Clicked')).toHaveTextContent('00%')
    expect(await screen.findByText('No results', { selector: '.quiz-note' })).toBeInTheDocument()
  })

  it('shows rates as unavailable, not 0%, when no email was accepted', async () => {
    const delivery = { accepted: 0, delivery_issue: 1, not_sent: 2, acceptance_records: 0, delivery_issue_records: 1 }
    const overview = data({
      summary: { ...data().summary, delivery, unique_clicked: 0, training_completed: 0, average_quiz_percentage: null, click_through_rate: null },
      campaigns: [campaign({ delivery, unique_clicked: 0, unique_submitted: 0, training_completed: 0, quiz_responses: 0, average_quiz_percentage: null, click_through_rate: null })],
    })
    render(<Overview data={overview} token="t" />)
    expect(kpi('Clicked')).toHaveTextContent('Unavailable')
    expect(kpi('Clicked')).toHaveTextContent('No emails accepted yet')
    expect(kpi('Clicked')).not.toHaveTextContent('0%')
    expect(kpi('Training completed')).toHaveTextContent('Unavailable')
    expect(screen.getByText('No emails accepted by the mail server yet, so rates are unavailable.')).toBeInTheDocument()
    expect(screen.queryByRole('img', { name: /out of 0/ })).not.toBeInTheDocument()
    expect(screen.getByText(/3 assignments · 0 accepted by the mail server · 1 delivery issue · 2 not sent/)).toBeInTheDocument()
    await screen.findByText('4/5')
  })

  it('lists activity kept out of the rates by reason', async () => {
    const outside_rates = {
      before_acceptance: { clicked: 1, submitted: 0, training_completed: 0 },
      no_acceptance: { clicked: 2, submitted: 1, training_completed: 0 },
      timing_not_recorded: { clicked: 0, submitted: 0, training_completed: 1 },
    }
    render(<Overview data={data({ campaigns: [campaign({ outside_rates })] })} token="t" />)
    const note = screen.getByRole('note', { name: 'Not counted in the rates' })
    expect(note).toHaveTextContent('Recorded before the email was accepted: 1 click')
    expect(note).toHaveTextContent('Recorded with no accepted email: 2 clicks, 1 practice-page continuation')
    expect(note).toHaveTextContent('Recorded without a time: 1 quiz submission')
    await screen.findByText('4/5')
  })

  it('offers a campaign selector when several campaigns exist', async () => {
    const second = campaign({ campaign_id: 2, campaign_name: 'Invoice exercise', recipient_count: 4, unique_clicked: 1, unique_submitted: 0, training_completed: 3 })
    render(<Overview data={data({ campaigns: [campaign(), second] })} token="t" />)
    await screen.findByText('4/5')
    fireEvent.change(screen.getByLabelText('Campaign'), { target: { value: '2' } })
    expect(screen.getByRole('heading', { name: 'Invoice exercise' })).toBeInTheDocument()
    expect(barRow('Accepted by the mail server')).toHaveTextContent('3')
    expect(barRow('Training completed (quiz submitted)')).toHaveTextContent('3100%')
    expect(getCampaignQuizResults).toHaveBeenLastCalledWith('t', 2)
  })

  it('shows empty states when there are no campaigns or assignments', () => {
    render(<Overview data={data({ campaigns: [], user_risks: [], summary: { ...data().summary, total_campaigns: 0, total_recipients: 0, people_assigned: 0, delivery: { accepted: 0, delivery_issue: 0, not_sent: 0, acceptance_records: 0, delivery_issue_records: 0 }, unique_clicked: 0, training_completed: 0, average_quiz_percentage: null } })} token="t" />)
    expect(screen.getByText(/No campaigns yet/, { selector: '.empty-state' })).toBeInTheDocument()
    expect(screen.getAllByText(/^No results\./)).toHaveLength(2)
    expect(getCampaignQuizResults).not.toHaveBeenCalled()
  })

  it('reports loading and errors', () => {
    const { rerender } = render(<Overview loading token="t" />)
    expect(screen.getByRole('status')).toHaveTextContent('Loading campaign analytics')
    rerender(<Overview error="Server unavailable" token="t" />)
    expect(screen.getByRole('alert')).toHaveTextContent('Server unavailable')
  })
})
