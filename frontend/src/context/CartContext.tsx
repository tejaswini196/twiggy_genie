import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api, ApiError } from '../services/api';
import type { Cart, OrderPreview } from '../types';
import { useAuth } from './AuthContext';

interface CartContextValue {
  cart: Cart | null;
  preview: OrderPreview | null;
  error: string | null;
  clearError: () => void;
  refreshCart: () => Promise<void>;
  addItem: (dishId: string, quantity?: number, notes?: string, replaceCart?: boolean) => Promise<boolean>;
  updateItem: (dishId: string, quantity: number, notes?: string) => Promise<void>;
  removeItem: (dishId: string) => Promise<void>;
  clearCart: () => Promise<void>;
  generatePreview: (
    deliveryAddress?: string,
    options?: { delivery_pin_code?: string; delivery_address_id?: string }
  ) => Promise<OrderPreview | null>;
  setPreview: (p: OrderPreview | null) => void;
}

const CartContext = createContext<CartContextValue | null>(null);

export const CartProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth();
  const [cart, setCart] = useState<Cart | null>(null);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refreshCart = useCallback(async () => {
    if (!user) {
      setCart(null);
      setPreview(null);
      return;
    }
    try {
      const next = await api.getCart();
      setCart(next);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Failed to load cart');
    }
  }, [user]);

  useEffect(() => {
    void refreshCart();
  }, [refreshCart]);

  const addItem = async (dishId: string, quantity = 1, notes?: string, replaceCart = false): Promise<boolean> => {
    setError(null);
    try {
      const updated = await api.addToCart(dishId, quantity, notes, replaceCart);
      setCart(updated);
      setPreview(null);
      return true;
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not add item to cart');
      return false;
    }
  };

  const updateItem = async (dishId: string, quantity: number, notes?: string) => {
    setError(null);
    try {
      const updated = await api.updateCartItem(dishId, quantity, notes);
      setCart(updated);
      setPreview(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not update item');
    }
  };

  const removeItem = async (dishId: string) => {
    setError(null);
    try {
      const updated = await api.removeCartItem(dishId);
      setCart(updated);
      setPreview(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not remove item');
    }
  };

  const clearCart = async () => {
    setError(null);
    try {
      const updated = await api.clearCart();
      setCart(updated);
      setPreview(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not clear cart');
    }
  };

  const generatePreview = async (
    deliveryAddress?: string,
    options?: { delivery_pin_code?: string; delivery_address_id?: string }
  ): Promise<OrderPreview | null> => {
    setError(null);
    try {
      const p = await api.previewOrder(deliveryAddress, options);
      setPreview(p);
      return p;
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not preview order');
      return null;
    }
  };

  return (
    <CartContext.Provider
      value={{
        cart,
        preview,
        error,
        clearError: () => setError(null),
        refreshCart,
        addItem,
        updateItem,
        removeItem,
        clearCart,
        generatePreview,
        setPreview,
      }}
    >
      {children}
    </CartContext.Provider>
  );
};

export function useCart(): CartContextValue {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error('useCart must be used inside CartProvider');
  return ctx;
}

