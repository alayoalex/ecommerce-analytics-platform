import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useCart } from "../context/CartContext";
import { trackEvent } from "../services/eventTracker";
import api from "../services/api";

export default function Checkout() {
  const { cart, clearCart } = useCart();
  const navigate = useNavigate();
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handlePlaceOrder = async () => {
    if (cart.items.length === 0) return;
    setSubmitting(true);
    setError(null);

    try {
      const items = cart.items.map((i) => ({
        product_id: i.product_id,
        quantity: i.quantity,
      }));
      await api.post("/orders", { items });
      await trackEvent({
        event_type: "purchase",
        event_data: { total: cart.total_amount, item_count: cart.total_items },
      });
      await clearCart();
      navigate("/dashboard");
    } catch {
      setError("Failed to place order. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  if (cart.items.length === 0) {
    return (
      <div className="text-center py-12 text-gray-500">
        Your cart is empty. Nothing to checkout.
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto">
      <h1 className="text-2xl font-bold mb-6">Checkout</h1>

      <div className="bg-white rounded-lg border p-6 mb-6">
        <h2 className="font-semibold mb-4">Order Summary</h2>
        {cart.items.map((item) => (
          <div key={item.id} className="flex justify-between py-2 border-b last:border-0">
            <span>
              {item.product_name} x{item.quantity}
            </span>
            <span>${((item.unit_price || 0) * item.quantity).toFixed(2)}</span>
          </div>
        ))}
        <div className="flex justify-between font-bold mt-4 pt-2 border-t">
          <span>Total</span>
          <span>${cart.total_amount.toFixed(2)}</span>
        </div>
      </div>

      {error && (
        <p className="text-red-500 text-sm mb-4">{error}</p>
      )}

      <button
        onClick={handlePlaceOrder}
        disabled={submitting}
        className="w-full bg-green-600 text-white py-3 rounded-lg hover:bg-green-700 disabled:bg-gray-300 transition-colors"
      >
        {submitting ? "Placing Order..." : "Place Order"}
      </button>
    </div>
  );
}
