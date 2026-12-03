// Every "page" below is a Dashboard page key. Opening a step only switches the
// visible page; it never sends email or changes a record.
export const PAGE_LABELS = {
  users: 'Users',
  templates: 'Templates',
  sendingProfiles: 'Sending profiles',
  campaigns: 'Campaigns',
  detection: 'Detection',
}

export const WORKFLOWS = [
  {
    id: 'admin', tab: 'Run a simulation', icon: 'campaigns',
    summary: 'Eight steps for administrators, from adding people to reviewing results. Steps 1–4 can be done in any order, except that approving needs users first.',
    actor: 'What you do',
    phases: [['Prepare', 4], ['Launch', 3], ['Learn', 1]],
    steps: [
      { icon: 'users', label: 'Add users', page: 'users',
        action: 'Enter each person’s name, email, department and role, then select Add user.',
        next: 'They appear in Available users, not yet approved for simulation email.',
        note: ['info', 'Adding someone does not approve or email them.'] },
      { icon: 'approve', label: 'Approve recipient emails', page: 'users',
        action: 'Select Approve email for each person authorised to take part.',
        next: 'Their status changes to Approved for simulation email.',
        note: ['safe', 'Approving sends nothing. Approved users supply the recipient addresses.'] },
      { icon: 'templates', label: 'Prepare a template', page: 'templates',
        action: 'Write the subject and message, put [INSERT CAMPAIGN TRACKING LINK] where the link belongs, then select Save template.',
        next: 'The template can be chosen when you create a campaign.',
        note: ['info', 'If the placeholder is missing, the link is added at the end of the message.'] },
      { icon: 'mail', label: 'Choose Mailpit or Gmail', page: 'sendingProfiles',
        action: 'Use Mailpit for local practice. For real email, create the Gmail profile with a Google app password, enable it and send a test.',
        next: 'An enabled Gmail profile becomes a delivery method for new campaigns.',
        note: ['caution', 'Mailpit captures test emails locally; Gmail sends real email. The Gmail address is the sender and must also be approved in Users.'] },
      { icon: 'campaigns', label: 'Create a campaign', page: 'campaigns',
        action: 'Enter a name, choose the template and delivery method, then select Create campaign.',
        next: 'The campaign is saved to the Campaign list.',
        note: ['safe', 'Creating a campaign does not send anything.'] },
      { icon: 'assign', label: 'Assign recipients', page: 'campaigns',
        action: 'Open Recipients & delivery, tick the users to include, then select Assign selected users.',
        next: 'Each recipient receives their own tracking link.',
        note: ['info', 'Unapproved users are listed as blocked in the delivery preview.'] },
      { icon: 'send', label: 'Preview and confirm', page: 'campaigns', sends: true,
        action: 'In Email delivery preview, check the sender and recipients, resolve any blocking reasons, type the confirmation phrase and send.',
        next: 'Emails are captured in Mailpit, or delivered through Gmail.',
        note: ['caution', 'This is the step that sends campaign email.'] },
      { icon: 'results', label: 'Review results', page: 'overview', button: 'View results',
        action: 'Return to this overview and select Refresh after recipients take part.',
        next: 'Clicks, training, quiz scores and coaching priorities update.',
        note: ['info', 'A missing quiz result is not a score of zero.'] },
    ],
  },
  {
    id: 'recipient', tab: 'What recipients see', icon: 'inbox',
    summary: 'What happens on the recipient’s side after you send. No administrator action is needed.',
    actor: 'What they do',
    steps: [
      { icon: 'inbox', label: 'Receive the email',
        action: 'The email built from your template arrives in their inbox, or in Mailpit for local tests.',
        next: 'It contains a tracking link unique to that recipient.' },
      { icon: 'link', label: 'Follow the tracking link',
        action: 'The recipient selects the link in the email.',
        next: 'PhishGuard records the click and opens the simulation page.' },
      { icon: 'simulation', label: 'Controlled simulation',
        action: 'A practice “Verify your account” page asks whether they would continue.',
        next: 'Selecting I would continue is recorded and opens the lesson.',
        note: ['safe', 'The page never asks for or accepts credentials.'] },
      { icon: 'training', label: 'Awareness lesson',
        action: 'They read “This was a simulation” and five checks to make before trusting a message.',
        next: 'The lesson ends with a link to the quiz.' },
      { icon: 'quiz', label: 'Five-question quiz',
        action: 'They answer five questions and submit.',
        next: 'Their score appears under Quiz results on this overview.' },
    ],
  },
  {
    id: 'detection', tab: 'Check a URL', icon: 'detection',
    summary: 'A separate tool for checking whether a link looks like phishing. Its Email tab inspects a whole email.',
    actor: 'What you do',
    steps: [
      { icon: 'paste', label: 'Paste a URL', page: 'detection',
        action: 'Paste the full link into URL to analyze. To check a whole email, use the Email tab instead.',
        next: 'Nothing is checked until you analyze it.',
        note: ['info', 'Email inspection lists warning signs and checks the email’s links. It is a partial implementation, not a trained email classifier.'] },
      { icon: 'detection', label: 'Analyze it', page: 'detection',
        action: 'Select Analyze URL.',
        next: 'The model reads the text of the URL.',
        note: ['safe', 'Analysis is offline. PhishGuard does not visit the website.'] },
      { icon: 'factors', label: 'Read the result', page: 'detection',
        action: 'Read the Model prediction and phishing probability, then the Top decision factors.',
        next: 'The factors show which parts of the URL pushed the prediction.',
        note: ['info', 'Predictions can be wrong; a legitimate result is not a guarantee.'] },
    ],
  },
]

const count = (n, word, plural = `${word}s`) => `${n} ${n === 1 ? word : plural}`

// Status for each "Run a simulation" step, read from saved records only.
// done is true or false where the record answers "has this happened?", and null
// where a step has no completion (choosing delivery, sending, reviewing).
// A source that failed to load gives no status rather than a guess.
export function adminProgress({ users, templates, profile, summary }) {
  const approved = users?.filter((user) => user.simulation_email_approved).length
  const fact = (value, done, text) => (value === undefined ? null : { done, text })
  return [
    fact(users, users?.length > 0, users && (users.length ? `${count(users.length, 'person', 'people')} added` : 'No users yet')),
    fact(users, approved > 0, users && `${approved} of ${users.length} approved`),
    fact(templates, templates?.length > 0, templates && (templates.length ? count(templates.length, 'template') : 'No templates yet')),
    fact(profile, null, profile?.enabled ? 'Mailpit or Gmail' : profile ? 'Mailpit; Gmail not enabled' : 'Mailpit only'),
    fact(summary, summary?.total_campaigns > 0, summary && (summary.total_campaigns ? count(summary.total_campaigns, 'campaign') : 'No campaigns yet')),
    fact(summary, summary?.total_recipients > 0, summary && (summary.total_recipients ? `${summary.total_recipients} assigned` : 'None assigned yet')),
    fact(summary, summary?.delivery?.accepted > 0, summary?.delivery && (summary.delivery.accepted ? `${summary.delivery.accepted} accepted by the mail server` : 'None accepted yet')),
    null,
  ]
}
