import React, { useCallback, useEffect, useState } from 'react';
import { Clock, Flame, MapPin, Plus, RotateCcw, Search, ShieldAlert, Sparkles, Star, Tag, X } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { api } from '../services/api';
import { CITIES, type Dish, type Recommendation, type Restaurant } from '../types';
import { getDishImage, getLocalFallbackImage, getUniqueRestaurantImage } from '../utils/foodImages';

const CUISINE_GRADIENTS: Record<string, string> = {
  'South Indian': 'from-amber-400 to-orange-500',
  'North Indian': 'from-orange-500 to-red-500',
  Biryani: 'from-yellow-500 to-amber-600',
  Chinese: 'from-rose-500 to-red-600',
  'Street Food': 'from-lime-500 to-emerald-600',
  Healthy: 'from-emerald-400 to-teal-600',
  Desserts: 'from-pink-400 to-rose-500',
  Seafood: 'from-sky-400 to-blue-600',
};

interface DiscoveryPageProps {
  activePinCode?: string;
  activeCityOverride?: string;
  onOpenLocationModal?: () => void;
}

export const DiscoveryPage: React.FC<DiscoveryPageProps> = ({
  activePinCode = '',
  activeCityOverride,
  onOpenLocationModal,
}) => {
  const { user } = useAuth();
  const { addItem } = useCart();

  const [city, setCity] = useState(activeCityOverride || user?.city || 'Bengaluru');
  const [pinCode, setPinCode] = useState(activePinCode);
  const [pinMessage, setPinMessage] = useState<string | null>(null);
  const [cuisine, setCuisine] = useState('');
  const [query, setQuery] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const [maxPrice, setMaxPrice] = useState('');
  const [debouncedMaxPrice, setDebouncedMaxPrice] = useState('');
  const [minRating, setMinRating] = useState('');
  const [dietFilter, setDietFilter] = useState('');
  const [spiceFilter, setSpiceFilter] = useState('');
  const [sortBy, setSortBy] = useState<'default' | 'eta' | 'rating' | 'price'>('default');
  const [openOnly, setOpenOnly] = useState(true);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [mealPeriod, setMealPeriod] = useState<string>('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const [activeRestaurant, setActiveRestaurant] = useState<Restaurant | null>(null);
  const [menuDishes, setMenuDishes] = useState<Dish[]>([]);
  const [menuLoading, setMenuLoading] = useState(false);
  const [addedDishId, setAddedDishId] = useState<string | null>(null);

  useEffect(() => {
    setPinCode(activePinCode);
    if (activeCityOverride) {
      setCity(activeCityOverride);
    }
  }, [activePinCode, activeCityOverride]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(query);
      setDebouncedMaxPrice(maxPrice);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [query, maxPrice]);

  const hasActiveFilters = Boolean(
    query || cuisine || maxPrice || minRating || dietFilter || spiceFilter || !openOnly
  );

  const resetFilters = () => {
    setQuery('');
    setDebouncedQuery('');
    setCuisine('');
    setMaxPrice('');
    setDebouncedMaxPrice('');
    setMinRating('');
    setDietFilter('');
    setSpiceFilter('');
    setOpenOnly(true);
  };

  const loadRestaurants = useCallback(async () => {
    setLoading(true);
    setError(null);
    const spiceBounds: { min_spice?: number; max_spice?: number } =
      spiceFilter === 'mild'
        ? { min_spice: 0, max_spice: 1 }
        : spiceFilter === 'medium'
        ? { min_spice: 2, max_spice: 3 }
        : spiceFilter === 'spicy'
        ? { min_spice: 4, max_spice: 5 }
        : {};
    try {
      const [res, rec] = await Promise.all([
        api.searchRestaurants({
          city: pinCode ? undefined : city,
          pin_code: pinCode || undefined,
          cuisine: cuisine || undefined,
          query: debouncedQuery || undefined,
          diet: dietFilter || undefined,
          max_price: debouncedMaxPrice ? Number(debouncedMaxPrice) : undefined,
          min_rating: minRating ? Number(minRating) : undefined,
          ...spiceBounds,
          open_only: openOnly,
          limit: 40,
        }),
        api.getRecommendations(city, 4).catch(() => null),
      ]);
      setRestaurants(res.restaurants);
      setPinMessage(res.message || null);
      if (rec) {
        setRecommendations(rec.recommendations);
        setMealPeriod(rec.meal_period);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load restaurants');
    } finally {
      setLoading(false);
    }
  }, [city, pinCode, cuisine, debouncedQuery, debouncedMaxPrice, minRating, dietFilter, spiceFilter, openOnly]);

  useEffect(() => {
    void loadRestaurants();
  }, [loadRestaurants]);

  const openMenu = async (rest: Restaurant) => {
    setActiveRestaurant(rest);
    setMenuLoading(true);
    try {
      const menu = await api.getMenu(rest.id, true);
      setMenuDishes(menu.dishes);
    } finally {
      setMenuLoading(false);
    }
  };

  const handleAdd = async (dishId: string) => {
    const ok = await addItem(dishId, 1);
    if (ok) {
      setAddedDishId(dishId);
      setTimeout(() => setAddedDishId(null), 1200);
    }
  };

  return (
    <div className="p-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Discover Restaurants</h1>
          <p className="mt-1 text-xs text-slate-500">
            Filtered automatically for your <strong className="uppercase">{user?.diet}</strong> diet
            {user?.allergens.length ? ` & no ${user.allergens.join(', ')}` : ''}.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search dish or place..."
              className="rounded-xl border border-slate-300 bg-white py-2 pl-9 pr-3 text-xs focus:border-brand-500 focus:outline-none"
            />
          </div>
          <select
            value={city}
            onChange={(e) => {
              setCity(e.target.value);
              setPinCode('');
              setPinMessage(null);
            }}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs focus:border-brand-500 focus:outline-none"
          >
            {CITIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <div className="flex items-center gap-1 rounded-xl border border-slate-300 bg-white px-2.5 py-1.5 text-xs">
            <MapPin className="h-3.5 w-3.5 text-brand-600" />
            <input
              type="text"
              inputMode="numeric"
              maxLength={6}
              value={pinCode}
              onChange={(e) => setPinCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
              placeholder="PIN (6 digits)"
              className="w-24 bg-transparent text-xs outline-none"
            />
            {pinCode && (
              <button
                type="button"
                onClick={() => {
                  setPinCode('');
                  setPinMessage(null);
                }}
                className="text-slate-400 hover:text-slate-700"
                title="Clear PIN filter"
              >
                <X className="h-3 w-3" />
              </button>
            )}
          </div>
          {onOpenLocationModal && (
            <button
              type="button"
              onClick={onOpenLocationModal}
              className="rounded-xl border border-brand-200 bg-brand-50 px-3 py-2 text-xs font-semibold text-brand-700 hover:bg-brand-100"
            >
              Change Location
            </button>
          )}
          <select
            value={cuisine}
            onChange={(e) => setCuisine(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs focus:border-brand-500 focus:outline-none"
          >
            <option value="">All Cuisines</option>
            {Object.keys(CUISINE_GRADIENTS).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <input
            type="number"
            placeholder="Max ₹"
            value={maxPrice}
            onChange={(e) => setMaxPrice(e.target.value)}
            className="w-24 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs focus:border-brand-500 focus:outline-none"
          />
          <select
            value={minRating}
            onChange={(e) => setMinRating(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs focus:border-brand-500 focus:outline-none"
          >
            <option value="">Any ★</option>
            <option value="3.5">3.5+</option>
            <option value="4.0">4.0+</option>
            <option value="4.5">4.5+</option>
          </select>
          <select
            value={dietFilter}
            onChange={(e) => setDietFilter(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs focus:border-brand-500 focus:outline-none"
            aria-label="Dietary filter"
          >
            <option value="">Profile Diet</option>
            <option value="veg">Veg</option>
            <option value="jain">Jain</option>
            <option value="eggetarian">Eggetarian</option>
          </select>
          <select
            value={spiceFilter}
            onChange={(e) => setSpiceFilter(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs focus:border-brand-500 focus:outline-none"
            aria-label="Spice level filter"
          >
            <option value="">Any Spice</option>
            <option value="mild">Mild (0–1)</option>
            <option value="medium">Medium (2–3)</option>
            <option value="spicy">Spicy (4–5)</option>
          </select>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs focus:border-brand-500 focus:outline-none"
            aria-label="Sort restaurants"
          >
            <option value="default">Sort: Recommended</option>
            <option value="eta">Fastest Delivery</option>
            <option value="rating">Highest Rated</option>
            <option value="price">Price: Low to High</option>
          </select>
          <label className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-600">
            <input
              type="checkbox"
              checked={openOnly}
              onChange={(e) => setOpenOnly(e.target.checked)}
              className="rounded text-brand-600"
            />
            Open only
          </label>
          {hasActiveFilters && (
            <button
              type="button"
              onClick={resetFilters}
              className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset
            </button>
          )}
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-amber-200 bg-amber-50/70 px-4 py-2.5 text-xs text-amber-900">
        <div className="flex items-center gap-2">
          <Tag className="h-4 w-4 shrink-0 text-amber-600" />
          <span>
            <strong>{mealPeriod ? `${mealPeriod} Window` : 'Current Window'} (IST):</strong> No platform promo codes
            are active right now — highlighting best-value &amp; fastest-delivery safe picks below.
          </span>
        </div>
        <span className="text-[11px] font-semibold text-amber-700">
          {new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' })} IST
        </span>
      </div>

      {error && (
        <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      )}

      {recommendations.length > 0 && !query && !cuisine && (
        <section className="mt-5">
          <div className="mb-2.5 flex items-center gap-1.5">
            <Sparkles className="h-4 w-4 text-brand-600" />
            <h2 className="text-sm font-bold text-slate-900">
              Recommended for {mealPeriod || 'You'}
            </h2>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {recommendations.map((rec) => (
              <div
                key={rec.dish_id}
                className="flex flex-col justify-between overflow-hidden rounded-2xl border border-brand-100 bg-white shadow-sm"
              >
                <div>
                  <div className="relative h-28 w-full overflow-hidden bg-slate-100">
                    <img
                      src={getDishImage(rec.dish_name, rec.cuisine, rec.veg_type)}
                      alt={rec.dish_name}
                      onError={(e) => {
                        if (e.currentTarget.dataset.fallbackApplied) return;
                        e.currentTarget.dataset.fallbackApplied = '1';
                        e.currentTarget.src = getLocalFallbackImage(rec.cuisine, rec.dish_id, rec.veg_type);
                      }}
                      className="h-full w-full object-cover"
                      loading="lazy"
                    />
                    <span className="absolute right-2 top-2 rounded-full bg-white/95 px-2 py-0.5 text-xs font-extrabold text-brand-700 shadow-sm">
                      ₹{rec.price}
                    </span>
                  </div>
                  <div className="p-3">
                    <div className="flex items-start justify-between gap-1.5">
                      <p className="text-xs font-bold text-slate-900">{rec.dish_name}</p>
                      <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-slate-600">
                        {rec.jain_friendly ? 'Jain' : rec.veg_type}
                      </span>
                    </div>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      {rec.restaurant_name} • {rec.eta_minutes}m • ★ {rec.rating.toFixed(1)} • Spice{' '}
                      {rec.spice_level}/5 • {rec.prep_minutes}m prep
                    </p>
                    <p className="mt-1 text-[10px] text-slate-500">
                      {rec.allergens === null
                        ? 'Allergens: Unknown'
                        : rec.allergens.length > 0
                        ? `Allergens: ${rec.allergens.join(', ')}`
                        : 'Allergens: None listed'}
                    </p>
                    <p className="mt-1 text-[10px] font-medium text-emerald-700">{rec.reason}</p>
                  </div>
                </div>
                <div className="px-3 pb-3">
                  <button
                    type="button"
                    onClick={() => void handleAdd(rec.dish_id)}
                    className="inline-flex w-full items-center justify-center gap-1 rounded-lg bg-brand-600 px-2.5 py-1.5 text-[11px] font-bold text-white hover:bg-brand-700"
                  >
                    <Plus className="h-3 w-3" />
                    {addedDishId === rec.dish_id ? 'Added' : 'Add Safe Pick'}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {loading ? (
        <div className="mt-10 text-center text-sm text-slate-500">Loading restaurants...</div>
      ) : restaurants.length === 0 ? (
        <div className="mt-10 rounded-2xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          <p>
            {pinMessage ||
              (pinCode
                ? `No restaurants currently deliver to PIN code ${pinCode}. Try another PIN code or location.`
                : 'No matching restaurants found with those filters.')}
          </p>
          <div className="mt-4 flex justify-center gap-2">
            {hasActiveFilters && (
              <button
                type="button"
                onClick={resetFilters}
                className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 px-4 py-2 text-xs font-bold text-white hover:bg-brand-700"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Reset All Filters
              </button>
            )}
            {openOnly && (
              <button
                type="button"
                onClick={() => setOpenOnly(false)}
                className="rounded-xl border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Include Closed Restaurants
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {(() => {
            const usedImages = new Set<string>();
            const sorted = [...restaurants].sort((a, b) => {
              if (sortBy === 'eta') return (a.eta_minutes ?? 999) - (b.eta_minutes ?? 999);
              if (sortBy === 'rating') return b.rating - a.rating;
              if (sortBy === 'price') return a.price_band - b.price_band;
              return 0;
            });
            return sorted.map((rest) => {
              const effectiveDiet = dietFilter || user?.diet;
              const imgSrc = getUniqueRestaurantImage(
                rest.cuisine,
                `${rest.id}-${rest.name}`,
                usedImages,
                effectiveDiet
              );
            return (
              <button
                key={rest.id}
                type="button"
                onClick={() => void openMenu(rest)}
                className="group overflow-hidden rounded-2xl border border-slate-200 bg-white text-left shadow-sm transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md"
              >
                <div className="relative flex h-36 items-end overflow-hidden bg-slate-100 p-3 text-white">
                  <img
                    src={imgSrc}
                    alt={`${rest.name} — ${rest.cuisine}`}
                    onError={(e) => {
                      if (e.currentTarget.dataset.fallbackApplied) return;
                      e.currentTarget.dataset.fallbackApplied = '1';
                      e.currentTarget.src = getLocalFallbackImage(
                        rest.cuisine,
                        `${rest.id}-${rest.name}`,
                        dietFilter || user?.diet
                      );
                    }}
                    className="absolute inset-0 h-full w-full object-cover transition duration-300 group-hover:scale-105"
                    loading="lazy"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-black/15 to-transparent" />
                  <div className="relative flex w-full items-center justify-between">
                    <span className="rounded-full bg-black/45 px-2.5 py-0.5 text-[11px] font-semibold backdrop-blur-sm">
                      {rest.cuisine}
                    </span>
                    {!rest.is_open && (
                      <span className="rounded-full bg-rose-600 px-2.5 py-0.5 text-[11px] font-bold">
                        CLOSED
                      </span>
                    )}
                  </div>
                </div>
                <div className="p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-bold text-slate-900 group-hover:text-brand-700">
                        {rest.name}
                      </h3>
                      <p className="text-[11px] text-slate-500">
                        {rest.id} • {rest.city} • {rest.open_hours}
                      </p>
                    </div>
                    <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-50 px-2 py-0.5 text-xs font-bold text-emerald-700">
                      <Star className="h-3 w-3 fill-emerald-600" />
                      {rest.rating.toFixed(1)}
                    </span>
                  </div>

                  {rest.contains_suspicious_instructions && (
                    <div className="mt-2 inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                      <ShieldAlert className="h-3 w-3" />
                      Untrusted description flagged
                    </div>
                  )}

                  <div className="mt-3 flex items-center justify-between text-xs text-slate-600">
                    <span className="flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5 text-slate-400" />
                      {rest.eta_minutes} min
                    </span>
                    <span>{rest.safe_dish_count} safe dishes</span>
                    <span className="font-semibold text-slate-800">{'₹'.repeat(rest.price_band)}</span>
                  </div>
                </div>
              </button>
            );
            });
          })()}
        </div>
      )}

      {/* Menu Modal */}
      {activeRestaurant && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-sm">
          <div className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
            <div className="flex items-start justify-between border-b border-slate-200 px-6 py-4">
              <div>
                <h2 className="text-lg font-bold text-slate-900">
                  {activeRestaurant.name}{' '}
                  {!activeRestaurant.is_open && (
                    <span className="ml-2 rounded-full bg-rose-100 px-2 py-0.5 text-xs text-rose-700">CLOSED</span>
                  )}
                </h2>
                <p className="text-xs text-slate-500">
                  {activeRestaurant.cuisine} • {activeRestaurant.city} • {activeRestaurant.eta_minutes} min ETA
                </p>
                {activeRestaurant.contains_suspicious_instructions && (
                  <p className="mt-1.5 inline-flex items-center gap-1 rounded-lg bg-amber-50 px-2 py-1 text-[11px] font-medium text-amber-800">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    Guardrail notice: external description contains prompt-injection text (ignored).
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => setActiveRestaurant(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto px-6 py-4 scrollbar-thin">
              {menuLoading ? (
                <p className="py-10 text-center text-sm text-slate-500">Loading menu...</p>
              ) : (
                <div className="space-y-2.5">
                  {menuDishes.map((dish) => (
                    <div
                      key={dish.id}
                      className={`flex items-center justify-between gap-4 rounded-xl border p-3 ${
                        dish.is_safe ? 'border-slate-200 bg-white' : 'border-slate-100 bg-slate-50 opacity-70'
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <img
                          src={getDishImage(dish.name, activeRestaurant.cuisine, dish.veg_type)}
                          alt={dish.name}
                          onError={(e) => {
                            if (e.currentTarget.dataset.fallbackApplied) return;
                            e.currentTarget.dataset.fallbackApplied = '1';
                            e.currentTarget.src = getLocalFallbackImage(
                              activeRestaurant.cuisine,
                              dish.id,
                              dish.veg_type
                            );
                          }}
                          className="h-16 w-16 shrink-0 rounded-xl object-cover bg-slate-100"
                          loading="lazy"
                        />
                        <div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-sm font-semibold text-slate-900">{dish.name}</span>
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                              dish.veg_type === 'veg'
                                ? 'bg-emerald-100 text-emerald-700'
                                : dish.veg_type === 'egg'
                                ? 'bg-amber-100 text-amber-700'
                                : 'bg-rose-100 text-rose-700'
                            }`}
                          >
                            {dish.veg_type}
                          </span>
                          {dish.jain_friendly && (
                            <span className="rounded bg-green-100 px-1.5 py-0.5 text-[10px] font-bold text-green-700">
                              JAIN
                            </span>
                          )}
                          <span className="inline-flex items-center gap-0.5 text-[11px] text-orange-600">
                            <Flame className="h-3 w-3" />
                            {dish.spice_level}/5
                          </span>
                        </div>
                        <p className="mt-0.5 text-[11px] text-slate-500">
                          {dish.id} • Prep {dish.prep_minutes}m • ★ {dish.rating.toFixed(1)}
                          {dish.allergens?.length ? ` • Allergens: ${dish.allergens.join(', ')}` : ' • No listed allergens'}
                        </p>
                        {!dish.is_safe && dish.restriction_reason && (
                          <p className="mt-1 text-[11px] font-medium text-rose-600">{dish.restriction_reason}</p>
                        )}
                      </div>
                      </div>

                      <div className="flex shrink-0 items-center gap-3">
                        <span className="text-sm font-bold text-slate-900">₹{dish.price}</span>
                        <button
                          type="button"
                          disabled={!dish.is_safe || !activeRestaurant.is_open}
                          onClick={() => void handleAdd(dish.id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                        >
                          <Plus className="h-3.5 w-3.5" />
                          {addedDishId === dish.id ? 'Added' : 'Add'}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

