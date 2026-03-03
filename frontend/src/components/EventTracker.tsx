import { useEffect } from "react";
import { trackEvent } from "../services/eventTracker";

interface Props {
  eventType: "view" | "click";
  productId?: number;
}

export default function EventTracker({ eventType, productId }: Props) {
  useEffect(() => {
    trackEvent({ event_type: eventType, product_id: productId });
  }, [eventType, productId]);

  return null;
}
