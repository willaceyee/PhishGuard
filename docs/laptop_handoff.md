# Running the presentation on another computer (laptop handoff)

This document has no secrets. The database, signing secrets, Gmail encryption key and URL model are delivered
separately in a private transfer package, never through GitHub.

## What must match the presentation PC

| Item | Value on the presentation PC |
|---|---|
| Branch | `feature/immediate-awareness-flow` (not `main`) |
| Application code | Identical to commit `5267530`; the presentation commit adds documentation only. The exact hash is in the package's `MANIFEST.json` |
| Python | 3.12.10 (3.12.x required: the model file is a pickle tied to the library versions below) |
| Python packages | `backend/requirements.txt`, constrained by the package's `pip-freeze.txt` |
| Key ML packages | scikit-learn 1.9.0, numpy 2.4.6, shap 0.52.0, joblib 1.5.3 |
| Node.js / npm | 24.22.2 / 11.19.1 (`npm ci` uses `frontend/package-lock.json`) |
| Mailpit | Any recent version, SMTP `127.0.0.1:1025`, web `127.0.0.1:8025` |
| cloudflared | Any recent version |

## Transfer package contents

| Package file | Goes to (inside the laptop's checkout) | Notes |
|---|---|---|
| `phishguard.db` | `backend/instance/phishguard.db` | Made with SQLite's backup API |
| `secrets.env` | `backend/instance/secrets.env` | Signing secrets (`SECRET_KEY`, `JWT_SECRET_KEY`) |
| `gmail_encryption_key.txt` | Windows **User** environment variable `SENDING_PROFILE_ENCRYPTION_KEY` | Must be this exact key, or the saved App Password cannot be read |
| `phishguard_url_model.joblib` | `ml_model/artifacts/phishguard_url_model.joblib` | The model the PC uses; never retrained |
| `pip-freeze.txt` | Used only during installation | Exact Python package versions |
| `restore_and_verify.py` | Run from the package | Copies files only where nothing exists, then checks everything |
| `MANIFEST.json` | Stays in the package | Commit, versions, SHA-256 checksums, expected record counts |
| `presentation_demo_guide.md`, `laptop_handoff.md` | Also in the repository | Copies for offline reading |

## Laptop setup (Windows, PowerShell)

Set these once per terminal; change them to the laptop's real paths:

```powershell
$Repo = "$HOME\Documents\PhishGuard"; $Pkg = "D:\PhishGuard-package"
```

1. Check the laptop: `[Environment]::OSVersion; python --version; py -0p; node --version; npm --version; git --version`.
   Install Python 3.12, Node.js 24, Git, Mailpit and cloudflared if missing.
2. Get the exact commit (clone if `$Repo` does not exist; otherwise fetch). Replace `<commit>` with the hash
   from `MANIFEST.json`:

   ```powershell
   git clone https://github.com/willaceyee/PhishGuard.git $Repo
   ```
   ```powershell
   cd $Repo; git fetch origin; git status --short; git checkout feature/immediate-awareness-flow; git pull --ff-only; git rev-parse HEAD
   ```

   `git rev-parse HEAD` must print the manifest's commit. If `git status --short` lists changes, stop and ask.
3. Python environment and packages:

   ```powershell
   cd $Repo\backend; py -3.12 -m venv venv; .\venv\Scripts\python.exe -m pip install -r requirements.txt -c "$Pkg\pip-freeze.txt"
   ```
4. Frontend packages: `cd $Repo\frontend; npm ci`
5. Gmail encryption key, only if the variable is not already set:

   ```powershell
   if ([Environment]::GetEnvironmentVariable("SENDING_PROFILE_ENCRYPTION_KEY", "User")) { "Already set: do not overwrite; ask first" } else { [Environment]::SetEnvironmentVariable("SENDING_PROFILE_ENCRYPTION_KEY", (Get-Content -Raw "$Pkg\gmail_encryption_key.txt").Trim(), "User"); "Set" }
   ```
6. Restore and verify. This refuses to overwrite any existing file and never prints secret values:

   ```powershell
   cd $Repo\backend; $env:SENDING_PROFILE_ENCRYPTION_KEY = [Environment]::GetEnvironmentVariable("SENDING_PROFILE_ENCRYPTION_KEY", "User"); .\venv\Scripts\python.exe "$Pkg\restore_and_verify.py" --repo $Repo --restore
   ```

   Every line must say `OK`. Run it again without `--restore` at any time to re-check.

## Startup, one terminal each (keep all open)

1. **Mailpit:** `mailpit --listen 127.0.0.1:8025 --smtp 127.0.0.1:1025`
2. **Tunnel** (Gmail mode only): `cloudflared tunnel --no-autoupdate --url http://127.0.0.1:5001`. Copy the
   new `https://….trycloudflare.com` address. Never reuse an address from another computer or an earlier run.
3. **Backend.** Set `$Public` to the tunnel address, or `"http://localhost:5000"` in Mailpit-only mode:

   ```powershell
   $Public = "https://PASTE-TUNNEL-ADDRESS.trycloudflare.com"; cd $Repo\backend; $env:DATABASE_URL = "sqlite:///phishguard.db"; $env:SENDING_PROFILE_ENCRYPTION_KEY = [Environment]::GetEnvironmentVariable("SENDING_PROFILE_ENCRYPTION_KEY", "User"); Remove-Item Env:SECRET_KEY, Env:JWT_SECRET_KEY -ErrorAction SilentlyContinue; $env:PUBLIC_BASE_URL = $Public; $env:MAIL_DELIVERY_ENABLED = "1"; .\venv\Scripts\python.exe serve.py
   ```

   Expected: `SECRET_KEY: from secrets.env`, `JWT_SECRET_KEY: from secrets.env`, the two listener lines, and
   your `PUBLIC_BASE_URL`.
4. **Frontend:** `cd $Repo\frontend; npm run dev -- --port 5173 --strictPort`. Admin URL: `http://localhost:5173`.

Before starting, check nothing is already listening:
`Get-NetTCPConnection -State Listen -LocalPort 5000,5001,5173,8025,1025 -ErrorAction SilentlyContinue`.

To stop: Ctrl+C in the tunnel, backend, Mailpit, then frontend terminal.

## Checks on the laptop

| Check | How | Pass |
|---|---|---|
| Public listener blocks admin | Open `https://<tunnel>/` and `https://<tunnel>/api/auth/me` | Both plain "Not found" |
| Admin sign-in | `http://localhost:5173`, your existing password | Overview loads |
| Presentation interface | Overview has "How PhishGuard works"; Detection Email tab shows "Partial implementation" | Both present |
| Mailpit workflow | Workflow E and G of the demonstration guide, new demo campaign | Message in Mailpit; awareness page, lesson, quiz; dashboard updates |
| URL detection | Workflow I | Probability and SHAP factors shown |
| Email inspection | Workflow J | "Email model: Not available" and the partial notice shown |
| Gmail readiness | New Gmail campaign, your own approved address only | Preview shows profile Ready and no blockers. **Do not send unless you choose to** |

## Mailpit-only fallback

Start the backend with `$Public = "http://localhost:5000"` and skip the tunnel. Everything except Gmail
delivery, the profile test email and opening links from other devices still works.

## After the presentation

Delete the package from the laptop and the transfer drive, or keep it encrypted. If the laptop is not yours,
also remove `backend/instance/` and the `SENDING_PROFILE_ENCRYPTION_KEY` user variable.
