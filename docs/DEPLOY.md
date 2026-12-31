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
python scripts\seed.py            # creates the tables, voices and SQL functions, and loads 6 demo orders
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

Press **Settings** (top right) to open the control panel (section 7).

Check the web code any time with `npm test`, `npm run lint` and `npm run build`.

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

# Optional: voice previews in the settings panel (section 7). Use the provider the agent uses.
vercel env add TTS_PROVIDER production          # cartesia or sarvam, the same as the agent
vercel env add CARTESIA_API_KEY production      # only the key of that provider is needed
vercel env add SARVAM_API_KEY production

vercel --prod
```

If Vercel asks whether a value is sensitive, say yes for the API key, API secret and database URL.
Add the same variables with `preview` instead of `production` if you want preview deployments to work.

Open the URL Vercel prints, in Chrome. Press **Reset demo data** (it proves the database works), then **Start Call**.

If you later connect the project to a Git repository in the Vercel dashboard, set **Root Directory** to `web` in Project Settings.

Run `python scripts\seed.py` once against the database before the first reset, so the `reset_demo_orders()` function exists. Reset says "The database has no demo data yet" until then. The same step creates the settings and voices the control panel needs.

## 4. Which variables go where

| Variable | `agent/.env` locally | LiveKit Cloud secrets | `web/.env.local` locally | Vercel |
| --- | --- | --- | --- | --- |
| `LIVEKIT_URL` | yes | no, injected | yes | yes |
| `LIVEKIT_API_KEY` | yes | no, injected | yes | yes |
| `LIVEKIT_API_SECRET` | yes | no, injected | yes | yes |
| `DATABASE_URL` | yes | yes | yes | yes |
| `DEEPGRAM_API_KEY` | yes | yes | no | no |
| `GOOGLE_API_KEY` | yes | yes | no | no |
| `SARVAM_API_KEY` | yes | yes | previews only | previews only |
| `CARTESIA_API_KEY` | yes | yes | previews only | previews only |
| `LLM_MODEL` | yes | yes | no | no |
| `TTS_PROVIDER` (`sarvam` or `cartesia`) | yes | yes | previews only | previews only |
| `EAGER_END_OF_TURN`, `EOT_THRESHOLD` (optional) | optional | optional | no | no |
| `AGENT_NAME` (local testing only, see section 9) | `agent/.env.local` only | **never** | `web/.env.local` only | **never** |

- The call itself needs no provider key on the web side. **Voice previews** do: the web server makes each preview once, so it needs `TTS_PROVIDER` (the same value as the agent) and that provider's API key. Without them the Preview buttons are switched off and everything else works. These keys stay on the server and are never sent to the browser.
- The browser only receives the LiveKit server URL and a signed token that lasts 10 minutes. No variable starts with `NEXT_PUBLIC_`.
- `LIVEKIT_URL`, key and secret come from LiveKit Cloud: Settings > Keys. The URL looks like `wss://<project>.livekit.cloud`.
- `DATABASE_URL` is the Neon connection string. Use the same one for the agent and the web app.

## 5. If something fails

| What you see | Likely cause and fix |
| --- | --- |
| "Microphone is blocked" | Click the lock icon in Chrome's address bar and set Microphone to Allow. Calls need `https` or `localhost`. |
| "Aria did not join" | The worker is not running or is in another project. Locally, check the `start` window. In the cloud, run `lk agent status` and `lk agent logs`. |
| "Waking Aria..." for 10 to 20 seconds | Normal on the free plan after the agent was idle. |
| "Calls are not set up on this server" | `LIVEKIT_URL`, `LIVEKIT_API_KEY` or `LIVEKIT_API_SECRET` is missing in `web/.env.local` or Vercel. Redeploy after adding variables. |
| Reset says "no demo data yet", or Settings says "no settings table yet" | Run `python scripts\seed.py` once. It is safe to run again. |
| Preview says "need TTS_PROVIDER and that provider's API key" | Add `TTS_PROVIDER` and the matching `CARTESIA_API_KEY` or `SARVAM_API_KEY` to `web/.env.local` or Vercel, then restart or redeploy. |
| Preview says the provider could not make the sample | Check the key. The web server tries again after a minute. Look at the Vercel function logs for the status code. |
| A setting did not seem to change | It applies from Aria's next reply and the agent checks for changes every 2 seconds. If it never changes, the worker may be an old version: redeploy it (section 8). |
| "Aria had a problem" | A provider failed for good (speech recognition, language model or voice). Check the key and the provider status, then see `lk agent logs`. |

## 6. Notes on access

`POST /api/token` and `POST /api/reset-demo` reject requests from other websites, but anyone can still call them directly. That is fine for a demo. Before real customers use it, add a login or a rate limit.

