import { useParams } from "react-router-dom";
import { useProductDetail } from "../hooks/useProducts";
import { useCart } from "../hooks/useCart";
import EventTracker from "../components/EventTracker";

export default function ProductDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { product, loading } = useProductDetail(id ? Number(id) : null);
  const { addToCart } = useCart();

  if (loading)
    return <div className="text-center py-12 text-gray-400">Loading...</div>;
  if (!product)
    return <div className="text-center py-12 text-red-500">Product not found</div>;

  return (
    <div className="max-w-4xl mx-auto">
      <EventTracker eventType="view" productId={product.product_id} />

      <div className="grid md:grid-cols-2 gap-8">
        {/* Image placeholder */}
        <div className="bg-gradient-to-br from-blue-50 to-indigo-100 rounded-xl h-80 flex items-center justify-center">
          <span className="text-8xl opacity-20">
            {product.product_name.charAt(0).toUpperCase()}
          </span>
        </div>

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
            onClick={() => addToCart(product.product_id)}
            disabled={product.stock_quantity === 0}
            className="w-full bg-primary-600 text-white py-3 rounded-lg hover:bg-primary-700 disabled:bg-gray-300 transition-colors"
          >
            Add to Cart
          </button>

          {product.description && (
            <p className="mt-6 text-gray-600">{product.description}</p>
          )}
        </div>
      </div>
    </div>
  );
}
