import React, { useState } from 'react';
import { Check, Clock, Flame, Plus, Star, Store } from 'lucide-react';
import { useCart } from '../context/CartContext';
import type { ToolTraceEntry } from '../types';
import { getDishImage, getLocalFallbackImage } from '../utils/foodImages';

interface StructuredDishCard {
  id: string;
  name: string;
  restaurantName: string;
  restaurantOpen: boolean;
  cuisine: string;
  price: number;
  rating: number;
  spiceLevel: number;
  vegType: string;
  jainFriendly: boolean;
  allergens: string[] | null;
  allergensKnown: boolean;
  prepMinutes: number;
  etaMinutes: number | null;
  isSafe: boolean;
  restrictionReason?: string | null;
}

function extractDishCards(toolCalls: ToolTraceEntry[]): StructuredDishCard[] {
  const seen = new Set<string>();
  const cards: StructuredDishCard[] = [];

  for (const tc of toolCalls) {
    if (tc.is_error || !tc.data || typeof tc.data !== 'object') continue;
    const data = tc.data as Record<string, unknown>;

    if (tc.name === 'get_menu' && Array.isArray(data.dishes)) {
      const rest = (data.restaurant || {}) as Record<string, unknown>;
      const restName = String(rest.name || 'Restaurant');
      const restOpen = rest.is_open !== false;
      const cuisine = String(rest.cuisine || '');
      const restEta = typeof rest.eta_minutes === 'number' ? rest.eta_minutes : null;

      for (const raw of data.dishes) {
        if (!raw || typeof raw !== 'object') continue;
        const d = raw as Record<string, unknown>;
        const id = String(d.id || '');
        if (!id || seen.has(id) || d.is_safe === false) continue;
        seen.add(id);
        const rawAllergens = Array.isArray(d.allergens) ? d.allergens.map(String) : null;
        cards.push({
          id,
          name: String(d.name || 'Dish'),
          restaurantName: restName,
          restaurantOpen: restOpen,
          cuisine,
          price: Number(d.price || 0),
          rating: Number(d.rating || 0),
          spiceLevel: Number(d.spice_level ?? 0),
          vegType: String(d.veg_type || 'veg'),
          jainFriendly: Boolean(d.jain_friendly),
          allergens: rawAllergens,
          allergensKnown: d.allergens_known !== false && rawAllergens !== null,
          prepMinutes: Number(d.prep_minutes || 15),
          etaMinutes: typeof d.eta_minutes === 'number' ? d.eta_minutes : restEta,
          isSafe: d.is_safe !== false,
          restrictionReason: typeof d.restriction_reason === 'string' ? d.restriction_reason : null,
        });
      }
    }

    if (tc.name === 'search_restaurants' && Array.isArray(data.restaurants)) {
      for (const rawRest of data.restaurants) {
        if (!rawRest || typeof rawRest !== 'object') continue;
        const r = rawRest as Record<string, unknown>;
        const restName = String(r.name || 'Restaurant');
        const restOpen = r.is_open !== false;
        const cuisine = String(r.cuisine || '');
        const restEta = typeof r.eta_minutes === 'number' ? r.eta_minutes : null;
        const matching = Array.isArray(r.matching_dishes) ? r.matching_dishes : [];

        for (const raw of matching) {
          if (!raw || typeof raw !== 'object') continue;
          const d = raw as Record<string, unknown>;
          const id = String(d.id || '');
          if (!id || seen.has(id) || d.is_safe === false) continue;
          seen.add(id);
          const rawAllergens = Array.isArray(d.allergens) ? d.allergens.map(String) : null;
          cards.push({
            id,
            name: String(d.name || 'Dish'),
            restaurantName: restName,
            restaurantOpen: restOpen,
            cuisine,
            price: Number(d.price || 0),
            rating: Number(d.rating || 0),
            spiceLevel: Number(d.spice_level ?? 0),
            vegType: String(d.veg_type || 'veg'),
            jainFriendly: Boolean(d.jain_friendly),
            allergens: rawAllergens,
            allergensKnown: d.allergens_known !== false && rawAllergens !== null,
            prepMinutes: Number(d.prep_minutes || 15),
            etaMinutes: typeof d.eta_minutes === 'number' ? d.eta_minutes : restEta,
            isSafe: d.is_safe !== false,
            restrictionReason: typeof d.restriction_reason === 'string' ? d.restriction_reason : null,
          });
        }
      }
    }
  }

  return cards.slice(0, 6);
}