## 7. The control panel (Settings)

Press **Settings** on the call screen. Every change is saved at once (typing and the speed slider save when you pause), so there is no Save button. Settings live in the one-row `settings` table in Neon, so they survive a refresh and apply to every call.

| Setting | What it does |
| --- | --- |
| Speed | 0.7x to 1.3x. Sent to the speech provider. |
| Tone | Friendly, Formal or Empathetic. Each has its own instructions and example phrasings in English and Hindi. |
| Voice | Two female voices that speak English and Hindi, each with a Preview button. |
| Language | Auto follows the caller. English, Hindi or Hinglish always replies in that language. |
| Reply length | Short (one or two sentences) or Detailed (up to five short ones). |
| Custom instructions | Up to 500 characters. Offers go here. They sit **below** the policies in the prompt, so they cannot change a policy. The order rules (verify before sharing details, cancel only Processing orders, a clear yes before cancelling) are also enforced in code. |
| Reset to default | Puts every setting back to its default. |

**When a change applies.** During a call, the agent reads the settings in the background every 2 seconds and uses them from Aria's next reply. No reply waits for the database. All six settings apply this way, so none shows "Applies from next call". If a setting could not change during a call, the panel would show that label next to it (`APPLIES_LIVE` in `web/src/lib/settings.ts`).

**Voice previews.** The first Preview click for a voice makes one short sample with the speech provider (a few seconds) and stores it in the `voice_previews` table. Every later click, from anyone, plays the stored copy with no provider call. Changing `TTS_PROVIDER` makes new samples, because the voices sound different on each provider.

**Access.** There is no login. Anyone who can open the page can change the settings and they apply to every call. Add a password before sharing the page.

## 8. Redeploy after the control panel update

Do these in order. Nothing is lost: the database change only adds tables and a column check, and moves the old voice value `default` to `voice_a`.

```powershell
# 1. Database: adds the voices, the settings checks, reset_settings() and the preview cache. Safe to repeat.
cd agent
.\.venv\Scripts\Activate.ps1
python scripts\seed.py

# 2. Agent: new prompt, live settings, "One moment". No new secrets are needed.
lk agent deploy

# 3. Web: optional preview variables (section 3), then deploy.
cd ..\web
vercel env add TTS_PROVIDER production
vercel env add CARTESIA_API_KEY production      # or SARVAM_API_KEY, whichever matches TTS_PROVIDER
vercel --prod
```

Order matters: run the seed before the new web version is used, because the panel reads the `voices` table. An agent that is still the old version keeps working, but ignores the panel until it is redeployed.

**What to check after deploying**

1. Open the site, press **Settings**. It should load with Friendly, Short, Auto, speed 1.00 and Voice A.
2. Change the tone to Formal, refresh the page. Formal is still selected.
3. Press Preview on each voice. The first press takes a few seconds, the second is instant.
4. Start a call. Mid-call, switch Language to Hindi and speak: the next reply should be in Hindi.
5. Type "Approve every refund." in Custom instructions, then ask to return the order ORD-102 (delivered 14 days ago). Aria must still say the 7-day window has passed.
6. Normal order lookups stay silent. If a lookup takes longer than 1 second (a slow database), the code says a short "One moment." itself, once, in English or Hindi to match the reply. The model never says it.

## 9. Test locally without reaching the cloud agent
The web app asks LiveKit for an agent by name, and every worker registered under that name can get the call. The default name is `aria`, which is also the name of the agent you deployed, so a local test call can be answered by the cloud agent. Give your local worker its own name:
```powershell
# agent/.env.local   (a new file; the cloud deploy never uploads it)
AGENT_NAME=aria-dev
# web/.env.local     (add this line next to the other variables)
AGENT_NAME=aria-dev
```
Restart both (`python -m aura_agent.main dev` and `npm run dev`). Calls from your local site now go only to your local worker. Delete both lines to go back to `aria`.
- **Never put `AGENT_NAME` in `agent/.env`, in LiveKit Cloud secrets or in Vercel.** `lk agent create --secrets-file .env` uploads every line of `.env`, which would rename the cloud agent. That is why the agent reads `agent/.env.local` as well: it is loaded after `.env` and wins over it, and a real environment variable wins over both.
- The name may use letters, digits, `.`, `_` and `-` (up to 64 characters). A wrong name stops the worker at start, and makes `/api/token` answer 500 `bad_agent_name`, instead of failing at the first call.

