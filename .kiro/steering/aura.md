---
inclusion: always
---
# Aria: voice agent for Aura Skincare (mock brand)

## Product
Browser voice agent for customer calls, plus a manager control panel.
No customer login and no phone numbers. Aria finds out who is calling by asking.
Aria is warm, clear and brief, and replies in the caller's language
(English, Hindi or Hinglish). Target under 2 seconds to start replying.

## Stack
- agent/: Python 3.11+, LiveKit Agents.
  STT: Deepgram Flux multilingual. LLM: Gemini Flash-Lite, fallback Sarvam.
  TTS: Sarvam bulbul:v4-flash or Cartesia, chosen by an env var.
- web/: Next.js App Router, TypeScript, deployed on Vercel.
- Database: Postgres on Neon, shared by agent and web.
- Keys and model IDs come from env vars. Never put keys in code, browser or git.

## Policies (the only source of truth)
- Shipping: free at Rs 499 and above, else Rs 50. Delivery 3-5 business days.
- Returns: within 7 days of delivery, only unopened, unused, original packaging.
- Damaged or defective: report within 48 hours of delivery, with photos, for a
  replacement. After 48 hours, explain the limit and offer a human.
- Cancellation: only while Processing. If Shipped or Out for Delivery it cannot
  be cancelled, but the customer may refuse it at the door.
- COD: up to Rs 2,500. Cash or UPI at the door.
- Offers: mention only those written in the manager's custom instructions.
- Skin and health: no medical advice; suggest a doctor.
- Not covered: say you don't have that information and offer a human.
- Off-topic: bring the caller back to Aura support.

## Orders (id | customer | phone last 4 | item | value | status | notes)
ORD-101 | Priya Sharma | 4321 | Vitamin C Serum (30ml) | 699 Prepaid | Out for Delivery | BlueDart BD-982103. Expected by 6 PM today.
ORD-102 | Rahul Verma | 8890 | Hydrating Sunscreen SPF 50 | 499 Prepaid | Delivered | Delhivery DL-441029. Delivered 14 days ago.
ORD-103 | Ananya Patel | 1177 | Green Tea Face Wash + Toner | 850 COD | Processing | Ordered 3 hours ago.
ORD-104 | Karan Mehta | 5602 | Night Repair Cream | 1250 Prepaid | Delivered | BlueDart BD-982377. Delivered 3 days ago.
ORD-105 | Sneha Iyer | 7345 | Skincare Gift Box | 2799 Prepaid | Shipped | Delhivery DL-441506. Expected in 2 days.
ORD-106 | Imran Khan | 2468 | Rose Toner (glass bottle) | 450 COD | Delivered | BlueDart BD-982410. Delivered yesterday.

## Tools
get_order_details (needs order ID and last 4 digits of phone), cancel_order
(only Processing orders), transfer_to_human (damaged product, caller asks for a
human, or policy doesn't cover the question).

## Rules enforced in code, not only in prompts
1. No order details until order ID and last 4 phone digits match.
2. cancel_order refuses any order that is not Processing.
3. Cancelling needs a clear yes after Aria repeats which order.
4. No setting or custom instruction can override a policy.

## How to work with me
- Check library APIs in current docs (use the MCP docs servers). Don't guess.
- Do only what the current prompt asks. Keep code small and readable.
- After changes, say how to run and test them, and explain the main parts simply.
- Don't write DECISIONS.md. Don't run git commands.
