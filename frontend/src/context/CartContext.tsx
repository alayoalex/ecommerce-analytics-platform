import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useNavigate } from "react-router-dom";
import api from "../services/api";
import type { CartResponse } from "../types";
import { useAuth } from "./AuthContext";

const EMPTY_CART: CartResponse = { items: [], total_items: 0, total_amount: 0 };

interface CartContextValue {
  cart: CartResponse;
  loading: boolean;
  addToCart: (productId: number, quantity?: number) => Promise<void>;
  updateItem: (itemId: number, quantity: number) => Promise<void>;
  removeItem: (itemId: number) => Promise<void>;
  clearCart: () => Promise<void>;
  refetch: () => Promise<void>;
}

const CartContext = createContext<CartContextValue | null>(null);

export function CartProvider({ children }: { children: ReactNode }) {
  const [cart, setCart] = useState<CartResponse>(EMPTY_CART);
  const [loading, setLoading] = useState(false);
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();

  const fetchCart = useCallback(async () => {
    if (!localStorage.getItem("token")) {
      setCart(EMPTY_CART);
      return;
    }
    setLoading(true);
    try {
      const { data } = await api.get<CartResponse>("/cart");
      setCart(data);
    } catch {
      setCart(EMPTY_CART);
    } finally {
      setLoading(false);
    }
  }, []);

  // Load on mount and whenever the user signs in or out.
  useEffect(() => {
    fetchCart();
  }, [fetchCart, isAuthenticated]);

  const addToCart = useCallback(
    async (productId: number, quantity: number = 1) => {
      // The cart is per-user, so an anonymous click has nowhere to go.
      // Send them to sign in rather than failing silently.
      if (!localStorage.getItem("token")) {
        navigate("/login");
        return;
      }
      await api.post("/cart", { product_id: productId, quantity });
      await fetchCart();
    },
    [fetchCart, navigate]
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

  const value = useMemo(
    () => ({
      cart,
      loading,
      addToCart,
      updateItem,
      removeItem,
      clearCart,
      refetch: fetchCart,
    }),
    [cart, loading, addToCart, updateItem, removeItem, clearCart, fetchCart]
  );

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart(): CartContextValue {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error("useCart must be used within a CartProvider");
  return ctx;
}