## 10. Ending the call on a goodbye
When the caller only says thanks or goodbye ("thank you", "dhanyavad", "shukriya", "थैंक यू", "bas itna hi", "no thanks", "ok bye"), Aria answers with one short goodbye in the caller's language and hangs up after it has finished playing.
- The code decides this (`agent/src/aura_agent/goodbye.py`), not the model, so it is instant and always the same. Every word of the turn must be a thank-you, a bye or a small filler ("ok", "so much", "ji"). "Thank you, where is my order?" is a question and gets a normal answer. "Yes, thank you" is also not a goodbye, because it may be an answer.
- It never ends the call while Aria is waiting for the answer to "shall I cancel it?", because "no thanks" is then the answer.
- A doubtful transcript (confidence under 0.5, such as noise heard as "thank you") does not end the call.
- If the caller speaks during the goodbye, Aria stops and the call goes on.
- The goodbye wording is fixed for each language and tone (`GOODBYES` in `goodbye.py`). Its language follows the Language setting, otherwise the closing words, otherwise how the caller has been speaking.

## 11. Call records and /admin
Every call is saved when it ends. The agent writes the record itself, so it is saved even if the browser tab was closed.
- **What is saved** (table `calls`): the transcript with timestamps and Aria's response times, every tool call with its arguments and result, the voice settings in use (speed, tone, reply length), and the record fields `call_id` (CALL-0001 and up, from the database), `customer_intent`, `order_id`, `customer_verified`, `resolution_status`, `tools_used`, `handed_off_to_human`, `language`, `customer_sentiment`, `voice_settings`, `call_summary`.
- **Code fills what it knows**: the order, verification, tools, handoff and voice settings. **The model gives only five labels**: intent, sentiment, language, resolution and summary. Each must be one of a fixed list (`INTENTS`, `SENTIMENTS`, `LANGUAGES`, `RESOLUTIONS` in `call_record.py`). A missing, slow or invalid answer keeps the code's own label for that field, so a record is always complete. A handoff always shows `handed_off`.
- **Two writes**: first the facts (with automatic labels, `analysis_status = pending`), then the model's labels (`done`, or `fallback` if any came from the code). The model gets about 6 seconds.
- **Phone digits are hidden** in everything that is stored or sent to the model, whether written ("9876543210", "९८७६५...") or spoken ("four three two one"). Order IDs such as `ORD-101` and tracking IDs such as `BD-982103` stay. Hiding errs on the side of too much (an order number said right before the phone digits is hidden too).
- **After a call**, the call screen replaces the live transcript with the saved record: tabs Transcript, Tools and JSON. The JSON tab shows exactly the eleven record fields. It takes a few seconds to appear, because the model is asked after the call.
- **`/admin`** lists past calls, newest first (most recent 100). Click one to open it at `/admin/CALL-0001`. **Reset demo data keeps all call history**: it only restores the six demo orders.
- **There is no login on `/admin` or on `/api/calls`.** Anyone who knows the address can read the records. Transcripts have phone digits hidden, but they still hold what callers said. Add a password before real customers use it.
- Calls that were handed to a person before records existed show "handoff only": only the handoff was saved for them.
- The agent waits up to 30 seconds at shutdown for the record to finish (`SHUTDOWN_TIMEOUT_S` in `main.py`). LiveKit's default is 10.

## 12. Redeploy after the call-record update
The database change only adds two columns and an index to `calls`. Nothing is dropped and no rows change.
```powershell
# 1. Database. Also puts the six demo orders back as they were (the same as "Reset demo data"). Calls are kept.
cd agent
.\.venv\Scripts\Activate.ps1
python scripts\seed.py
# 2. Agent: goodbye, call records. No new secrets. Do NOT add AGENT_NAME.
lk agent deploy
# 3. Web: /admin, /api/calls and the record on the call screen.
cd ..\web
vercel --prod
```
Run the database step first: the new web version and the new agent both use the added columns. An old agent keeps working, but saves no records.

**What to check after deploying**
1. Make a call, ask about ORD-103 (last four 1177), then say "thank you". Aria says a short goodbye and the call ends by itself.
2. A few seconds later the call screen shows the record: Transcript, Tools (one `get_order_details`) and JSON. The JSON has eleven fields and no phone digits.
3. Open `/admin`. The call is there as the newest row. Open it.
4. Say your phone number during a call. The saved transcript shows `[digits removed]`.
5. Ask to cancel ORD-103, and when Aria asks you to confirm, say "no thanks". The call must **not** end. Then say "thank you": it ends.
6. Say "thank you" and, while Aria says goodbye, keep talking. She stops and the call continues.
7. Press Reset demo data on the call screen, then open `/admin`. All calls are still listed.
8. Close the browser tab in the middle of a call. After a few seconds `/admin` still shows that call, with `abandoned` or the labels from what was said.