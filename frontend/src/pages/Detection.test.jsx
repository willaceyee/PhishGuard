import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import Detection from './Detection.jsx'
import { MAX_EMAIL_BYTES } from '../components/EmailInspection.jsx'
import { inspectEmail, predictUrl } from '../services/api.js'

vi.mock('../services/api.js', () => ({ inspectEmail: vi.fn(), predictUrl: vi.fn() }))

const RAW = 'From: a@example.test\nSubject: hello\n\nbody'

const inspection = (overrides = {}) => ({
  analysis_type: 'email_inspection',
  partial_implementation: true,
  email_model: { available: false, reason: 'No trained email model is installed. This inspection is not an email classifier.' },
  headers: {
    from: { display_name: 'Help desk', address: 'help@examp1e.test', domain: 'examp1e.test' },
    reply_to: ['reset@another.test'], return_path: 'bounce@mailer.test', sender: null,
    subject: '<script>alert("x")</script> Action required', date: 'Mon, 30 Nov 2026 09:12:00 +0800',
    message_id_domain: 'mailer.test', received_count: 0, received_timezone_offsets: [],
  },
  authentication: {
    summary: { spf: { status: 'claimed', results: ['pass'] }, dkim: { status: 'unknown', results: [] }, dmarc: { status: 'claimed', results: ['fail'] } },
    results: [], dkim_signatures: [], trusted_authserv_ids_configured: false, note: 'Parsed from the message as written.',
  },
  message: { has_plain_text: false, has_html: true, html_share_of_text: 1, urgency_phrases: ['act now'], attachments: [], attachment_count: 0, remote_images_not_loaded: 0 },
  indicators: [
    { code: 'reply_to_domain_mismatch', kind: 'indicator', text: 'Replies would go to another.test. This is also normal for mailing lists.' },
    { code: 'html_only', kind: 'information', text: 'The message has an HTML version only.' },
  ],
  url_model: { available: true, reason: null },
  links: {
    found: 1, analysed: 1, limit: 25, skipped: [{ reason: 'javascript', count: 1 }],
    results: [{ url: 'https://examp1e-login.test/verify', source: 'html_href', display_text: 'www.bank.example', prediction: 'phishing', phishing_probability: 0.81, threshold: 0.5 }],
  },
  unavailable: [{ code: 'no_received_headers', text: 'There are no Received headers.' }],
  parse_defects: [],
  ...overrides,
})

afterEach(() => { cleanup(); vi.resetAllMocks() })

const openEmailMode = () => {
  render(<Detection token="t" />)
  fireEvent.keyDown(screen.getByRole('tab', { name: 'URL' }), { key: 'ArrowRight' })
}

const inspect = async (raw = RAW) => {
  fireEvent.change(screen.getByLabelText('Raw email (headers and body)'), { target: { value: raw } })
  fireEvent.click(screen.getByRole('button', { name: 'Inspect email' }))
  await screen.findByText(/Partial implementation\./)
}

describe('Detection modes', () => {
  it('opens in URL mode and switches to Email mode with the keyboard', () => {
    openEmailMode()
    const emailTab = screen.getByRole('tab', { name: 'Email' })
    expect(emailTab).toHaveAttribute('aria-selected', 'true')
    expect(emailTab).toHaveFocus()
    expect(screen.getByRole('heading', { level: 1, name: 'Email inspection' })).toBeInTheDocument()
    expect(screen.getByText('Partial implementation')).toBeInTheDocument()
    expect(screen.getByRole('tabpanel', { name: 'Email' })).toBeVisible()
    expect(document.getElementById('detection-panel-url')).not.toBeVisible()
    fireEvent.keyDown(emailTab, { key: 'Home' })
    expect(screen.getByRole('heading', { level: 1, name: 'URL detection' })).toBeInTheDocument()
    expect(screen.getByLabelText('URL to analyze')).toBeVisible()
  })
})

