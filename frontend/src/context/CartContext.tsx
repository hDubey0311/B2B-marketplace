import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api } from '../lib/api';
import type { CartResponse } from '../types/api';
import { useAuth } from './AuthContext';

interface CartContextValue {
  cart: CartResponse | null;
  loading: boolean;
  itemCount: number;
  refreshCart: () => Promise<CartResponse | null>;
  addItem: (productId: number, qty: number, note?: string) => Promise<CartResponse>;
  updateItem: (productId: number, qty: number, note?: string) => Promise<CartResponse>;
  removeItem: (productId: number) => Promise<CartResponse>;
  clearCart: () => Promise<void>;
}

const CartContext = createContext<CartContextValue | null>(null);

function normalizeCart(raw: CartResponse | null | undefined): CartResponse | null {
  if (!raw) return null;
  const groups = Array.isArray(raw.groups)
    ? raw.groups
    : Array.isArray(raw.supplier_groups)
      ? raw.supplier_groups
      : [];
  const itemCount =
    typeof raw.item_count === 'number'
      ? raw.item_count
      : groups.reduce((acc, g) => acc + g.items.length, 0);
  return {
    ...raw,
    groups,
    item_count: itemCount,
  };
}

export function CartProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [cart, setCart] = useState<CartResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const isRestaurant = user?.role === 'restaurant';

  const refreshCart = useCallback(async (): Promise<CartResponse | null> => {
    if (!isRestaurant) {
      setCart(null);
      return null;
    }
    setLoading(true);
    try {
      const data = await api.get<CartResponse>('/cart');
      const normalized = normalizeCart(data);
      setCart(normalized);
      return normalized;
    } catch {
      return null;
    } finally {
      setLoading(false);
    }
  }, [isRestaurant]);

  useEffect(() => {
    if (isRestaurant) {
      void refreshCart();
    } else {
      setCart(null);
    }
  }, [isRestaurant, refreshCart]);

  const addItem = useCallback(async (productId: number, qty: number, note = ''): Promise<CartResponse> => {
    const data = await api.post<CartResponse>('/cart/items', { product_id: productId, qty, note });
    const normalized = normalizeCart(data) ?? {
      groups: [],
      item_count: 0,
      subtotal_cents: 0,
      tax_cents: 0,
      delivery_fee_cents: 0,
      total_cents: 0,
    };
    setCart(normalized);
    return normalized;
  }, []);

  const updateItem = useCallback(async (productId: number, qty: number, note?: string): Promise<CartResponse> => {
    const payload = note === undefined ? { qty } : { qty, note };
    const data = await api.patch<CartResponse>(`/cart/items/${productId}`, payload);
    const normalized = normalizeCart(data) ?? {
      groups: [],
      item_count: 0,
      subtotal_cents: 0,
      tax_cents: 0,
      delivery_fee_cents: 0,
      total_cents: 0,
    };
    setCart(normalized);
    return normalized;
  }, []);

  const removeItem = useCallback(async (productId: number): Promise<CartResponse> => {
    const data = await api.delete<CartResponse>(`/cart/items/${productId}`);
    const normalized = normalizeCart(data) ?? {
      groups: [],
      item_count: 0,
      subtotal_cents: 0,
      tax_cents: 0,
      delivery_fee_cents: 0,
      total_cents: 0,
    };
    setCart(normalized);
    return normalized;
  }, []);

  const clearCart = useCallback(async () => {
    await api.delete('/cart');
    setCart({
      groups: [],
      item_count: 0,
      subtotal_cents: 0,
      tax_cents: 0,
      delivery_fee_cents: 0,
      total_cents: 0,
    });
  }, []);

  const itemCount = cart?.item_count ?? 0;

  const value = useMemo<CartContextValue>(
    () => ({ cart, loading, itemCount, refreshCart, addItem, updateItem, removeItem, clearCart }),
    [cart, loading, itemCount, refreshCart, addItem, updateItem, removeItem, clearCart],
  );

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart(): CartContextValue {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error('useCart must be used within CartProvider');
  return ctx;
}
