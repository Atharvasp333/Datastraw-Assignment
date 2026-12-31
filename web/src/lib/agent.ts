// Names shared with the Python agent. Keep them identical to agent/src/aura_agent/ui_events.py (TOPIC).
// The agent's own name is not here: it comes from the AGENT_NAME variable (see agentName.ts).

/** Text-stream topic carrying transcript lines, order and handoff cards, and the call end. */
export const EVENTS_TOPIC = "aura.events";

/** LiveKit's own topic for live speech-to-text and Aria's spoken text. */
export const TRANSCRIPTION_TOPIC = "lk.transcription";

/** Stream attribute: "true" on the finished version of a transcribed segment. */
export const TRANSCRIPTION_FINAL_ATTRIBUTE = "lk.transcription_final";

/** Participant attribute where the agent publishes listening / thinking / speaking. */
export const AGENT_STATE_ATTRIBUTE = "lk.agent.state";
