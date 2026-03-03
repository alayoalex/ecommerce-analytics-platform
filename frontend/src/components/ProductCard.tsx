import { Link } from "react-router-dom";
import type { Product } from "../types";
import { trackAddToCart } from "../services/eventTracker";

interface Props {
  product: Product;
  onAddToCart: (productId: number) => void;
}

export default function ProductCard({ product, onAddToCart }: Props) {
  const handleAdd = () => {
    onAddToCart(product.product_id);
    trackAddToCart(product.product_id);
  };

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden hover:shadow-md transition-shadow">
      {/* Placeholder image */}
      <div className="h-40 bg-gradient-to-br from-blue-50 to-indigo-100 flex items-center justify-center">
        <span className="text-4xl opacity-30">
          {product.product_name.charAt(0).toUpperCase()}
        </span>
      </div>

      <div className="p-4">
        <Link
          to={`/products/${product.product_id}`}
          className="font-medium text-gray-900 hover:text-primary-600 line-clamp-2 block mb-2"
        >
          {product.product_name}
        </Link>

        <div className="flex items-center justify-between mt-3">
          <span className="text-lg font-bold text-gray-900">
            ${product.price.toFixed(2)}
          </span>
          <button
            onClick={handleAdd}
            className="bg-primary-600 text-white text-sm px-3 py-1.5 rounded-lg hover:bg-primary-700 transition-colors"
          >
            Add to Cart
          </button>
        </div>

        <p className="text-xs text-gray-400 mt-2">
          {product.stock_quantity > 0
            ? `${product.stock_quantity} in stock`
            : "Out of stock"}
        </p>
      </div>
    </div>
  );
}
