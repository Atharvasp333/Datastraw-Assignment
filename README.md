# Aria: a voice agent for Aura Skincare

Aria answers customer calls for **Aura Skincare**, a mock skincare brand. A customer opens a web page, presses Start Call and talks. Aria asks who is calling and which order they mean, checks the order ID and the last 4 digits of the phone number, and answers in English, Hindi or Hinglish. A manager gets a separate view with a dashboard, every call record, and voice settings.

**Live:** https://aria-voice-agent-dun.vercel.app/ (customer view). The manager view is at `/admin`. Use Chrome.

## What it does

- **Talks to customers.** Speech in with Deepgram Flux (multilingual), a Gemini LLM, speech out with Cartesia or Sarvam. The reply language follows the caller (or the manager's Language setting). The target is to start replying within 2 seconds. The dashboard shows the real median, so you can see whether it was met.
- **Three tools, rules enforced in code** (`agent/src/aura_agent/order_desk.py`, not only in the prompt):
  - `get_order_details`: needs the order ID and the last 4 phone digits to match. Three failed tries lock verification for the call.
  - `cancel_order`: refuses any order that is not Processing, and needs a clear "yes" from the caller after Aria says which order.
  - `transfer_to_human`: saves a handoff (reason, order, whether the caller was verified) for a person to follow up.
- **Policies** (shipping, returns, damage, cancellation, COD, offers, medical advice, off-topic) are written once in `agent/src/aura_agent/prompt.py`. Custom instructions from the manager sit below them and cannot change a policy.
- **Ends the call on a goodbye.** If the caller only says thanks or bye, the code (not the model) decides, Aria says a short goodbye and hangs up. It never ends a call while a cancellation is waiting for the caller's answer.
- **Saves every call** when it ends: transcript with timestamps and reply times, each tool call with its result, the voice settings used, and labels (intent, sentiment, language, resolution, summary). Phone digits are masked.
- **Backups.** If the first LLM or the first voice provider is rate limited or down, the call continues on the second. If both fail, the customer's screen says so.

## The two views

| | Customer view `/` | Manager view `/admin` |
| --- | --- | --- |
| For | Whoever is calling | Whoever runs support |
| Has | Start and End Call, status, live transcript with reply times, order and handoff cards, test helper with demo orders, Reset demo data | **Dashboard**, **Calls**, **Voice settings** tabs |
| After a call | A "View call record" link that opens the call in `/admin` in a new tab | The call in full: transcript, tools and JSON |
| Login | None | None (see known limits) |

A "Manager view" link on `/` opens `/admin` in a new tab, so a live call keeps running. Settings changed there apply from Aria's next reply, even in the middle of a call.

**Dashboard** (built only from saved call records, nothing made up): calls handled, share resolved, share handed to a person, cancellations, average call length, median reply time; top call reasons, language mix, sentiment and calls per day; a follow-up list (handed off, unresolved or negative callers, with why, order ID and time) where you can open the call and mark it followed up. A date filter (today, 7 days, all time) applies to everything, clicking a reason opens the Calls tab filtered to it, and the numbers refresh every 10 seconds.

**Who the dashboard helps.** A support lead at Aura who has to trust a voice agent they cannot listen to all day. It answers three questions: is Aria resolving calls, which calls did she pass on or leave unresolved, and is she fast enough. It was chosen because every call is already stored, so the numbers cost nothing extra and cannot drift from the transcripts. The follow-up list closes the loop on calls Aria could not finish.

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    C["Customer view /"]
    M["Manager view /admin"]
  end
  subgraph Vercel["Vercel: Next.js web"]
    T["POST /api/token"]
    API["/api/calls, /api/dashboard, /api/settings"]
  end
  subgraph LiveKit["LiveKit Cloud"]
    R["Room"]
    A["Aria: Python agent worker"]
  end
  STT["Deepgram Flux (speech to text)"]
  LLM["Gemini, backup Sarvam"]
  TTS["Cartesia or Sarvam, backup the other"]
  DB[("Neon Postgres")]

  C -- "1. asks for a call" --> T
  T -- "token, agent dispatch" --> R
  C <-- "2. audio and screen events" --> R
  R <--> A
  A --> STT
  A --> LLM
  A --> TTS
  A <-- "orders, live settings, call records" --> DB
  T -- "rate limit counters" --> DB
  M --> API
  API <--> DB
```

- `agent/` is Python 3.11 with LiveKit Agents. `web/` is Next.js 16 (App Router, TypeScript). They share one Neon database and never call each other directly.
- The web server only creates a call token and asks LiveKit to send the agent named `aria` (or `AGENT_NAME`) to a new room.
- The agent writes the call record itself when the call ends, so it is saved even if the browser tab was closed.

## Set up and run

You need Python 3.11, Node.js 22.22 or newer (or 24), Chrome, a LiveKit Cloud project, a Neon database, and keys for Deepgram, Google AI Studio, Sarvam and Cartesia. Full Windows steps, including cloud deploys, are in [docs/DEPLOY.md](docs/DEPLOY.md). Short version:

```powershell
# 1. Agent
cd agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env            # fill in every required value
python scripts\seed.py            # creates the tables and loads the 6 demo orders
python -m aura_agent.main start   # leave this window open

# 2. Web (second window)
cd web
npm install
copy .env.example .env.local      # fill in the values
npm run dev                       # open http://localhost:3000
```

Run `python scripts\seed.py` again after pulling changes: it only adds tables and columns, keeps call history, and puts the demo orders back as they were.

### Environment variables

| Variable | Agent | Web | Notes |
| --- | --- | --- | --- |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | required | required | LiveKit Cloud injects them into the cloud agent. |
| `DATABASE_URL` | required | required | The same Neon database for both. |
| `DEEPGRAM_API_KEY` | required | no | Speech to text. |
| `GOOGLE_API_KEY` | required | no | Gemini. |
| `SARVAM_API_KEY`, `CARTESIA_API_KEY` | required | previews only | Both are needed by the agent: one voice, one as backup. |
| `LLM_MODEL` | required | no | A name starting with `sarvam` uses Sarvam, anything else uses Gemini. |
| `TTS_PROVIDER` | required (`sarvam` or `cartesia`) | previews only | The first voice provider. |
| `FALLBACK_LLM_MODEL` | optional | no | The second LLM. Default: Sarvam if the first is Gemini, Gemini if the first is Sarvam. `off` disables. |
| `FALLBACK_TTS` | optional | no | The second voice. Default: the provider `TTS_PROVIDER` is not. `off` disables. |
| `EAGER_END_OF_TURN`, `EOT_THRESHOLD` | optional | no | Turn-taking tuning. |
| `AGENT_NAME` | local only, in `agent/.env.local` | local only, in `web/.env.local` | Lets a local test worker take calls without the cloud agent. Never put it in `agent/.env`, cloud secrets or Vercel. |

No variable starts with `NEXT_PUBLIC_`, and `python scripts\check_secrets.py` (from `agent/`) checks that no key value appears in the browser bundle or in a file git would commit.

### Tests

```powershell
cd agent; python -m pytest                              # no network, no provider calls
cd web; npm test; npm run lint; npx tsc --noEmit; npm run build
```

### Try it

Use the Test helper on the customer view. Order IDs and last 4 digits: `ORD-101` 4321 (out for delivery), `ORD-102` 8890 (delivered 14 days ago), `ORD-103` 1177 (Processing, the only one that can be cancelled), `ORD-104` 5602 (delivered 3 days ago), `ORD-105` 7345 (shipped), `ORD-106` 2468 (delivered yesterday). Reset demo data restores them.

## Known limits

- **No manager login.** `/admin`, `/api/calls`, `/api/dashboard` and `/api/settings` are open to anyone with the address. The same-origin check only stops other websites from calling the write routes from a visitor's browser. Anyone can read call transcripts, change the voice settings, mark follow-ups or press Reset demo data. Add a login before real use.
- **No customer login**, by design. Aria identifies the caller only by the order ID and last 4 digits they say.
- **Rate limit** is per visitor address, 30 call starts and 60 previews per 10 minutes, counted in Neon. Visitors behind one shared address share the count. If the database cannot be reached the limit is skipped, so calls still work.
- **Labels are the model's judgement** (intent, sentiment, language, resolution, summary), limited to fixed values. If the model fails, the code's own labels are used (sentiment becomes NEUTRAL) and the record is marked "some labels automatic".
- **Masking is a heuristic.** Phone numbers written as digits or spoken as digit words are hidden, and hiding errs on the side of too much. Other personal details a caller says (names, addresses) are stored as spoken.
- **No backup for speech to text.** If Deepgram fails, the call ends with a message.
- **Voice backup checks.** While the first voice provider is failing, LiveKit now and then synthesises a short phrase on it to see if it recovered, which is a provider request.
- **The dashboard** counts calls whose record was saved (not handoff-only rows from before records existed), reads up to the latest 2,000, and groups days by the browser's time zone. A call is counted as a cancellation only when `cancel_order` answered "cancelled".
- **A record is lost** if the agent process is killed before it can write it, or the database is unreachable at that moment.
- Orders are seeded demo data. Nothing is paid, shipped or refunded. Policies are in the prompt only.
- Tested in Chrome only. On LiveKit Cloud's free plan the agent can need 10 to 20 seconds to wake up for the first call.
- Automated tests cover the logic with scripted models and fake providers. Live audio, real provider answers and the call screen were checked by hand, not by automated browser tests.

## What is missing

Manager login and roles, notes or an owner on a follow-up, alerts when a call needs follow-up, export of records, paging beyond the latest 100 calls in the Calls tab, a backup for speech to text, and a real order system.

## Folders

- `agent/`: the worker (`src/aura_agent/`), schema and seed (`schema.sql`, `scripts/seed.py`), tests.
- `web/`: the Next.js app (`src/app/` pages and API routes, `src/lib/` logic, `tests/`).
- `docs/DEPLOY.md`: run and deploy on Windows, redeploy steps, what to test.
