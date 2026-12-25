import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock, MapPin, RefreshCw, ShieldCheck } from 'lucide-react';
import { useCart } from '../context/CartContext';
import { api, ApiError } from '../services/api';
import type { OrderPreview, UserAddress } from '../types';

interface Props {
  preview: OrderPreview | null;
  addresses?: UserAddress[];
  activeAddress?: UserAddress | null;
  onOpenLocationModal?: () => void;
  onBack: () => void;
  onOrderPlaced: (orderId: string) => void;
}

export const ConfirmationPage: React.FC<Props> = ({
  preview,
  addresses = [],
  onOpenLocationModal,
  onBack,
  onOrderPlaced,
}) => {
  const { cart, refreshCart, generatePreview, setPreview } = useCart();
  const [confirmHighValue, setConfirmHighValue] = useState(false);
  const [placing, setPlacing] = useState(false);
  const [refreshingPreview, setRefreshingPreview] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Auto-refresh preview if the cart version changes while viewing confirmation
  useEffect(() => {
    if (!preview || !cart) return;
    if (cart.item_count === 0) {
      setPreview(null);
      return;
    }
    const itemsMatch =
      cart.items.length === preview.items.length &&
      cart.items.every(
        (ci, idx) =>
          ci.dish_id === preview.items[idx]?.dish_id &&
          ci.quantity === preview.items[idx]?.quantity &&
          (ci.notes || null) === (preview.items[idx]?.notes || null)
      );
    if (!itemsMatch) {
      setRefreshingPreview(true);
      void generatePreview(preview.delivery_address).finally(() => setRefreshingPreview(false));
    }
  }, [cart, preview, generatePreview, setPreview]);

  if (!preview) {
    return (
      <div className="mx-auto max-w-lg p-8 text-center">
        <p className="text-sm text-slate-600">No active order preview. Add items and click Preview Order.</p>
        <button
          type="button"
          onClick={onBack}
          className="mt-4 rounded-xl bg-brand-600 px-4 py-2 text-xs font-bold text-white"
        >
          Back to Genie
        </button>
      </div>
    );
  }

  const handleConfirm = async () => {
    setError(null);
    setPlacing(true);
    try {
      const order = await api.placeOrder(
        preview.confirmation_id,
        preview.requires_high_value_confirm && confirmHighValue
      );
      setPreview(null);
      await refreshCart();
      onOrderPlaced(order.order_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to place order');
    } finally {
      setPlacing(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl p-6">
      <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-brand-700">
            <ShieldCheck className="h-5 w-5" />
            <h1 className="text-lg font-bold text-slate-900">Confirm Your Order</h1>
          </div>
          {refreshingPreview && (
            <span className="inline-flex items-center gap-1 rounded-full bg-brand-50 px-2.5 py-1 text-[11px] font-semibold text-brand-700">
              <RefreshCw className="h-3 w-3 animate-spin" />
              Refreshing preview...
            </span>
          )}
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Confirmation ID: <code className="font-mono text-slate-700">{preview.confirmation_id}</code>
        </p>

        {error && (
          <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700">
            {error}
          </div>
        )}

        <div className="mt-5 grid gap-3 rounded-2xl bg-slate-50 p-4 text-xs sm:grid-cols-2">
          <div>
            <p className="font-bold text-slate-900">{preview.restaurant.name}</p>
            <p className="text-slate-500">
              {preview.restaurant.cuisine} • {preview.restaurant.city}
            </p>
          </div>
          <div className="space-y-1 text-slate-600">
            <p className="flex items-center gap-1.5">
              <MapPin className="h-3.5 w-3.5 text-brand-600" />
              <span>
                {preview.delivery_address}
                {preview.delivery_pin_code ? ` (PIN ${preview.delivery_pin_code})` : ''}
              </span>
            </p>
            <p className="flex items-center gap-1.5">
              <Clock className="h-3.5 w-3.5 text-brand-600" />
              {preview.eta_minutes} min ETA ({preview.distance_km} km)
            </p>
            {addresses.length > 0 && (
              <div className="pt-1">
                <select
                  value={preview.delivery_address_id || ''}
                  onChange={async (e) => {
                    const addrId = e.target.value;
                    if (!addrId) return;
                    setError(null);
                    setRefreshingPreview(true);
                    try {
                      await api.selectAddress(addrId);
                      const next = await generatePreview(undefined, { delivery_address_id: addrId });
                      if (!next) {
                        setError('This restaurant does not deliver to the selected address PIN code.');
                      }
                    } catch (err) {
                      setError(
                        err instanceof ApiError
                          ? err.message
                          : 'Restaurant does not deliver to the selected address.'
                      );
                    } finally {
                      setRefreshingPreview(false);
                    }
                  }}
                  className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] font-medium text-slate-700"
                >
                  <option value="">Switch saved delivery address...</option>
                  {addresses.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.address_type}: {a.area_locality} ({a.pin_code})
                    </option>
                  ))}
                </select>
              </div>
            )}
            {onOpenLocationModal && (
              <button
                type="button"
                onClick={onOpenLocationModal}
                className="text-[11px] font-bold text-brand-600 hover:underline"
              >
                + Add / Change Delivery Location
              </button>
            )}
          </div>
        </div>

        <div className="mt-5 divide-y divide-slate-100 rounded-2xl border border-slate-200">
          {preview.items.map((item) => (
            <div key={item.dish_id} className="flex items-center justify-between px-4 py-3 text-sm">
              <div>
                <p className="font-semibold text-slate-900">
                  {item.quantity}× {item.name}
                </p>
                <p className="text-[11px] text-slate-500">
                  {item.veg_type}
                  {item.jain_friendly ? ' • Jain' : ''} •{' '}
                  {item.allergens === null
                    ? 'Allergens: Unknown'
                    : item.allergens.length > 0
                    ? `Allergens: ${item.allergens.join(', ')}`
                    : 'Allergens: None listed'}
                </p>
                {item.notes && <p className="text-xs italic text-brand-700">Note: {item.notes}</p>}
              </div>
              <span className="font-bold text-slate-900">₹{item.line_total}</span>
            </div>
          ))}
        </div>

        <div className="mt-4 space-y-1.5 px-1 text-sm">
          <div className="flex justify-between text-slate-600">
            <span>Subtotal</span>
            <span>₹{preview.subtotal}</span>
          </div>
          <div className="flex justify-between text-slate-600">
            <span>Delivery Fee</span>
            <span>₹{preview.delivery_fee}</span>
          </div>
          <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-extrabold text-slate-900">
            <span>Total Payable</span>
            <span>₹{preview.total_amount}</span>
          </div>
        </div>

        {preview.warnings.length > 0 && (
          <div className="mt-4 space-y-2">
            {preview.warnings.map((w, i) => (
              <div
                key={i}
                className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900"
              >
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                <span>{w}</span>
              </div>
            ))}
          </div>
        )}

        {preview.requires_high_value_confirm && (
          <label className="mt-4 flex cursor-pointer items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-xs font-semibold text-amber-950">
            <input
              type="checkbox"
              checked={confirmHighValue}
              onChange={(e) => setConfirmHighValue(e.target.checked)}
              className="mt-0.5 rounded text-brand-600"
            />
            <span>
              I explicitly confirm placing this high-value order totaling ₹{preview.total_amount} (above ₹2,000).
            </span>
          </label>
        )}

        <div className="mt-6 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={onBack}
            className="rounded-xl border border-slate-300 px-4 py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-50"
          >
            Back
          </button>
          <button
            type="button"
            disabled={placing || (preview.requires_high_value_confirm && !confirmHighValue)}
            onClick={() => void handleConfirm()}
            className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <CheckCircle2 className="h-4 w-4" />
            {placing ? 'Placing Order...' : `Confirm & Place Order (₹${preview.total_amount})`}
          </button>
        </div>
      </div>
    </div>
  );
};

