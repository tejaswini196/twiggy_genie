import React, { useState } from 'react';
import { AlertTriangle, Check, Clock, MessageSquarePlus, Minus, Plus, ShoppingBag, Trash2, X } from 'lucide-react';
import { useCart } from '../context/CartContext';
import { getDishImage, getLocalFallbackImage } from '../utils/foodImages';

const QUICK_NOTES = ['Low spicy', 'Medium spicy', 'No onion/garlic', 'Extra crispy'];

interface Props {
  onProceedToConfirm: () => void;
}

export const CartPanel: React.FC<Props> = ({ onProceedToConfirm }) => {
  const { cart, error, clearError, updateItem, removeItem, clearCart, generatePreview } = useCart();
  const [editingNoteDishId, setEditingNoteDishId] = useState<string | null>(null);
  const [noteDraft, setNoteDraft] = useState('');

  const startEditNote = (dishId: string, existingNotes?: string | null) => {
    setEditingNoteDishId(dishId);
    setNoteDraft(existingNotes || '');
  };

  const saveNote = async (dishId: string, quantity: number) => {
    await updateItem(dishId, quantity, noteDraft.trim());
    setEditingNoteDishId(null);
  };

  const handlePreview = async () => {
    const p = await generatePreview();
    if (p) onProceedToConfirm();
  };

  return (
    <aside className="flex h-full flex-col border-l border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3.5">
        <div className="flex items-center gap-2">
          <ShoppingBag className="h-4.5 w-4.5 text-brand-600" />
          <h2 className="text-sm font-bold text-slate-900">Your Cart</h2>
          {cart && cart.item_count > 0 && (
            <span className="rounded-full bg-brand-100 px-2 py-0.5 text-xs font-semibold text-brand-700">
              {cart.item_count}
            </span>
          )}
        </div>
        {cart && cart.items.length > 0 && (
          <button
            type="button"
            onClick={() => void clearCart()}
            className="text-xs font-medium text-slate-500 hover:text-rose-600"
          >
            Clear
          </button>
        )}
      </div>

      {error && (
        <div className="mx-3 mt-3 flex items-start justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
          <span>{error}</span>
          <button type="button" onClick={clearError} className="font-bold hover:text-rose-950">
            ×
          </button>
        </div>
      )}

      {!cart || cart.items.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
          <div className="mb-3 rounded-2xl bg-slate-100 p-4 text-slate-400">
            <ShoppingBag className="h-8 w-8" />
          </div>
          <p className="text-sm font-semibold text-slate-700">Your cart is empty</p>
          <p className="mt-1 text-xs text-slate-500">
            Ask Genie to find dishes or browse restaurants to add items safely.
          </p>
        </div>
      ) : (
        <>
          <div className="flex-1 overflow-y-auto px-4 py-3 scrollbar-thin">
            {cart.restaurant && (
              <div className="mb-3 rounded-xl bg-slate-50 p-3">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-bold text-slate-900">{cart.restaurant.name}</p>
                  {!cart.restaurant.is_open && (
                    <span className="rounded-full bg-rose-100 px-2 py-0.5 text-[10px] font-bold text-rose-700">
                      Closed
                    </span>
                  )}
                </div>
                <div className="mt-1 flex items-center gap-2 text-[11px] text-slate-500">
                  <span>{cart.restaurant.cuisine}</span>
                  <span>•</span>
                  <span className="flex items-center gap-1">
                    <Clock className="h-3 w-3" />
                    {cart.eta_minutes} min ETA
                  </span>
                </div>
              </div>
            )}

            <div className="space-y-2.5">
              {cart.items.map((item) => (
                <div key={item.dish_id} className="rounded-xl border border-slate-200 p-3">
                  <div className="flex items-start justify-between gap-2.5">
                    <img
                      src={getDishImage(item.name, cart.restaurant?.cuisine || '', item.veg_type)}
                      alt={item.name}
                      onError={(e) => {
                        if (e.currentTarget.dataset.fallbackApplied) return;
                        e.currentTarget.dataset.fallbackApplied = '1';
                        e.currentTarget.src = getLocalFallbackImage(
                          cart.restaurant?.cuisine || '',
                          item.dish_id,
                          item.veg_type
                        );
                      }}
                      className="h-12 w-12 shrink-0 rounded-lg object-cover bg-slate-100"
                      loading="lazy"
                    />
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-semibold text-slate-900">{item.name}</p>
                      <p className="mt-0.5 text-[11px] text-slate-500">
                        ₹{item.unit_price} each • {item.veg_type}
                        {item.jain_friendly ? ' • Jain' : ''}
                      </p>
                      {item.allergens && item.allergens.length > 0 && (
                        <p className="mt-0.5 text-[10px] text-slate-500">
                          Allergens: {item.allergens.join(', ')}
                        </p>
                      )}
                      {item.notes && editingNoteDishId !== item.dish_id && (
                        <p className="mt-1 text-[11px] italic text-brand-700">Note: {item.notes}</p>
                      )}
                      {editingNoteDishId !== item.dish_id && (
                        <button
                          type="button"
                          onClick={() => startEditNote(item.dish_id, item.notes)}
                          className="mt-1 inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 hover:text-brand-600"
                        >
                          <MessageSquarePlus className="h-3 w-3" />
                          {item.notes ? 'Edit restaurant note' : 'Add note (e.g. low spicy)'}
                        </button>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => void removeItem(item.dish_id)}
                      className="text-slate-400 hover:text-rose-600"
                      aria-label={`Remove ${item.name}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>

                  <div className="mt-2.5 flex items-center justify-between">
                    <div className="inline-flex items-center rounded-lg border border-slate-200 bg-slate-50">
                      <button
                        type="button"
                        onClick={() => void updateItem(item.dish_id, item.quantity - 1)}
                        className="px-2 py-1 text-slate-600 hover:text-slate-900"
                      >
                        <Minus className="h-3 w-3" />
                      </button>
                      <span className="min-w-[24px] text-center text-xs font-semibold">{item.quantity}</span>
                      <button
                        type="button"
                        onClick={() => void updateItem(item.dish_id, item.quantity + 1)}
                        className="px-2 py-1 text-slate-600 hover:text-slate-900"
                      >
                        <Plus className="h-3 w-3" />
                      </button>
                    </div>
                    <span className="text-xs font-bold text-slate-900">₹{item.line_total}</span>
                  </div>

                  {editingNoteDishId === item.dish_id && (
                    <div className="mt-2.5 rounded-lg border border-slate-200 bg-slate-50 p-2">
                      <div className="mb-1.5 flex flex-wrap gap-1">
                        {QUICK_NOTES.map((preset) => (
                          <button
                            key={preset}
                            type="button"
                            onClick={() => setNoteDraft(preset)}
                            className="rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-medium text-slate-600 hover:border-brand-300 hover:text-brand-700"
                          >
                            {preset}
                          </button>
                        ))}
                      </div>
                      <div className="flex items-center gap-1.5">
                        <input
                          type="text"
                          value={noteDraft}
                          onChange={(e) => setNoteDraft(e.target.value)}
                          placeholder="Instructions for restaurant..."
                          maxLength={200}
                          className="flex-1 rounded-md border border-slate-300 bg-white px-2 py-1 text-xs focus:border-brand-500 focus:outline-none"
                        />
                        <button
                          type="button"
                          onClick={() => void saveNote(item.dish_id, item.quantity)}
                          className="rounded-md bg-brand-600 p-1.5 text-white hover:bg-brand-700"
                          title="Save note"
                        >
                          <Check className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingNoteDishId(null)}
                          className="rounded-md border border-slate-200 bg-white p-1.5 text-slate-500 hover:bg-slate-100"
                          title="Cancel"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>

            {cart.warnings.length > 0 && (
              <div className="mt-3 space-y-1.5">
                {cart.warnings.map((w, idx) => (
                  <div
                    key={idx}
                    className="flex items-start gap-1.5 rounded-lg border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900"
                  >
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="border-t border-slate-200 bg-slate-50 p-4">
            <div className="space-y-1.5 text-xs">
              <div className="flex justify-between text-slate-600">
                <span>Subtotal</span>
                <span>₹{cart.subtotal}</span>
              </div>
              <div className="flex justify-between text-slate-600">
                <span>Delivery fee</span>
                <span>₹{cart.delivery_fee}</span>
              </div>
              <div className="flex justify-between border-t border-slate-200 pt-2 text-sm font-bold text-slate-900">
                <span>Total</span>
                <span>₹{cart.total_amount}</span>
              </div>
            </div>

            <button
              type="button"
              disabled={!cart.restaurant?.is_open}
              onClick={() => void handlePreview()}
              className="mt-3.5 w-full rounded-xl bg-brand-600 px-4 py-2.5 text-xs font-bold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-50"
            >
              {cart.restaurant?.is_open ? 'Preview Order & Confirm' : 'Restaurant Closed'}
            </button>
          </div>
        </>
      )}
    </aside>
  );
};

