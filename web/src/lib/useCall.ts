"use client";

import {
  createAudioAnalyser,
  createLocalAudioTrack,
  type LocalAudioTrack,
  type Participant,
  type RemoteAudioTrack,
  Room,
  RoomEvent,
  Track,
} from "livekit-client";
import { useCallback, useEffect, useRef, useState } from "react";

import {
  AGENT_STATE_ATTRIBUTE,
  EVENTS_TOPIC,
  TRANSCRIPTION_FINAL_ATTRIBUTE,
  TRANSCRIPTION_TOPIC,
} from "./agent";
import { type EndReason, type HandoffCardData, type OrderCardData, parseEvent } from "./events";
import { type Notice, NOTICES, micNotice, providerNotice } from "./notices";

// The browser's own echo cancellation, noise suppression and gain control, switched on for the microphone.
const MIC_OPTIONS = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };

const TOKEN_TIMEOUT_MS = 10_000;
const WAKING_AFTER_MS = 4_000; // if Aria has not joined by now, say she is waking up
const JOIN_TIMEOUT_MS = 30_000; // give up if Aria is not ready by now
const AGENT_LEFT_GRACE_MS = 1_500; // wait this long for the agent's "call ended" note before calling it a drop
const DRAFT_IDLE_MS = 8_000; // a live line nobody finished is removed after this

export type Phase = "idle" | "connecting" | "live" | "ended";
type Role = "user" | "aria";
type AgentState = "initializing" | "idle" | "listening" | "thinking" | "speaking";

export type StatusLabel = "Ready" | "Connecting" | "Waking Aria..." | "Listening" | "Thinking" | "Speaking" | "Call ended";

export type Line = { id: string; role: Role; text: string; at: number; responseMs: number | null };
export type Drafts = Partial<Record<Role, string>>;

type Analyser = ReturnType<typeof createAudioAnalyser>;
/** Whose voice the orb listens to: the caller's microphone, or Aria's audio. */
export type LevelSource = "mic" | "agent";

/** Everything that belongs to one call. A new call gets a new object, so late events from an old call are ignored. */
type Call = {
  room: Room;
  mic: LocalAudioTrack | null;
  audioElements: HTMLMediaElement[];
  analysers: Partial<Record<LevelSource, Analyser>>;
  timers: Set<ReturnType<typeof setTimeout>>;
  draftTimers: Partial<Record<Role, ReturnType<typeof setTimeout>>>;
  abort: AbortController;
  ready: boolean; // Aria has joined and is listening, thinking or speaking
  endReason: EndReason | null; // set when the agent told us why the call ended
  finished: boolean;
};

export function statusLabel(phase: Phase, agentState: AgentState | null, waking: boolean): StatusLabel {
  if (phase === "idle") return "Ready";
  if (phase === "ended") return "Call ended";
  if (phase === "connecting") return waking ? "Waking Aria..." : "Connecting";
  if (agentState === "thinking") return "Thinking";
  if (agentState === "speaking") return "Speaking";
  return "Listening";
}