describe('Email inspection', () => {
  it('keeps the email model, URL model, warning signs and unavailable evidence separate', async () => {
    inspectEmail.mockResolvedValue(inspection())
    openEmailMode()
    await inspect()
    expect(inspectEmail).toHaveBeenCalledWith('t', RAW)
    const summary = screen.getByRole('heading', { name: 'Inspection summary' }).closest('section')
    expect(within(summary).getByText('Not available')).toBeInTheDocument()
    expect(within(summary).getByText('1 link analysed · 1 predicted phishing')).toBeInTheDocument()
    expect(within(summary).getByText('1 indicator · 1 for information')).toBeInTheDocument()
    expect(summary).toHaveTextContent('not a trained email classifier')
    expect(screen.getByRole('heading', { name: 'Not checked or unavailable' }).closest('section')).toHaveTextContent('There are no Received headers.')
    const signs = screen.getByRole('heading', { name: 'Warning signs' }).closest('section')
    expect(signs).toHaveTextContent('not proof of phishing')
    expect(signs).not.toHaveTextContent('%')
    expect(screen.getByText('81% phishing probability')).toBeInTheDocument()
  })

  it('shows authentication lines as claims and missing results as unknown', async () => {
    inspectEmail.mockResolvedValue(inspection())
    openEmailMode()
    await inspect()
    const auth = screen.getByRole('heading', { name: 'Authentication results' }).closest('section')
    expect(within(auth).getAllByText('Claimed by the message')).toHaveLength(2)
    expect(within(auth).getByText('Unknown')).toBeInTheDocument()
    expect(auth).not.toHaveTextContent(/\bverified\b(?! )/)
    expect(auth).toHaveTextContent('A missing result means unknown, not failed.')
  })

  it('renders submitted content as plain text', async () => {
    inspectEmail.mockResolvedValue(inspection())
    openEmailMode()
    await inspect()
    expect(screen.getByText('<script>alert("x")</script> Action required')).toBeInTheDocument()
    expect(document.querySelector('.email-results script')).toBeNull()
  })

  it('loads URL factors only when the user asks for them', async () => {
    inspectEmail.mockResolvedValue(inspection())
    predictUrl.mockResolvedValue({ top_factors: [{ feature: 'suspicious_keyword_count', label: 'Suspicious keywords', value: 2, direction: 'increases risk' }] })
    openEmailMode()
    await inspect()
    expect(predictUrl).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Explain this link' }))
    expect(await screen.findByText('Top URL factors (SHAP)')).toBeInTheDocument()
    expect(predictUrl).toHaveBeenCalledWith('t', 'https://examp1e-login.test/verify')
    expect(screen.getByText('Suspicious keywords').closest('li')).toHaveTextContent('(2): increases risk')
  })

  it('explains when the URL model is unavailable', async () => {
    const links = { ...inspection().links, analysed: 0, results: [{ url: 'https://examp1e-login.test/verify', source: 'html_href', display_text: null }] }
    inspectEmail.mockResolvedValue(inspection({ url_model: { available: false, reason: 'The URL detection model is not available on this server.' }, links }))
    openEmailMode()
    await inspect()
    expect(screen.getByText('Not available. Links were listed but not analysed.')).toBeInTheDocument()
    expect(screen.getByText('URL model unavailable')).toBeInTheDocument()
    expect(screen.queryByText(/phishing probability/)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Explain this link' })).not.toBeInTheDocument()
  })

  it('refuses an email over the size limit without calling the API', () => {
    openEmailMode()
    fireEvent.change(screen.getByLabelText('Raw email (headers and body)'), { target: { value: 'x'.repeat(MAX_EMAIL_BYTES + 1) } })
    fireEvent.click(screen.getByRole('button', { name: 'Inspect email' }))
    expect(screen.getByRole('alert')).toHaveTextContent('larger than 1,000 KB')
    expect(inspectEmail).not.toHaveBeenCalled()
  })

  it('reads an .eml file in the browser and waits for the user to inspect it', async () => {
    openEmailMode()
    const file = new File([RAW], 'message.eml', { type: 'message/rfc822' })
    fireEvent.change(document.getElementById('email-file'), { target: { files: [file] } })
    await waitFor(() => expect(screen.getByLabelText('Raw email (headers and body)')).toHaveValue(RAW))
    expect(inspectEmail).not.toHaveBeenCalled()
  })

  it('shows API errors', async () => {
    inspectEmail.mockRejectedValue(new Error('This does not look like a raw email with headers'))
    openEmailMode()
    fireEvent.change(screen.getByLabelText('Raw email (headers and body)'), { target: { value: 'hello' } })
    fireEvent.click(screen.getByRole('button', { name: 'Inspect email' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('does not look like a raw email')
    expect(predictUrl).not.toHaveBeenCalled()
  })
})
