# PhishGuard presentation and demonstration guide

Checked against branch `feature/immediate-awareness-flow` (commit `5267530`) on 6 December 2026. Every step
below matches the code in this checkout. Expected results describe what the code does; they are not recorded
outcomes.

All demonstration records are **synthetic**. Label them "Demo" and use `example.test` addresses (except your
own approved Gmail test address). They are not participant-study evidence, and a quiz result does not show
that awareness improved.

---

## 0. What is available in this checkout

| Feature | Status |
|---|---|
| Administrator sign-in with rate limiting (5 failures per email, 20 per computer, 15 minutes) | Available |
| Overview: summary cards, risk distribution, campaign outcomes, coaching priorities, "How PhishGuard works" guide | Available |
| Users: add, approve or revoke simulation email | Available |
| Templates: name, subject, category, plain-text body, edit, delete | Available. **No images, attachments or HTML.** No separate preview: the library card shows the saved text |
| Tracking-link placeholder `[INSERT CAMPAIGN TRACKING LINK]` | Available. Without it, the link is added at the end of the message |
| Sending profile: one Gmail account, encrypted App Password, test email, enable or disable | Available. Enabled, tested successfully on 6 December |
| Campaigns: create, assign recipients, delivery preview, safety checks, typed confirmation, send | Available (Mailpit or Gmail) |
| Choosing the recipient flow when creating a campaign | **Not available.** New campaigns always use the immediate awareness page; existing campaigns "wall" and "Test" are legacy |
| Recipient pages: awareness page, lesson, five-question quiz, result | Available |
| URL detection: prediction, probability, threshold, SHAP factors | Available (model file present) |
| Email inspection: sender details, authentication lines, warning signs, link checks, "Explain this link" | Available as a **partial implementation**. **No trained email model exists** |
| Safe `.eml` example file in the repository | **Not available.** Use the synthetic email in section 9J |
| Participant-only public port (5001) and Cloudflare quick tunnel | Available. The admin port (5000) stays on this computer |

The commands below use the presentation PC's paths. On another computer, follow
[laptop_handoff.md](laptop_handoff.md), which uses that computer's own paths.

---

## 1. Terms used in this guide

- **Backend**: the Python server that stores data and sends email. Port 5000 is the admin side (this computer
  only); port 5001 serves only recipient pages.
- **Frontend**: the dashboard you click through, served by Vite at `http://localhost:5173`.
- **Mailpit**: a local fake mailbox. Emails sent to it never leave this computer. Its inbox is at
  `http://localhost:8025`.
- **Cloudflare quick tunnel**: gives port 5001 a temporary public `https://….trycloudflare.com` address, so a
  link in a Gmail message can be opened from any device. The address changes every time the tunnel starts.
- **`PUBLIC_BASE_URL`**: the address PhishGuard puts in front of every tracking link in an email.
- **`MAIL_DELIVERY_ENABLED`**: `1` allows sending, `0` blocks all sending.
- **SMTP acceptance**: the mail server accepted the message. It does **not** prove that the message reached
  an inbox.

---

## 2. Startup (follow in this order)

You will use **four terminals**. In VS Code, open each with **Terminal → New Terminal**, and rename them by
right-clicking the tab, so you can tell them apart.

### Step 0: Check for duplicate servers first

In any terminal:

```powershell
Get-NetTCPConnection -State Listen -LocalPort 5000,5001,5173,8025,1025 -ErrorAction SilentlyContinue | Select-Object LocalPort, OwningProcess; Get-Process cloudflared -ErrorAction SilentlyContinue
```

- Ports **5000/5001** are listed: a backend is already running. Stop it with **Ctrl+C** in its own terminal
  before starting it again (step 3). Don't start a second one.
- Port **5173** is listed: the frontend is already running. Skip step 4 if it works.
- Port **8025/1025** is listed: Mailpit is running. Skip step 1.
- A `cloudflared` process is listed: a tunnel is running. Use its address or stop it first.

### Step 1: Mailpit (terminal "Mailpit", keep open)

```powershell
& "C:\Users\willa\AppData\Local\Microsoft\WinGet\Packages\axllent.mailpit_Microsoft.Winget.Source_8wekyb3d8bbwe\mailpit.exe" --listen 127.0.0.1:8025 --smtp 127.0.0.1:1025
```

