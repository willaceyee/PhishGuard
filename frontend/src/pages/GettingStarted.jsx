const simulationSteps = [
  {
    title: 'Add and approve your recipients', page: 'users', button: 'Open Users',
    instruction: 'In Users, enter a name, email address, department and role. Add the user, then choose Approve email for each person authorized to receive the exercise.',
    result: 'The user appears in Available users with an approved email status. Adding a user alone does not approve their email.',
  },
  {
    title: 'Prepare the email template', page: 'templates', button: 'Open Templates',
    instruction: 'In Templates, enter a template name, subject, category and message body. Put [INSERT CAMPAIGN TRACKING LINK] where the exercise link should appear; PhishGuard replaces it for each recipient. Campaign delivery adds the link at the end if the placeholder is absent. Review the content, then choose Save template.',
    result: 'Your saved template is available to select when you create a campaign.',
  },
  {
    title: 'Choose how to deliver the email', page: 'sendingProfiles', button: 'Open Sending profiles',
    instruction: 'Start with Mailpit for a local practice run. For Gmail delivery, first add and approve your sender address in Users too. Open Sending profiles, configure your sender account with a Google App Password and enable the profile. Select a Test send to recipient and Test email template, then choose Send test.',
    result: 'Mailpit captures test emails locally; they do not arrive in a real Gmail inbox. Gmail delivers real email. The Gmail address in the profile is the sender; approved Users are the recipients.',
  },
  {
    title: 'Create a campaign and assign users',
    instruction: 'In Campaigns, enter a campaign name, choose your template and delivery method, and select Create campaign. Open Recipients & delivery, select the intended users and choose Assign selected users.',
    result: 'Each assigned recipient has a unique tracking link. Creating a campaign or changing its status does not send the email.',
  },
  {
    title: 'Review, confirm and send', page: 'campaigns', button: 'Open Campaigns',
    instruction: 'Read Email delivery preview. Check the sender, subject, approved recipients and blocked recipients. Resolve every blocking reason, then type the exact confirmation phrase displayed and choose the send button.',
    result: 'For Mailpit, open http://127.0.0.1:8025 on the computer running Mailpit to see the captured messages. For Gmail, check the approved recipient inbox. The preview shows the applicable sending limits.',
  },
]

