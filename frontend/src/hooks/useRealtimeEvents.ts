import { useEffect, useRef, useState } from "react";
import { API_V1_BASE, getStoredToken } from "../services/api";

export type SseStatus = "connecting" | "connected" | "disconnected";

export interface RealtimeEnvelope {
  event: string;
  timestamp: string;
  data: unknown;
}

export function useRealtimeEvents(onEvent: (envelope: RealtimeEnvelope) => void) {
  const [status, setStatus] = useState<SseStatus>("connecting");
  const [lastUpdateAt, setLastUpdateAt] = useState<string | null>(null);
  const callbackRef = useRef(onEvent);
  callbackRef.current = onEvent;

  useEffect(() => {
    let active = true;
    let controller: AbortController | null = null;
    let retryDelayMs = 1500;

    async function connect() {
      while (active) {
        const token = getStoredToken();
        if (!token) {
          setStatus("disconnected");
          return;
        }

        controller = new AbortController();
        setStatus("connecting");

        try {
          const response = await fetch(`${API_V1_BASE}/events/stream`, {
            method: "GET",
            headers: {
              Authorization: `Bearer ${token}`,
              Accept: "text/event-stream",
            },
            signal: controller.signal,
          });

          if (!response.ok || !response.body) {
            throw new Error(`SSE HTTP ${response.status}`);
          }

          retryDelayMs = 1500;
          setStatus("connected");

          const reader = response.body.getReader();
          const decoder = new TextDecoder("utf-8");
          let buffer = "";

          while (active) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });

            const blocks = buffer.split("\n\n");
            buffer = blocks.pop() || "";

            for (const block of blocks) {
              const lines = block.split("\n");
              let dataPayload = "";
              for (const line of lines) {
                if (line.startsWith("data:")) {
                  dataPayload += line.slice(5).trim();
                }
              }
              if (!dataPayload) continue;
              try {
                const parsed = JSON.parse(dataPayload) as RealtimeEnvelope;
                setLastUpdateAt(parsed.timestamp || new Date().toISOString());
                callbackRef.current(parsed);
              } catch {
                // Ignora frame malformado
              }
            }
          }
        } catch {
          if (!active) break;
          setStatus("disconnected");
        }

        if (!active) break;
        await new Promise((resolve) => setTimeout(resolve, retryDelayMs));
        retryDelayMs = Math.min(retryDelayMs * 1.5, 10000);
      }
    }

    connect();

    return () => {
      active = false;
      controller?.abort();
    };
  }, []);

  return { status, lastUpdateAt };
}