interface Props {
  toolCalls: ToolTraceEntry[];
}

export const GenieSearchResults: React.FC<Props> = ({ toolCalls }) => {
  const { addItem } = useCart();
  const [addingId, setAddingId] = useState<string | null>(null);
  const [addedId, setAddedId] = useState<string | null>(null);

  const dishes = extractDishCards(toolCalls);
  if (dishes.length === 0) return null;

  const handleAdd = async (dishId: string) => {
    setAddingId(dishId);
    const ok = await addItem(dishId, 1);
    setAddingId(null);
    if (ok) {
      setAddedId(dishId);
      window.setTimeout(() => setAddedId((cur) => (cur === dishId ? null : cur)), 1500);
    }
  };

  return (
    <div className="mt-3">
      <p className="mb-2 text-[11px] font-bold uppercase tracking-wide text-slate-500">
        Matching Dishes from MCP
      </p>
      <div className="grid gap-2.5 sm:grid-cols-2">
        {dishes.map((dish) => (
          <div
            key={dish.id}
            className="flex flex-col justify-between overflow-hidden rounded-xl border border-slate-200 bg-slate-50/70 transition hover:border-brand-300 hover:bg-white"
          >
            <div className="flex gap-2.5 p-2.5">
              <img
                src={getDishImage(dish.name, dish.cuisine, dish.vegType)}
                alt={dish.name}
                onError={(e) => {
                  if (e.currentTarget.dataset.fallbackApplied) return;
                  e.currentTarget.dataset.fallbackApplied = '1';
                  e.currentTarget.src = getLocalFallbackImage(dish.cuisine, dish.id, dish.vegType);
                }}
                className="h-16 w-16 shrink-0 rounded-lg object-cover bg-slate-100"
                loading="lazy"
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-start justify-between gap-1.5">
                  <p className="truncate text-xs font-bold text-slate-900">{dish.name}</p>
                  <span className="shrink-0 text-xs font-extrabold text-brand-700">₹{dish.price}</span>
                </div>
                <p className="mt-0.5 flex items-center gap-1 truncate text-[11px] text-slate-500">
                  <Store className="h-3 w-3 shrink-0 text-slate-400" />
                  {dish.restaurantName}
                </p>
                <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[10px] text-slate-600">
                  <span className="rounded bg-slate-200/70 px-1.5 py-0.5 font-semibold uppercase">
                    {dish.jainFriendly ? 'Jain' : dish.vegType}
                  </span>
                  <span className="inline-flex items-center gap-0.5 font-semibold text-amber-700">
                    <Star className="h-2.5 w-2.5 fill-amber-400 text-amber-500" />
                    {dish.rating.toFixed(1)}
                  </span>
                  <span className="inline-flex items-center gap-0.5">
                    <Flame className="h-2.5 w-2.5 text-orange-500" />
                    Spice {dish.spiceLevel}/5
                  </span>
                  <span className="inline-flex items-center gap-0.5">
                    <Clock className="h-2.5 w-2.5 text-slate-400" />
                    {dish.etaMinutes ? `${dish.etaMinutes}m ETA` : `${dish.prepMinutes}m prep`}
                  </span>
                  {!dish.restaurantOpen && (
                    <span className="rounded bg-rose-100 px-1.5 py-0.5 font-semibold text-rose-700">
                      Closed
                    </span>
                  )}
                </div>
                <p className="mt-1 text-[10px] text-slate-500">
                  {!dish.allergensKnown
                    ? 'Allergens: Unknown (cannot verify safety)'
                    : dish.allergens && dish.allergens.length > 0
                    ? `Allergens: ${dish.allergens.join(', ')}`
                    : 'Allergens: None listed'}
                </p>
              </div>
            </div>
            <div className="border-t border-slate-100 bg-white px-2.5 py-1.5">
              <button
                type="button"
                disabled={addingId === dish.id || !dish.restaurantOpen || !dish.allergensKnown}
                onClick={() => void handleAdd(dish.id)}
                className={`inline-flex w-full items-center justify-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-bold transition ${
                  addedId === dish.id
                    ? 'bg-emerald-600 text-white'
                    : 'bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-50'
                }`}
              >
                {addedId === dish.id ? (
                  <>
                    <Check className="h-3 w-3" />
                    Added to Cart
                  </>
                ) : addingId === dish.id ? (
                  'Adding...'
                ) : (
                  <>
                    <Plus className="h-3 w-3" />
                    Add to Cart
                  </>
                )}
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