**Success** looks like lines mentioning `127.0.0.1:1025` (SMTP) and `http://127.0.0.1:8025` (web UI). Open
`http://localhost:8025` to see the empty inbox.

### Step 2: Cloudflare tunnel (terminal "Tunnel", keep open; skip for the Mailpit-only fallback)

The tunnel points at the **participant-only port 5001**, never at 5000:

```powershell
& "C:\Program Files (x86)\cloudflared\cloudflared.exe" tunnel --no-autoupdate --url http://127.0.0.1:5001
```

**Success**: a box saying a quick tunnel was created, with an address like
`https://some-random-words.trycloudflare.com`. **Copy that address.** It may show errors like "502" until the
backend is running; that's expected.

### Step 3: Backend (terminal "Backend", keep open)

This loads your Gmail encryption key from your Windows user settings without printing it. It uses the stored
signing keys and your real SQLite database. Replace the address with the one from step 2:

```powershell
cd C:\Users\willa\Documents\PhishGuard\backend; $env:DATABASE_URL = "sqlite:///phishguard.db"; $env:SENDING_PROFILE_ENCRYPTION_KEY = [Environment]::GetEnvironmentVariable("SENDING_PROFILE_ENCRYPTION_KEY", "User"); Remove-Item Env:SECRET_KEY, Env:JWT_SECRET_KEY -ErrorAction SilentlyContinue; $env:PUBLIC_BASE_URL = "https://PASTE-TUNNEL-ADDRESS.trycloudflare.com"; $env:MAIL_DELIVERY_ENABLED = "1"; .\venv\Scripts\python.exe serve.py
```

For the **Mailpit-only fallback** (no internet), use `$env:PUBLIC_BASE_URL = "http://localhost:5000"` instead.
Keep `MAIL_DELIVERY_ENABLED = "1"`.

**Success** looks like:

```
SECRET_KEY: from secrets.env
JWT_SECRET_KEY: from secrets.env
Admin and API (this computer only): http://127.0.0.1:5000
Recipient pages only (tunnel target): http://127.0.0.1:5001
PUBLIC_BASE_URL=https://….trycloudflare.com  MAIL_DELIVERY_ENABLED=True
```

If the tunnel restarts, its address changes. Stop the backend (Ctrl+C) and run this command again with the
new address; links in emails already sent will stop working.

### Step 4: Frontend (terminal "Frontend", keep open)

The fixed port means it fails clearly instead of silently moving to 5174:

```powershell
cd C:\Users\willa\Documents\PhishGuard\frontend; npm run dev -- --port 5173 --strictPort
```

**Success**: `Local: http://localhost:5173/`. If it says the port is in use, the frontend is already running
(see step 0).

### Step 5: Pre-flight checks (any spare terminal)

```powershell
Invoke-WebRequest http://127.0.0.1:5000/api/auth/me -UseBasicParsing -SkipHttpErrorCheck | Select-Object StatusCode
```

Expected `401`: the backend is up and requires sign-in. (`-SkipHttpErrorCheck` needs PowerShell 7; in Windows
PowerShell 5.1 the 401 appears as an error message, which also confirms it.)

In a browser, open `https://YOUR-TUNNEL.trycloudflare.com/`. Expected: plain text **"Not found"**. That proves the
public address does not serve the admin side.

### What to open

- **Administrator dashboard:** `http://localhost:5173`
- **Mailpit inbox:** `http://localhost:8025`

### Stopping everything safely

Press **Ctrl+C** in each terminal, in this order:

1. **Tunnel** (ends public access immediately);
2. **Backend**;
3. **Mailpit**;
4. **Frontend**.

Then check with the step 0 command that nothing is listening.

Stopping doesn't change the database, the stored secrets, your Gmail key or the saved App Password. Mailpit
keeps no messages after it stops (it stores them in memory by default).

---

## 3. Prepare beforehand (checklist)

- [ ] All four terminals started and pre-flight checks passed (section 2).
- [ ] Signed in at `http://localhost:5173` (5 wrong passwords block that email for 15 minutes; see
      troubleshooting).
- [ ] Demo template created with the link placeholder (workflow C), named "Demo – Account review".
- [ ] Demo user created and approved: name "Demo – Synthetic Person", email `demo.person@example.test`
      (workflow B). Mailpit only; Gmail would bounce it.
