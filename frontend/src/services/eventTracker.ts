import api from "./api";
import type { TrackEvent } from "../types";

let sessionId: string | null = null;

function getSessionId(): string {
  if (!sessionId) {
    sessionId =
      sessionStorage.getItem("session_id") ||
      `sess_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`;
    sessionStorage.setItem("session_id", sessionId);
  }
  return sessionId;
}

export async function trackEvent(event: TrackEvent): Promise<void> {
  try {
    await api.post("/events", {
      ...event,
      session_id: getSessionId(),
      page_url: window.location.pathname,
    });
  } catch {
    // Non-blocking — events are best-effort
  }
}

export function trackView(productId: number): void {
  trackEvent({ event_type: "view", product_id: productId });
}

export function trackAddToCart(productId: number): void {
  trackEvent({ event_type: "add_to_cart", product_id: productId });
}

export function trackSearch(query: string): void {
  trackEvent({ event_type: "search", event_data: { query } });
}
