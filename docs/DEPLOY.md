# Run and deploy Aria on Windows

Two parts:

- `agent/` is Aria, a Python **worker**. It connects to LiveKit and waits to be sent to a call.
- `web/` is the customer screen (Next.js). It asks its own server for a call token. LiveKit then sends Aria to the new room.

Both use the same LiveKit project and the same Neon database. All commands are PowerShell.

## 1. Run both parts locally

You need Python 3.11, Node.js (22.22 or newer, or 24, so npm shows no engine warnings), and Chrome.

### 1a. Agent

```powershell
cd agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # if blocked: Set-ExecutionPolicy -Scope Process Bypass
pip install -r requirements.txt
copy .env.example .env            # then fill in every value (see the table in section 4)
python scripts\seed.py            # creates tables and the reset_demo_orders() function, loads 6 demo orders
python -m pytest                  # optional, no network needed
python -m aura_agent.main start   # runs the worker. Leave this window open.
```

`start` shows normal logs. `dev` shows debug logs (it prints a deprecation notice, but works).
The worker is ready when the log says `registered worker {"agent_name": "aria", ...}`.

### 1b. Web

In a second PowerShell window:

```powershell
cd web
npm install
copy .env.example .env.local      # then fill in the 4 values (see section 4)
npm run dev
```

Open http://localhost:3000 in Chrome, press **Start Call**, allow the microphone, and talk.
Use the Test helper box on the right for order IDs and phone digits. **Reset demo data** restores the 6 orders.

Check the web build any time with `npm run lint` and `npm run build`.

## 2. Deploy `agent/` to LiveKit Cloud

Region: **`ap-south` (Mumbai, India)**. It is the nearest of the three agent regions LiveKit lists (`us-east`, `eu-central`, `ap-south`). The region cannot be changed after creation.

LiveKit Cloud builds the image from `agent/Dockerfile`. You do not need Docker.

```powershell
winget install LiveKit.LiveKitCLI
# close and reopen PowerShell so `lk` is found
lk cloud auth                     # opens the browser; pick your LiveKit Cloud project
lk project list                   # if you have several projects:
lk project set-default "<project-name>"

cd agent
lk agent create --region ap-south --secrets-file .env --ignore-empty-secrets
```

What this does:

- Builds the image from `agent/Dockerfile` and starts it with `python -m aura_agent.main start`.
- Sends every value in `agent/.env` as a secret, except `LIVEKIT_URL`, `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET`. LiveKit Cloud sets those itself.
- Writes `agent/livekit.toml` with the agent ID. Keep it: later commands use it.

Check it:

```powershell
lk agent status
lk agent logs
```

You should see `registered worker {"agent_name": "aria"...}`.

Later:

```powershell
lk agent deploy                                          # after a code change
lk agent update-secrets --secrets "TTS_PROVIDER=cartesia" # change one value (restarts the agent)
```

Things to know:

- **Free (Build) plan cold start.** After all calls end, the agent can shut down. The next call then waits 10 to 20 seconds for it to start. The screen shows "Waking Aria..." and gives up after 30 seconds.
- **Free plan limits.** 5 agent sessions at once and 1,000 agent minutes a month (hard cap).
- **Stop your local worker when testing the cloud one.** Both register as `aria` in the same project, so LiveKit may send a call to either.

## 3. Deploy `web/` to Vercel

```powershell
npm install -g vercel
vercel login

cd web
vercel link                       # create a new project. Run it from the web folder, so the root is already right.

# Add the 4 variables. Each command asks for the value (nothing goes into your shell history).
vercel env add LIVEKIT_URL production
vercel env add LIVEKIT_API_KEY production
vercel env add LIVEKIT_API_SECRET production
vercel env add DATABASE_URL production

vercel --prod
```

If Vercel asks whether a value is sensitive, say yes for the API key, API secret and database URL.
Add the same variables with `preview` instead of `production` if you want preview deployments to work.

Open the URL Vercel prints, in Chrome. Press **Reset demo data** (it proves the database works), then **Start Call**.

If you later connect the project to a Git repository in the Vercel dashboard, set **Root Directory** to `web` in Project Settings.

Run `python scripts\seed.py` once against the database before the first reset, so the `reset_demo_orders()` function exists. Reset says "The database has no demo data yet" until then.

## 4. Which variables go where

| Variable | `agent/.env` locally | LiveKit Cloud secrets | `web/.env.local` locally | Vercel |
| --- | --- | --- | --- | --- |
| `LIVEKIT_URL` | yes | no, injected | yes | yes |
| `LIVEKIT_API_KEY` | yes | no, injected | yes | yes |
| `LIVEKIT_API_SECRET` | yes | no, injected | yes | yes |
| `DATABASE_URL` | yes | yes | yes | yes |
| `DEEPGRAM_API_KEY` | yes | yes | no | no |
| `GOOGLE_API_KEY` | yes | yes | no | no |
| `SARVAM_API_KEY` | yes | yes | no | no |
| `CARTESIA_API_KEY` | yes | yes | no | no |
| `LLM_MODEL` | yes | yes | no | no |
| `TTS_PROVIDER` (`sarvam` or `cartesia`) | yes | yes | no | no |
| `EAGER_END_OF_TURN`, `EOT_THRESHOLD` (optional) | optional | optional | no | no |

- The web app never needs a provider key. The browser only receives the LiveKit server URL and a signed token that lasts 10 minutes. No variable starts with `NEXT_PUBLIC_`.
- `LIVEKIT_URL`, key and secret come from LiveKit Cloud: Settings > Keys. The URL looks like `wss://<project>.livekit.cloud`.
- `DATABASE_URL` is the Neon connection string. Use the same one for the agent and the web app.

## 5. If something fails

| What you see | Likely cause and fix |
| --- | --- |
| "Microphone is blocked" | Click the lock icon in Chrome's address bar and set Microphone to Allow. Calls need `https` or `localhost`. |
| "Aria did not join" | The worker is not running or is in another project. Locally, check the `start` window. In the cloud, run `lk agent status` and `lk agent logs`. |
| "Waking Aria..." for 10 to 20 seconds | Normal on the free plan after the agent was idle. |
| "Calls are not set up on this server" | `LIVEKIT_URL`, `LIVEKIT_API_KEY` or `LIVEKIT_API_SECRET` is missing in `web/.env.local` or Vercel. Redeploy after adding variables. |
| Reset says "no demo data yet" | Run `python scripts\seed.py` once. |
| "Aria had a problem" | A provider failed for good (speech recognition, language model or voice). Check the key and the provider status, then see `lk agent logs`. |

## 6. Notes on access

`POST /api/token` and `POST /api/reset-demo` reject requests from other websites, but anyone can still call them directly. That is fine for a demo. Before real customers use it, add a login or a rate limit.