export function useCall() {
  const [phase, setPhase] = useState<Phase>("idle");
  const [agentState, setAgentState] = useState<AgentState | null>(null);
  const [waking, setWaking] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [drafts, setDrafts] = useState<Drafts>({});
  const [order, setOrder] = useState<OrderCardData | null>(null);
  const [handoff, setHandoff] = useState<HandoffCardData | null>(null);
  const [audioBlocked, setAudioBlocked] = useState(false);
  const [muted, setMuted] = useState(false);
  const [startedAt, setStartedAt] = useState<number | null>(null); // when Aria picked up
  const [endedAt, setEndedAt] = useState<number | null>(null);
  const [roomName, setRoomName] = useState<string | null>(null); // the call's room: how its saved record is found
  const callRef = useRef<Call | null>(null);

  /** Stop everything for this call and show the final state. Safe to call more than once. */
  const finish = useCallback((call: Call, nextNotice: Notice | null) => {
    if (call.finished) return;
    call.finished = true;
    call.timers.forEach(clearTimeout);
    Object.values(call.draftTimers).forEach(clearTimeout);
    call.abort.abort();
    call.audioElements.forEach((element) => element.remove());
    Object.values(call.analysers).forEach((analyser) => void analyser.cleanup().catch(() => {}));
    call.mic?.stop();
    void call.room.disconnect();
    if (callRef.current === call) {
      setPhase("ended");
      setNotice(nextNotice);
      setWaking(false);
      setAgentState(null);
      setDrafts({});
      setAudioBlocked(false);
      setMuted(false);
      setEndedAt((previous) => previous ?? Date.now());
    }
  }, []);

  const start = useCallback(async () => {
    if (callRef.current && !callRef.current.finished) return;

    setPhase("connecting");
    setNotice(null);
    setWaking(false);
    setAgentState(null);
    setLines([]);
    setDrafts({});
    setOrder(null);
    setHandoff(null);
    setAudioBlocked(false);
    setMuted(false);
    setStartedAt(null);
    setEndedAt(null);
    setRoomName(null);

    const room = new Room({ audioCaptureDefaults: MIC_OPTIONS });
    const call: Call = {
      room,
      mic: null,
      audioElements: [],
      analysers: {},
      timers: new Set(),
      draftTimers: {},
      abort: new AbortController(),
      ready: false,
      endReason: null,
      finished: false,
    };
    callRef.current = call;
    const isCurrent = () => callRef.current === call && !call.finished;
    const later = (ms: number, action: () => void) => {
      const timer = setTimeout(() => {
        call.timers.delete(timer);
        if (isCurrent()) action();
      }, ms);
      call.timers.add(timer);
    };

    // 1. The microphone first, so a blocked microphone never starts a call (or wakes Aria) for nothing.
    let mic: LocalAudioTrack;
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new DOMException("No media devices", "NotFoundError");
      mic = await createLocalAudioTrack(MIC_OPTIONS);
    } catch (error) {
      if (callRef.current === call && !call.finished) {
        call.finished = true;
        setPhase("idle");
        setNotice(micNotice(error));
      }
      return;
    }
    if (call.finished) {
      mic.stop(); // the caller pressed End Call while the browser was asking for permission
      return;
    }
    call.mic = mic;

    // 2. A token from our own server. It also asks LiveKit to send Aria to the new room.
    let serverUrl: string;
    let participantToken: string;
    const tokenTimeout = setTimeout(() => call.abort.abort(), TOKEN_TIMEOUT_MS);
    try {
      const response = await fetch("/api/token", { method: "POST", signal: call.abort.signal });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(
          body.error === "not_configured" ? "not_configured" : response.status === 429 ? "rate_limited" : "token_failed",
        );
      }
      ({ serverUrl, participantToken } = body);
      if (typeof body.roomName === "string" && callRef.current === call) setRoomName(body.roomName);
    } catch (error) {
      if (call.finished) return;
      const reason = error instanceof Error ? error.message : "";
      finish(
        call,
        reason === "not_configured" ? NOTICES.notConfigured : reason === "rate_limited" ? NOTICES.rateLimited : NOTICES.tokenFailed,
      );
      return;
    } finally {
      clearTimeout(tokenTimeout);
    }
    if (call.finished) return;

    // 3. Wire up the room before connecting, so no early message is missed.
    const updateAgent = () => {
      if (!isCurrent()) return;
      const agent = [...room.remoteParticipants.values()].find((p) => p.isAgent);
      if (!agent) {
        setAgentState(null);
        return;
      }
      const state = (agent.attributes[AGENT_STATE_ATTRIBUTE] as AgentState | undefined) ?? "initializing";
      setAgentState(state);
      if (!call.ready && (state === "listening" || state === "thinking" || state === "speaking")) {
        call.ready = true;
        setStartedAt(Date.now());
        setPhase("live");
        setWaking(false);
        setNotice((current) => (current === NOTICES.waking ? null : current));
      }
    };

    let agentLeftTimer: ReturnType<typeof setTimeout> | undefined;
    const endedBy = (reason: EndReason, provider?: "stt" | "llm" | "tts" | null) => {
      call.endReason = reason;
      finish(
        call,
        reason === "silence" ? NOTICES.silence : reason === "error" ? providerNotice(provider ?? null) : null,
      );
    };

    room.registerTextStreamHandler(EVENTS_TOPIC, async (reader, sender) => {
      if (sender.identity === room.localParticipant.identity) return;
      try {
        const event = parseEvent(await reader.readAll());
        if (!event || !isCurrent()) return;
        switch (event.type) {
          case "message":
            setLines((previous) => [
              ...previous.filter((line) => line.id !== event.id),
              { id: event.id, role: event.role, text: event.text, at: event.at, responseMs: event.response_ms },
            ]);
            clearTimeout(call.draftTimers[event.role]);
            setDrafts((previous) => ({ ...previous, [event.role]: undefined }));
            break;
          case "order":
            setOrder(event.order);
            break;
          case "handoff":
            setHandoff({
              customer_name: event.customer_name,
              order_id: event.order_id,
              reason: event.reason,
              summary: event.summary,
              verified: event.verified,
              saved: event.saved,
            });
            break;
          case "call_ended":
            clearTimeout(agentLeftTimer);
            endedBy(event.reason, event.provider);
            break;
        }
      } catch {
        // A stream that breaks half-way (for example during a reconnect) is skipped.
      }
    });

    room.registerTextStreamHandler(TRANSCRIPTION_TOPIC, async (reader, sender) => {
      // The caller's final transcript arrives after the "message" event for the same turn. The message
      // already shows it, so only the live (not final) streams are used, or the line would appear twice.
      if (reader.info.attributes?.[TRANSCRIPTION_FINAL_ATTRIBUTE] === "true") return;
      const role: Role = sender.identity === room.localParticipant.identity ? "user" : "aria";
      let text = "";
      try {
        for await (const chunk of reader) {
          if (!isCurrent()) return;
          text += chunk;
          setDrafts((previous) => ({ ...previous, [role]: text }));
          clearTimeout(call.draftTimers[role]);
          call.draftTimers[role] = setTimeout(
            () => isCurrent() && setDrafts((previous) => ({ ...previous, [role]: undefined })),
            DRAFT_IDLE_MS,
          );
        }
      } catch {
        // Same as above: keep what we have.
      }
    });

    room
      .on(RoomEvent.ParticipantConnected, updateAgent)
      .on(RoomEvent.ParticipantAttributesChanged, (_changed, participant: Participant) => {
        if (participant.isAgent) updateAgent();
      })
      .on(RoomEvent.ParticipantDisconnected, (participant) => {
        if (!participant.isAgent || !isCurrent()) return;
        // Normally the agent says why it left just before it goes. If it did not, the call dropped.
        agentLeftTimer = setTimeout(() => {
          if (isCurrent()) finish(call, NOTICES.dropped);
        }, AGENT_LEFT_GRACE_MS);
        call.timers.add(agentLeftTimer);
      })
      .on(RoomEvent.TrackSubscribed, (track) => {
        if (track.kind !== Track.Kind.Audio) return;
        const element = track.attach();
        element.style.display = "none";
        document.body.appendChild(element);
        call.audioElements.push(element);
        try {
          call.analysers.agent = createAudioAnalyser(track as RemoteAudioTrack);
        } catch {
          // No level for the orb. The call itself is fine.
        }
      })
      .on(RoomEvent.AudioPlaybackStatusChanged, () => {
        if (isCurrent()) setAudioBlocked(!room.canPlaybackAudio);
      })
      .on(RoomEvent.Reconnecting, () => {
        if (isCurrent()) setNotice(NOTICES.reconnecting);
      })
      .on(RoomEvent.Reconnected, () => {
        if (isCurrent()) setNotice((current) => (current === NOTICES.reconnecting ? null : current));
      })
      .on(RoomEvent.Disconnected, () => {
        // Our own End Call and every planned ending set `finished` first, so this is only a real drop.
        if (isCurrent()) finish(call, NOTICES.dropped);
      });

    // 4. Join the room and publish the microphone.
    try {
      await room.connect(serverUrl, participantToken);
      if (call.finished) return;
      await room.localParticipant.publishTrack(mic, { source: Track.Source.Microphone });
      try {
        call.analysers.mic = createAudioAnalyser(mic);
      } catch {
        // No level for the orb. The call itself is fine.
      }
    } catch (error) {
      if (!call.finished) finish(call, micOrConnectNotice(error));
      return;
    }
    if (call.finished) return;

    // 5. Wait for Aria. After a few seconds say she is waking up, after 30 give up.
    updateAgent();
    if (!call.ready) {
      later(WAKING_AFTER_MS, () => {
        if (call.ready) return;
        setWaking(true);
        setNotice(NOTICES.waking);
      });
      later(JOIN_TIMEOUT_MS, () => {
        if (!call.ready) finish(call, NOTICES.agentTimeout);
      });
    }
  }, [finish]);

  const end = useCallback(() => {
    const call = callRef.current;
    if (call) finish(call, null);
  }, [finish]);

  const toggleMute = useCallback(async () => {
    const call = callRef.current;
    if (!call?.mic || call.finished) return;
    try {
      if (call.mic.isMuted) await call.mic.unmute();
      else await call.mic.mute();
      if (callRef.current === call) setMuted(call.mic.isMuted);
    } catch {
      // The button keeps showing the real state.
    }
  }, []);

  /** 0 to 1, how loud the caller or Aria is right now. The orb reads it every frame, so it is not React state. */
  const getLevel = useCallback((source: LevelSource) => {
    const call = callRef.current;
    if (!call || call.finished) return 0;
    if (source === "mic" && call.mic?.isMuted) return 0;
    return call.analysers[source]?.calculateVolume() ?? 0;
  }, []);

  const enableAudio = useCallback(() => {
    const call = callRef.current;
    if (call && !call.finished) void call.room.startAudio().then(() => setAudioBlocked(!call.room.canPlaybackAudio));
  }, []);

  // Leaving the page hangs up.
  useEffect(
    () => () => {
      const call = callRef.current;
      if (call) finish(call, null);
    },
    [finish],
  );

  return {
    phase,
    status: statusLabel(phase, agentState, waking),
    notice,
    lines,
    drafts,
    order,
    handoff,
    audioBlocked,
    muted,
    startedAt,
    endedAt,
    roomName,
    start,
    end,
    toggleMute,
    getLevel,
    enableAudio,
  };
}

function micOrConnectNotice(error: unknown): Notice {
  const name = error instanceof Error ? error.name : "";
  // Publishing the microphone can fail on permissions even after the first check passed.
  if (name === "NotAllowedError" || name === "NotFoundError" || name === "NotReadableError") return micNotice(error);
  return NOTICES.connectFailed;
}
