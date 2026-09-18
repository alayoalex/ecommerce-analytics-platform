import { useState } from "react";
import { Link } from "react-router-dom";
import type { Product } from "../types";
import { trackAddToCart } from "../services/eventTracker";

interface Props {
  product: Product;
  onAddToCart: (productId: number) => void | Promise<void>;
}

export default function ProductCard({ product, onAddToCart }: Props) {
  const [status, setStatus] = useState<"idle" | "adding" | "added">("idle");
  const [imageFailed, setImageFailed] = useState(false);
  const outOfStock = product.stock_quantity <= 0;

  const handleAdd = async () => {
    setStatus("adding");
    try {
      await onAddToCart(product.product_id);
      trackAddToCart(product.product_id);
      setStatus("added");
      window.setTimeout(() => setStatus("idle"), 1500);
    } catch {
      setStatus("idle");
    }
  };

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden hover:shadow-md transition-shadow flex flex-col">
      <Link to={`/products/${product.product_id}`} className="block">
        {product.image_url && !imageFailed ? (
          <img
            src={product.image_url}
            alt={product.product_name}
            loading="lazy"
            onError={() => setImageFailed(true)}
            className="h-40 w-full object-cover bg-gray-50"
          />
        ) : (
          <div className="h-40 bg-gradient-to-br from-blue-50 to-indigo-100 flex items-center justify-center">
            <span className="text-4xl opacity-30">
              {product.product_name.charAt(0).toUpperCase()}
            </span>
          </div>
        )}
      </Link>

      <div className="p-4 flex flex-col flex-1">
        <Link
          to={`/products/${product.product_id}`}
          className="font-medium text-gray-900 hover:text-primary-600 line-clamp-2 block mb-2"
        >
          {product.product_name}
        </Link>

        {product.description && (
          <p className="text-xs text-gray-500 line-clamp-2 mb-2">
            {product.description}
          </p>
        )}

        <div className="flex items-center justify-between mt-auto pt-3">
          <span className="text-lg font-bold text-gray-900">
            ${product.price.toFixed(2)}
          </span>
          <button
            onClick={handleAdd}
            disabled={status !== "idle" || outOfStock}
            className={`text-sm px-3 py-1.5 rounded-lg transition-colors disabled:cursor-not-allowed ${
              status === "added"
                ? "bg-green-600 text-white"
                : "bg-primary-600 text-white hover:bg-primary-700 disabled:bg-gray-300"
            }`}
          >
            {status === "added"
              ? "Added \u2713"
              : status === "adding"
                ? "Adding..."
                : "Add to Cart"}
          </button>
        </div>

        <p className="text-xs text-gray-400 mt-2">
          {outOfStock ? "Out of stock" : `${product.stock_quantity} in stock`}
        </p>
      </div>
    </div>
  );
}