- [ ] Your own Gmail test address is an approved user (it already is, if it's one of your 4 approved users).
- [ ] Synthetic email text ready to paste (section 9J).
- [ ] Demonstration URLs ready (workflow I).
- [ ] Browser zoom set for the room, and private tabs closed. Don't show Mailpit messages or Gmail inboxes
      with real content.
- [ ] Phone ready, if you'll open the Gmail message there.

Don't screenshot or show: terminal environment variables, `backend/instance/`, the `.env` file, or the full
recipient list with real addresses.

---

## 4. Recommended running order (about 12–15 minutes)

| Time | Stage | Workflow |
|---|---|---|
| 0:00–1:30 | Problem and approach, sign-in, homepage | A |
| 1:30–3:00 | How PhishGuard works guide, metric scopes | A |
| 3:00–4:00 | Add and approve a demo user | B |
| 4:00–5:00 | Template with tracking placeholder | C |
| 5:00–6:00 | Sending profile (no secrets) | D |
| 6:00–8:00 | Mailpit campaign end to end | E |
| 8:00–10:00 | Recipient experience from the Mailpit message | G |
| 10:00–11:30 | Gmail campaign to your own address (optional; skip if anything is unstable) | F |
| 11:30–13:00 | Dashboard results and limitations | H |
| 13:00–14:00 | URL detection | I |
| 14:00–15:00 | Email inspection and closing | J |

---

## 5. Workflow A: Sign-in and homepage

**Click/enter:** open `http://localhost:5173` → enter your administrator email and password → **Sign in**.

**Appears next:** the **Overview** page. It has the summary cards **Campaigns**, **Emails accepted**,
**Clicked**, **Training completed** and **Average quiz**; then **Risk distribution**, **Campaign outcomes**
(with a campaign selector) and **Coaching priorities**; then **How PhishGuard works**.

**Explain the scope and denominator** (shown under each card and panel):

- **Emails accepted**: assignments the mail server accepted, out of all assignments (a person in two
  campaigns counts twice).
- **Clicked / Training completed**: out of *accepted* assignments only, counting activity at or after
  acceptance. Activity before acceptance, or without any accepted email, is listed separately, never in the rate.
- **Training completed** means **quiz submitted**. There is no separate lesson-completion record.
- **Average quiz**: the mean of each person's latest stored score, out of quiz responses only.
- **Campaign outcomes**: scope "Selected campaign", with the flow label "Immediate awareness page" or
  "Legacy practice page".
- **Coaching priorities**: all campaigns, highest risk score first. Each card shows clicks, continuation
  (legacy only), training and quiz facts.
- **How PhishGuard works**: tabs **Run a simulation**, **What recipients see** and **Check a URL**, with
  step-by-step pages.

**Audience takeaway:** every number states what it counts and out of what.

**Say aloud:**
> "Each card says what it counts and its denominator. Clicks and training are measured only against emails
> the mail server accepted, so a message that never went out can't lower or raise a rate."

---

## 6. Workflow B: Users

**Click:** **Users** in the top navigation.

**Enter** in **Add a user**: Full name `Demo – Synthetic Person`; Email `demo.person@example.test`;
Department `Demo`; Role `Employee`. Then click **Add user**.

**Appears next:** the user appears in **Available users** labelled **Email approval required**. Click
**Approve email**, and the label changes to **Approved for simulation email**.

**Takeaway:** approval is permission, not action. Nothing is sent when you approve. Sending needs a campaign,
a preview, safety checks and a typed confirmation.

**Say aloud:**
> "Approving someone only allows them to be included later. No email leaves PhishGuard until an administrator
> passes every check and types a confirmation."

---

## 7. Workflow C: Templates

**Click:** **Templates**.

**Enter** in **New template**:
- Template name `Demo – Account review`;
- Email subject `Please review your account settings`;
- Category `Credential`;
- Message body:

```
Hello,

We noticed a change to your account settings. Please review it here:
[INSERT CAMPAIGN TRACKING LINK]

Thank you,
IT Service Desk (demonstration)
```

Click **Save template**.

**Appears next:** the template in the **Template library** with its category tag, subject and body. To edit,
click **Edit**, change the text, then **Update template**.

**What to point out:**
- `[INSERT CAMPAIGN TRACKING LINK]` is replaced with each recipient's unique link when sending. Without it,
  the link is added at the end under "Continue the authorized exercise:".
- Every sent message gets a `[SECURITY SIMULATION]` subject prefix, an "AUTHORIZED SECURITY-AWARENESS
  SIMULATION" banner, a footer and an `X-PhishGuard-Simulation` header.
- **No media:** templates are plain text only. There is no separate preview button; the full message appears
  in Mailpit after sending.

**Say aloud:**
> "Templates are plain text on purpose. Each email is clearly labelled as a simulation, and the placeholder
> becomes a unique link per person."

---

## 8. Workflow D: Sending profiles

**Click:** **Sending profiles**.

**Show:** the profile's name, display name, Gmail address and **Enabled** status. The **Google app password**
field is always empty and only replaces the stored password if you type a new one. Never type into it during
the demo. Under **Test and status**, show "Last test: Succeeded".

**Explain:**
- **Sender** (`From`): the one Gmail account in the profile. **Recipients** (`To`): approved users in a
  campaign. They are different things. For the test to work, the sender must also exist as an approved user.
- **Readiness** for Gmail campaigns: the profile must be **Enabled** and its **last test must have
  succeeded**.
- **Test email** (optional, sends a **real** email): choose **Test send to** = your own approved address,
  **Test email template** = the demo template, then **Send test**. The link in a test email is a dummy
  localhost address, not a tracking link. A failed test marks the profile not ready until a test succeeds.

**Say aloud:**
> "The Gmail App Password is encrypted at rest and never shown again. A Gmail campaign is allowed only after a
> successful test, and only to approved recipients."

---

## 9. Workflow E: Local Mailpit campaign

**Click:** **Campaigns**.

**Enter** in **New campaign**: Campaign name `Demo – Mailpit walkthrough`; Email template
`Demo – Account review`; Delivery method `Mailpit — local test delivery`. Click **Create campaign**.

**Then:**
1. In **Campaign list**, click **Recipients & delivery** for that campaign.
2. Under **Select users**, tick **only** `Demo – Synthetic Person`, then **Assign selected users**.
3. **Tracking links** shows the unique link. Don't open it here: "Opening a tracking link yourself records a
   click for that person."
4. **Email delivery preview** shows "Mailpit — local test delivery", **Approved recipients (1)**,
   **Blocked recipients (0)**, and **Before sending** ("No blocking issues…" if everything is in order).
5. In **Confirm delivery**, type exactly `SEND 1 AUTHORIZED EMAIL`, then click **Send to local Mailpit**.

**Appears next:** "1 authorized simulation emails delivered to the local Mailpit inbox." In
`http://localhost:8025` the message appears with the `[SECURITY SIMULATION]` subject.

**Say aloud:**
> "The typed phrase includes the number of emails, so the administrator confirms exactly how many will go
> out. Mailpit catches the message locally, and nothing leaves this computer."

---

## 10. Workflow F: Gmail campaign (to your own address only)

**Before:** the tunnel and the backend must be running with the tunnel address (section 2). In a browser,
`https://YOUR-TUNNEL.trycloudflare.com/` must show "Not found".

**Enter:** Campaign name `Demo – Gmail to presenter`; template `Demo – Account review`; Delivery method
`Gmail — <profile name> (<sender>)`. A **Real email delivery** warning appears. Click **Create campaign**.

**Then:** **Recipients & delivery** → tick **only your own approved address** → **Assign selected users**.

**The preview shows:**
- "Gmail — real external delivery";
- **Campaign limit** 10 recipients, **Hourly limit** 20 emails, **Sent in the past hour**, and **Gmail
  profile** "Ready".

**Every blocker that can appear under "Before sending":**

| Blocker | Cause | Fix |
|---|---|---|
| Delivery disabled | Backend started with `MAIL_DELIVERY_ENABLED=0` | Restart the backend with `1` |
| Gmail profile not ready | Profile disabled or last test failed | Enable it, then send a successful test |
| Unsafe public URL | `PUBLIC_BASE_URL` isn't a public `https` address | Restart the backend with the tunnel address |
| Blocked recipients | A recipient isn't approved or has an invalid address | Approve them or remove them from the campaign |
| Campaign limit exceeded | More than 10 Gmail recipients pending | Use fewer recipients |
| Hourly limit exceeded | More than 20 Gmail emails in the last hour | Wait |

**You** type `SEND 1 REAL EMAIL` and click **Send real Gmail emails**. Nothing is sent before that click.

**Say aloud:**
> "Gmail delivery is real, so the checks are stricter: a tested profile, a public HTTPS address, approved
> recipients, a cap of 10 per campaign and 20 per hour, and a typed confirmation."

---

## 11. Workflow G: Recipient experience

**Click:** in Mailpit (or Gmail), open the message, then click its link.

**Appears next:**
1. The **awareness page**: "You opened a link in a practice phishing email." It explains what a real attack
   might do and gives quick checks (Sender, Link, Request, Verify). It never asks for a password.
2. Click **Continue to the lesson and quiz**: the lesson page, then **Take the awareness quiz**.
3. Answer all 5 questions, then **Submit quiz**: a result page with the score and key lessons.

**Events recorded, each separately:**

| When | Event |
|---|---|
| The link is requested | `link_clicked` |
| The awareness page is sent | `landing_viewed` |
| The lesson page is sent | `training_viewed` |
| The quiz is submitted | `quiz_completed`, and training is marked complete |

These record server requests. They don't prove the page appeared on screen, that a person read it, or that a
person (rather than a mail scanner) clicked.

**Legacy flow (only if asked):** campaigns "wall" and "Test" use the older practice page with a continue
button. It records `form_submitted`. New campaigns don't have that step.

**Say aloud:**
> "The recipient learns immediately; there's no fake sign-in page. Each step is recorded separately, and
> training counts as complete only when the quiz is submitted."

---

## 12. Workflow H: Dashboard results

**Click:** **Overview**, then reload the page. In **Campaign outcomes**, choose the demo campaign.

**Expected:**
- The campaign shows its flow label.
- "Continued on the practice page" reads **Not applicable** for awareness campaigns, not 0%.
- The notes explain acceptance versus inbox delivery, and that a recorded click or quiz can come from
  automated tools.

**Explain:**
- **SMTP acceptance ≠ inbox delivery.** "Accepted by the mail server" means Gmail or Mailpit took the message;
  spam filtering or bounces can still happen afterwards.
- **Excluded activity.** Clicks before acceptance, or without an accepted email, appear in "Not counted in
  the rates" and are never inside a rate.
- **Risk scores.** The weights are unchanged. Awareness-flow scores have no submission component (maximum
  55, so they can't reach High). Scores from different flows aren't directly comparable, and the panel says
  how many people have awareness-only or mixed scores.

**Say aloud:**
> "The dashboard reports what was recorded and says what it can't prove. With only synthetic records, these
> numbers demonstrate the system, not anyone's awareness."

---

## 13. Workflow I: URL detection

**Click:** **Detection** → tab **URL**.

**Enter** (clearly fictional; `.test` domains can't exist on the internet):
- `http://secure-login.account-verify.example.test/update?session=demo` → **Analyze URL**;
- then for contrast `https://www.example.com/`.

**Appears next:** **Model prediction** with a **Phishing probability** bar against the decision threshold, a
confidence line, and **Top decision factors** (SHAP contributions, largest first). Read the actual values on
screen; they aren't predicted here.

**Explain:**
- **Prediction**: which side of the threshold the probability falls on.
- **Probability**: the model's estimate, not a certainty.
- **SHAP factors**: which URL features pushed the score toward phishing or away from it.
- The destination is **never visited**; only the URL text is analysed.
- The model is a Random Forest trained on URLs. It can be wrong, so treat the result as decision support.

**Say aloud:**
> "The model reads only the text of the URL. It never opens the site. SHAP shows why it leaned the way it
> did, which helps a person decide, but it can be wrong."

---

## 14. Workflow J: Email inspection

**Click:** **Detection** → tab **Email**. Point out the **Partial implementation** pill.

**Paste** this synthetic email into **Raw email (headers and body)**, then click **Inspect email**:

```
From: "IT Service Desk (demo)" <it-support@account-verify.example.test>
Reply-To: helpdesk-demo@other-domain.example.test
To: demo.person@example.test
Subject: Urgent: verify your account today
Date: Sat, 05 Dec 2026 10:00:00 +0000
Message-ID: <demo-001@account-verify.example.test>
Authentication-Results: mx.example.test; spf=fail smtp.mailfrom=account-verify.example.test; dkim=none; dmarc=fail
Content-Type: text/plain; charset=utf-8

This is a SYNTHETIC demonstration email.

Your account will be suspended within 24 hours unless you verify your password:
http://secure-login.account-verify.example.test/update?session=demo

IT Service Desk
```

**Appears next:**
- The note: "Partial implementation. This is an email inspection, not a trained email classifier. There is
  no overall email score."
- **Email model: Not available** ("No trained email model is installed").
- **Sender details** ("As written in the message. Not verified.").
- **Authentication results**: the SPF/DKIM/DMARC lines found, as claims made inside the message.
- **Warning signs** (rule-based, "a reason to look closer, not proof").
- **Links found**, each with a URL-model probability; click **Explain this link** for its SHAP factors.
- **Not checked or unavailable**.

Nothing is visited, opened or saved.

**Say aloud:**
> "This is an inspection, not an email classifier: there's no trained email model and no overall score. It
> lists claims and warning signs, and reuses the URL model for the links."

---

## 15. Fallback: Mailpit-only demonstration

Use it if the internet, Gmail or the tunnel fails. Skip step 2 and start the backend with
`PUBLIC_BASE_URL=http://localhost:5000` and `MAIL_DELIVERY_ENABLED=1`.

| Works offline | Doesn't work offline |
|---|---|
| Sign-in, Overview, Users, Templates | Gmail campaign (workflow F) |
| Mailpit campaign and inbox (E) | Profile test email (D) |
| Recipient pages from the Mailpit link on this computer (G) | Opening links on a phone or another device |
| Dashboard results (H) | The public tunnel address |
| URL detection and email inspection (I, J) | |

In workflow D, show the profile page without sending a test. Say that Gmail delivery exists but is skipped
because the connection is unavailable.

---

## 16. Troubleshooting

| Problem | What you see | What to do |
|---|---|---|
| Wrong password | "Invalid email or password" | Retype carefully: the 6th failure blocks that email for 15 minutes |
| Sign-in blocked | "Too many sign-in attempts. Try again later." | Wait, or in a spare terminal: `cd C:\Users\willa\Documents\PhishGuard\backend; $env:DATABASE_URL = "sqlite:///phishguard.db"; .\venv\Scripts\python.exe serve.py --clear-login-limits --email "YOUR-ADMIN-EMAIL"` |
| Sign-in unavailable | "Sign-in is temporarily unavailable" (503) | The database was busy; wait 5 seconds and retry |
| Backend won't start: "not supported" | `DATABASE_URL` missing or not SQLite | Use the full step 3 command |
| Backend won't start: "No usable SECRET_KEY" | `instance\secrets.env` missing | Don't create new keys during the demo; use the fallback plan and investigate later |
| Port in use (5000/5001/5173/8025) | "Address already in use" / "Port 5173 is in use" | Run step 0; stop the old process with Ctrl+C in its own terminal |
| "Delivery disabled" | Blocker in the preview | Restart the backend with `MAIL_DELIVERY_ENABLED = "1"` |
| "Unsafe public URL" (Gmail) | Blocker in the preview | Restart the backend with the current `https://….trycloudflare.com` address |
| Expired tunnel address | Link shows a Cloudflare error (for example 530) | Restart the tunnel, copy the new address, restart the backend with it, and send a **new** campaign |
| "No undelivered allowlisted recipients" | Send refused | Everyone assigned was already sent to; create a new campaign or assign another approved user |
| Typed phrase rejected | Button stays locked | Type it exactly as shown, including the number and `EMAIL`/`EMAILS` |
| Mailpit message missing | Empty inbox | Check the Mailpit terminal is running, and the campaign uses Mailpit, not Gmail |
| URL model missing | Detection says the model is unavailable | `ml_model/artifacts/phishguard_url_model.joblib` is missing; skip workflow I and show workflow J (link checks then also say "URL model unavailable") |

---

## 17. Boundaries for the presentation

- Gmail sends only when **you** click **Send real Gmail emails**, and only to your own approved address.
- The tunnel exposes only recipient pages (port 5001). The admin dashboard and API stay on this computer.
- Don't show terminals with environment variables, the `backend/instance/` folder, `.env`, or real inbox content.
- Synthetic demo records are demonstrations only, not participant-study evidence.