export default function GettingStarted({ onNavigate }) {
  return <section className="workspace-page getting-started-page">
    <div className="page-heading"><div><h1>Getting started</h1><p>A practical guide to your first PhishGuard exercise.</p></div><span className="count-pill">Beginner guide</span></div>
    <div className="guide-layout">
      <nav className="guide-contents" aria-label="Guide contents">
        <strong>In this guide</strong>
        <a href="#guide-about">What PhishGuard does</a>
        <a href="#guide-simulation">Your first simulation</a>
        <a href="#guide-recipient">The recipient experience</a>
        <a href="#guide-detection">Check a URL</a>
        <a href="#guide-results">Read your results</a>
        <a href="#guide-questions">Common questions</a>
      </nav>
      <div className="guide-body">
        <section className="guide-section" id="guide-about" aria-labelledby="guide-about-heading">
          <h2 id="guide-about-heading">What PhishGuard does</h2>
          <p>Phishing is a message that tries to trick someone into trusting a harmful link or sharing information. PhishGuard lets administrators run authorized practice exercises, teach recipients how to spot warning signs and review what happened.</p>
          <p>A <strong>template</strong> is the email content. A <strong>sending profile</strong> is the account that sends it. A <strong>campaign</strong> connects the template, delivery method and recipients for one exercise.</p>
          <aside className="guide-note"><strong>Start locally</strong><p>Use Mailpit and test users for your first practice run. Only include people authorized to take part. Reading this guide or opening a section does not send an email.</p></aside>
        </section>
        <section className="guide-section" id="guide-simulation" aria-labelledby="guide-simulation-heading">
          <h2 id="guide-simulation-heading">Run your first simulation</h2>
          <p>Follow these steps in order. You can return here from Getting started in the main navigation at any time.</p>
          <ol className="guide-steps">{simulationSteps.map((step) => <li key={step.title}>
            <h3>{step.title}</h3><p>{step.instruction}</p>
            <p className="guide-outcome"><strong>What to expect:</strong> {step.result}</p>
            {step.page && <button type="button" className="secondary-button compact" onClick={() => onNavigate(step.page)}>{step.button}</button>}
          </li>)}</ol>
        </section>
        <section className="guide-section" id="guide-recipient" aria-labelledby="guide-recipient-heading">
          <h2 id="guide-recipient-heading">What recipients experience</h2>
          <ol className="guide-recipient-flow">
            <li><strong>Receive the email.</strong> The selected template contains the recipient’s unique tracking link.</li>
            <li><strong>Follow the link.</strong> PhishGuard records the click and opens a controlled simulation page. A simulated submission records an interaction without collecting a real password.</li>
            <li><strong>Read the awareness lesson.</strong> The participant learns which warning signs to look for.</li>
            <li><strong>Complete the five-question quiz.</strong> The recorded result helps the administrator identify topics that need more practice.</li>
          </ol>
          <aside className="guide-note"><strong>Links must be reachable</strong><p>A localhost or 127.0.0.1 link points to the recipient’s own computer. It works for practice on your computer, but other recipients need a reachable deployment address. Ask your system administrator to configure the public HTTPS address before using Gmail campaigns.</p></aside>
        </section>
        <section className="guide-section" id="guide-detection" aria-labelledby="guide-detection-heading">
          <h2 id="guide-detection-heading">Check a suspicious URL</h2>
          <p>Open Detection, paste the complete link into URL to analyze and choose Analyze URL. This is separate from running a campaign: it checks the text of a link and does not visit the website or send an email.</p>
          <dl className="guide-definitions">
            <div><dt>Model prediction</dt><dd>The model’s classification of the URL as phishing or legitimate. It can make mistakes; a legitimate result is not a guarantee that a website is safe.</dd></div>
            <div><dt>Phishing probability</dt><dd>The model’s estimated likelihood of phishing. The displayed threshold is the point used to choose a classification.</dd></div>
            <div><dt>Top decision factors</dt><dd>SHAP explanations show which properties of the URL pushed the model toward or away from a phishing prediction. They explain the prediction, rather than proving what a website does.</dd></div>
          </dl>
          <button type="button" className="secondary-button compact" onClick={() => onNavigate('detection')}>Open Detection</button>
        </section>
        <section className="guide-section" id="guide-results" aria-labelledby="guide-results-heading">
          <h2 id="guide-results-heading">Read your results</h2>
          <p>Open Overview after participants interact with the campaign. Refresh the dashboard to load their latest recorded activity.</p>
          <dl className="guide-definitions">
            <div><dt>Assigned and clicked</dt><dd>Assigned counts recipient assignments; clicked shows recorded tracking-link clicks. Assignment does not mean an email was delivered, and a click does not mean a real account was compromised.</dd></div>
            <div><dt>Training and quiz results</dt><dd>Review lesson completion and quiz scores. A missing result means no result has been recorded; it is different from a score of zero.</dd></div>
            <div><dt>Coaching priorities</dt><dd>The risk score combines recorded simulation activity, training completion and quiz performance to help prioritize follow-up learning. It is not the URL model’s phishing probability.</dd></div>
          </dl>
          <button type="button" className="secondary-button compact" onClick={() => onNavigate('overview')}>Open Overview</button>
        </section>
        <section className="guide-section" id="guide-questions" aria-labelledby="guide-questions-heading">
          <h2 id="guide-questions-heading">Common questions</h2>
          <details><summary>Why is the send button disabled?</summary><p>Read Blocking reasons in Email delivery preview. A recipient may need approval, delivery may be disabled, the Gmail profile may not be ready, a sending limit may have been reached, or the exact confirmation phrase may be missing. Resolve the listed issue and review the preview again.</p></details>
          <details><summary>Why is Mailpit empty or unavailable?</summary><p>Make sure Mailpit is running and the campaign used Mailpit delivery. Open its inbox on port 8025; port 1025 receives email from the backend and is not a web page. Your system administrator must enable local delivery and configure the backend to use the running Mailpit service. Sending through Gmail does not add a message to Mailpit.</p></details>
          <details><summary>Why is Gmail missing from the delivery choices?</summary><p>Open Sending profiles and check that the profile is enabled and has configured credentials. If credentials are unavailable, ask the system administrator to check the credential-storage configuration, then replace the App Password through the profile form if needed.</p></details>
          <details><summary>Does approving an email send anything?</summary><p>No. Approval permits an address to receive authorized simulation messages. You still need to assign the user to a campaign, review delivery and confirm sending. A test email in Sending profiles is a separate send action.</p></details>
        </section>
      </div>
    </div>
  </section>
}
