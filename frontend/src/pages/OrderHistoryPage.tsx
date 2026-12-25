import React, { useEffect, useState } from 'react';
import { Check, ChevronRight, Clock, Receipt, RotateCcw, XCircle } from 'lucide-react';
import { useCart } from '../context/CartContext';
import { api, ApiError } from '../services/api';
import type { Order } from '../types';

interface Props {
  onTrackOrder: (orderId: string) => void;
}

export const OrderHistoryPage: React.FC<Props> = ({ onTrackOrder }) => {
  const { refreshCart } = useCart();
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reorderingId, setReorderingId] = useState<string | null>(null);
  const [reorderedId, setReorderedId] = useState<string | null>(null);
  const [reorderNotice, setReorderNotice] = useState<string | null>(null);
  const [cancellingId, setCancellingId] = useState<string | null>(null);

  useEffect(() => {
    api
      .listOrders()
      .then((list) => setOrders(list))
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load orders'))
      .finally(() => setLoading(false));
  }, []);

  const handleReorder = async (order: Order) => {
    setError(null);
    setReorderNotice(null);
    setReorderingId(order.order_id);
    try {
      const [rest, menu] = await Promise.all([
        api.getRestaurant(order.restaurant_id),
        api.getMenu(order.restaurant_id, true),
      ]);
      if (!rest.is_open) {
        setError(`'${rest.name}' is currently closed and cannot accept reorders.`);
        return;
      }
      const dishMap = new Map(menu.dishes.map((d) => [d.id, d]));
      const priceChanges: string[] = [];
      for (const item of order.items) {
        const liveDish = dishMap.get(item.dish_id);
        if (!liveDish) {
          setError(`'${item.name}' is no longer available on the menu.`);
          return;
        }
        if (!liveDish.is_safe) {
          setError(
            liveDish.restriction_reason ||
              `'${item.name}' violates your current dietary or allergen profile.`
          );
          return;
        }
        if (liveDish.price !== item.unit_price) {
          priceChanges.push(`${item.name} (₹${item.unit_price} → ₹${liveDish.price})`);
        }
      }

      for (let i = 0; i < order.items.length; i += 1) {
        const item = order.items[i];
        await api.addToCart(item.dish_id, item.quantity, item.notes || undefined, i === 0);
      }
      await refreshCart();
      if (priceChanges.length > 0) {
        setReorderNotice(`Reordered with updated menu prices: ${priceChanges.join(', ')}`);
      }
      setReorderedId(order.order_id);
      window.setTimeout(() => setReorderedId((cur) => (cur === order.order_id ? null : cur)), 2000);
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : 'Unable to reorder');
    } finally {
      setReorderingId(null);
    }
  };

  const handleCancel = async (orderId: string) => {
    setError(null);
    setCancellingId(orderId);
    try {
      const updated = await api.cancelOrder(orderId, 'Cancelled from order history');
      setOrders((prev) => prev.map((o) => (o.order_id === orderId ? updated : o)));
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : 'Unable to cancel order');
    } finally {
      setCancellingId(null);
    }
  };

  return (
    <div className="mx-auto max-w-3xl p-6">
      <h1 className="text-xl font-bold text-slate-900">Order History</h1>
      <p className="mt-1 text-xs text-slate-500">Click any order to view live SSE status updates.</p>

      {error && (
        <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      )}

      {reorderNotice && (
        <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-800">
          {reorderNotice}
        </div>
      )}

      {loading ? (
        <div className="mt-8 text-center text-sm text-slate-500">Loading orders...</div>
      ) : orders.length === 0 ? (
        <div className="mt-8 rounded-2xl border border-slate-200 bg-white p-10 text-center">
          <Receipt className="mx-auto h-8 w-8 text-slate-300" />
          <p className="mt-2 text-sm font-semibold text-slate-700">No orders yet</p>
          <p className="mt-1 text-xs text-slate-500">Ask Genie to place your first safe order!</p>
        </div>
      ) : (
        <div className="mt-5 space-y-6">
          {(
            [
              {
                title: 'Active Orders',
                list: orders.filter((o) => o.status !== 'DELIVERED' && o.status !== 'CANCELLED'),
              },
              {
                title: 'Past Orders',
                list: orders.filter((o) => o.status === 'DELIVERED' || o.status === 'CANCELLED'),
              },
            ] as const
          )
            .filter((section) => section.list.length > 0)
            .map((section) => (
              <section key={section.title} className="space-y-3">
                <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  {section.title} ({section.list.length})
                </h2>
                {section.list.map((order) => (
                  <div
                    key={order.order_id}
                    className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition hover:border-brand-300"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <button
                        type="button"
                        onClick={() => onTrackOrder(order.order_id)}
                        className="min-w-0 flex-1 text-left"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-bold text-slate-900">{order.restaurant_name}</span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                              order.status === 'CANCELLED'
                                ? 'bg-rose-100 text-rose-700'
                                : order.status === 'DELIVERED'
                                ? 'bg-emerald-100 text-emerald-700'
                                : 'bg-brand-100 text-brand-700'
                            }`}
                          >
                            {order.status.replace(/_/g, ' ')}
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-slate-500">
                          {order.order_id} • {order.items.map((i) => `${i.quantity}× ${i.name}`).join(', ')}
                        </p>
                        <p className="mt-1 flex items-center gap-1 text-[11px] text-slate-400">
                          <Clock className="h-3 w-3" />
                          {new Date(order.placed_at).toLocaleString()}
                        </p>
                      </button>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-extrabold text-slate-900">₹{order.total_amount}</span>
                        <button
                          type="button"
                          onClick={() => onTrackOrder(order.order_id)}
                          className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                          aria-label={`Track ${order.order_id}`}
                        >
                          <ChevronRight className="h-4 w-4" />
                        </button>
                      </div>
                    </div>

                    <div className="mt-3 flex flex-wrap items-center justify-end gap-2 border-t border-slate-100 pt-2.5">
                      {order.can_cancel && (
                        <button
                          type="button"
                          disabled={cancellingId === order.order_id}
                          onClick={() => void handleCancel(order.order_id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                        >
                          <XCircle className="h-3 w-3" />
                          {cancellingId === order.order_id ? 'Cancelling...' : 'Cancel Order'}
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={reorderingId === order.order_id}
                        onClick={() => void handleReorder(order)}
                        className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-semibold transition ${
                          reorderedId === order.order_id
                            ? 'bg-emerald-600 text-white'
                            : 'border border-brand-200 bg-brand-50 text-brand-700 hover:bg-brand-100 disabled:opacity-50'
                        }`}
                      >
                        {reorderedId === order.order_id ? (
                          <>
                            <Check className="h-3 w-3" />
                            Added to Cart
                          </>
                        ) : (
                          <>
                            <RotateCcw className="h-3 w-3" />
                            {reorderingId === order.order_id ? 'Checking...' : 'Reorder'}
                          </>
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => onTrackOrder(order.order_id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        Track
                      </button>
                    </div>
                  </div>
                ))}
              </section>
            ))}
        </div>
      )}
    </div>
  );
};

