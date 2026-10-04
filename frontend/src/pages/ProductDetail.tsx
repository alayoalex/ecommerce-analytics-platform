import { useState } from "react";
import { useParams } from "react-router-dom";
import { useProductDetail } from "../hooks/useProducts";
import { useCart } from "../context/CartContext";
import EventTracker from "../components/EventTracker";

export default function ProductDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { product, loading } = useProductDetail(id ? Number(id) : null);
  const { addToCart } = useCart();
  const [adding, setAdding] = useState(false);
  const [added, setAdded] = useState(false);
  const [imageFailed, setImageFailed] = useState(false);

  const handleAdd = async () => {
    if (!product) return;
    setAdding(true);
    try {
      await addToCart(product.product_id);
      setAdded(true);
      window.setTimeout(() => setAdded(false), 1500);
    } finally {
      setAdding(false);
    }
  };

  if (loading)
    return <div className="text-center py-12 text-gray-400">Loading...</div>;
  if (!product)
    return <div className="text-center py-12 text-red-500">Product not found</div>;

  return (
    <div className="max-w-4xl mx-auto">
      <EventTracker eventType="view" productId={product.product_id} />

      <div className="grid md:grid-cols-2 gap-8">
        {/* Product image */}
        {product.image_url && !imageFailed ? (
          <img
            src={product.image_url}
            alt={product.product_name}
            onError={() => setImageFailed(true)}
            className="rounded-xl h-80 w-full object-cover bg-gray-50"
          />
        ) : (
          <div className="bg-gradient-to-br from-blue-50 to-indigo-100 rounded-xl h-80 flex items-center justify-center">
            <span className="text-8xl opacity-20">
              {product.product_name.charAt(0).toUpperCase()}
            </span>
          </div>
        )}

        {/* Details */}
        <div>
          <h1 className="text-2xl font-bold mb-2">{product.product_name}</h1>

          <div className="flex gap-2 text-sm text-gray-500 mb-4">
            {product.department && (
              <span className="bg-gray-100 px-2 py-1 rounded">
                {product.department.department}
              </span>
            )}
            {product.aisle && (
              <span className="bg-gray-100 px-2 py-1 rounded">
                {product.aisle.aisle}
              </span>
            )}
          </div>

          <p className="text-3xl font-bold text-gray-900 mb-4">
            ${product.price.toFixed(2)}
          </p>

          <p className="text-sm text-gray-500 mb-6">
            {product.stock_quantity > 0
              ? `${product.stock_quantity} units in stock`
              : "Out of stock"}
          </p>

          <button
            onClick={handleAdd}
            disabled={product.stock_quantity === 0 || adding}
            className={`w-full py-3 rounded-lg transition-colors text-white ${
              added
                ? "bg-green-600"
                : "bg-primary-600 hover:bg-primary-700 disabled:bg-gray-300"
            }`}
          >
            {added ? "Added to cart ✓" : adding ? "Adding..." : "Add to Cart"}
          </button>

          {product.description && (
            <div className="mt-6 border-t pt-4">
              <h2 className="text-sm font-semibold text-gray-700 mb-1">
                About this product
              </h2>
              <p className="text-gray-600">{product.description}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
