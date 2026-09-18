import { Link } from "react-router-dom";
import { useCart } from "../context/CartContext";

export default function CartPage() {
  const { cart, loading, updateItem, removeItem, clearCart } = useCart();

  if (loading)
    return <div className="text-center py-12 text-gray-400">Loading cart...</div>;

  if (cart.items.length === 0)
    return (
      <div className="text-center py-12">
        <p className="text-gray-500 mb-4">Your cart is empty</p>
        <Link to="/" className="text-primary-600 hover:underline">
          Browse products
        </Link>
      </div>
    );

  return (
    <div className="max-w-3xl mx-auto">
      <div className="flex justify-between items-center mb-6">
        <h1 className="text-2xl font-bold">Shopping Cart</h1>
        <button
          onClick={clearCart}
          className="text-sm text-red-500 hover:text-red-700"
        >
          Clear all
        </button>
      </div>

      <div className="space-y-4">
        {cart.items.map((item) => (
          <div
            key={item.id}
            className="bg-white rounded-lg border p-4 flex items-center justify-between"
          >
            <div className="flex-1">
              <p className="font-medium">{item.product_name || `Product #${item.product_id}`}</p>
              <p className="text-sm text-gray-500">
                ${(item.unit_price || 0).toFixed(2)} each
              </p>
            </div>

            <div className="flex items-center gap-3">
              <button
                onClick={() => updateItem(item.id, item.quantity - 1)}
                className="w-8 h-8 rounded border flex items-center justify-center hover:bg-gray-50"
              >
                -
              </button>
              <span className="w-8 text-center">{item.quantity}</span>
              <button
                onClick={() => updateItem(item.id, item.quantity + 1)}
                className="w-8 h-8 rounded border flex items-center justify-center hover:bg-gray-50"
              >
                +
              </button>
              <button
                onClick={() => removeItem(item.id)}
                className="ml-4 text-red-400 hover:text-red-600 text-sm"
              >
                Remove
              </button>
            </div>
          </div>
        ))}
      </div>

      {/* Summary */}
      <div className="mt-8 bg-gray-50 rounded-lg p-6">
        <div className="flex justify-between text-lg font-bold">
          <span>Total ({cart.total_items} items)</span>
          <span>${cart.total_amount.toFixed(2)}</span>
        </div>
        <Link
          to="/checkout"
          className="block mt-4 bg-primary-600 text-white text-center py-3 rounded-lg hover:bg-primary-700"
        >
          Proceed to Checkout
        </Link>
      </div>
    </div>
  );
}
