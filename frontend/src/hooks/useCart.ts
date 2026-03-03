import { useCallback, useEffect, useState } from "react";
import api from "../services/api";
import type { CartResponse } from "../types";

export function useCart() {
  const [cart, setCart] = useState<CartResponse>({
    items: [],
    total_items: 0,
    total_amount: 0,
  });
  const [loading, setLoading] = useState(false);

  const fetchCart = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get<CartResponse>("/cart");
      setCart(data);
    } catch {
      // not authenticated or error
    } finally {
      setLoading(false);
    }
  }, []);

  const addToCart = useCallback(
    async (productId: number, quantity: number = 1) => {
      await api.post("/cart", { product_id: productId, quantity });
      await fetchCart();
    },
    [fetchCart]
  );

  const updateItem = useCallback(
    async (itemId: number, quantity: number) => {
      await api.put(`/cart/${itemId}`, { quantity });
      await fetchCart();
    },
    [fetchCart]
  );

  const removeItem = useCallback(
    async (itemId: number) => {
      await api.delete(`/cart/${itemId}`);
      await fetchCart();
    },
    [fetchCart]
  );

  const clearCart = useCallback(async () => {
    await api.delete("/cart");
    await fetchCart();
  }, [fetchCart]);

  useEffect(() => {
    if (localStorage.getItem("token")) {
      fetchCart();
    }
  }, [fetchCart]);

  return { cart, loading, addToCart, updateItem, removeItem, clearCart, refetch: fetchCart };
}
