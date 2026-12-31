# Decisions

## Who uses this
- customers: order status, cancel, returns. English, Hindi, Hinglish
- support manager: changes how Aria talks, checks calls on the dashboard

## Three choices
1. LiveKit, with speech-to-text, LLM and voice separate
   - not: all-in-one platforms (small free credits), realtime voice models
     (paid, or weak speed control)
2. Cartesia voice over Sarvam
   - I tried both, Sarvam sounded more AI
3. Dashboard over call quality score
   - easier to finish properly, so I made one thing better

## One thing the AI got wrong
- English replies said numbers in Hindi ("char" for 4)
- caught it: heard it on a test call
- reason: voice language was always set to Hindi
- fix: code picks the number language from each reply

## 50 calls at once
- free limits break first
- LiveKit: 5 agents at a time
- Gemini: 15 requests a minute
- Cartesia and Sarvam credits run out