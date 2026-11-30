import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Dashboard from './Dashboard.jsx'

vi.mock('./Overview.jsx', () => ({ default: () => <h1>Awareness overview</h1> }))
vi.mock('./Users.jsx', () => ({ default: () => <h1>Users destination</h1> }))
vi.mock('./Templates.jsx', () => ({ default: () => <h1>Templates destination</h1> }))
vi.mock('./Campaigns.jsx', () => ({ default: () => <h1>Campaigns destination</h1> }))
vi.mock('./Detection.jsx', () => ({ default: () => <h1>Detection destination</h1> }))
vi.mock('./SendingProfiles.jsx', () => ({ default: () => <h1>Sending profiles destination</h1> }))

afterEach(cleanup)

function openGuide() {
  render(<Dashboard admin={{ name: 'Test administrator' }} />)
  fireEvent.click(screen.getByRole('button', { name: 'Getting started' }))
}

describe('Getting started', () => {
  it('opens from the main navigation and explains the complete beginner workflow', () => {
    openGuide()
    expect(screen.getByRole('heading', { level: 1, name: 'Getting started' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Getting started' })).toHaveAttribute('aria-current', 'page')
    for (const name of ['What PhishGuard does', 'Run your first simulation', 'What recipients experience', 'Check a suspicious URL', 'Read your results', 'Common questions']) {
      expect(screen.getByRole('heading', { name })).toBeInTheDocument()
    }
    expect(screen.getByText(/Mailpit captures test emails locally/)).toBeInTheDocument()
    expect(screen.getByText(/localhost.*recipient/i)).toBeInTheDocument()
    expect(screen.getByText(/does not visit the website/)).toBeInTheDocument()
  })

  it.each([
    ['Open Users', 'Users destination'],
    ['Open Templates', 'Templates destination'],
    ['Open Sending profiles', 'Sending profiles destination'],
    ['Open Campaigns', 'Campaigns destination'],
    ['Open Detection', 'Detection destination'],
    ['Open Overview', 'Awareness overview'],
  ])('navigates with %s and lets the reader return to the guide', (button, heading) => {
    openGuide()
    fireEvent.click(screen.getByRole('button', { name: button }))
    expect(screen.getByRole('heading', { name: heading })).toBeInTheDocument()
    expect(screen.getByRole('main')).toHaveFocus()
    fireEvent.click(screen.getByRole('button', { name: 'Getting started' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Getting started' })).toBeInTheDocument()
  })
})
