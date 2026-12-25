import React, { useEffect, useState } from 'react';
import { Check, LocateFixed, Save, ShieldAlert, Trash2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { api, ApiError } from '../services/api';
import { CANONICAL_ALLERGENS, CITIES, type DietType } from '../types';

const CUISINE_OPTIONS = [
  'South Indian',
  'North Indian',
  'Biryani',
  'Chinese',
  'Street Food',
  'Healthy',
  'Desserts',
  'Seafood',
];

export const ProfilePage: React.FC = () => {
  const { user, updateProfile } = useAuth();
  const { refreshCart } = useCart();

  const [fullName, setFullName] = useState(user?.full_name || '');
  const [city, setCity] = useState(user?.city || 'Bengaluru');
  const [address, setAddress] = useState(user?.delivery_address || '');
  const [deliveryLat, setDeliveryLat] = useState<number | null>(user?.delivery_lat ?? null);
  const [deliveryLng, setDeliveryLng] = useState<number | null>(user?.delivery_lng ?? null);
  const [locating, setLocating] = useState(false);
  const [diet, setDiet] = useState<DietType>(user?.diet || 'veg');
  const [allergens, setAllergens] = useState<string[]>(user?.allergens || []);
  const [budget, setBudget] = useState(user?.default_budget ? String(user.default_budget) : '');
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Feature B: Saved Food Preferences (separate from profile safety rules)
  const [prefCuisines, setPrefCuisines] = useState<string[]>([]);
  const [prefSpice, setPrefSpice] = useState<string>('');
  const [prefBudgetMin, setPrefBudgetMin] = useState<string>('');
  const [prefBudgetMax, setPrefBudgetMax] = useState<string>('');
  const [prefFavDishes, setPrefFavDishes] = useState<string>('');
  const [prefStatus, setPrefStatus] = useState<string | null>(null);

  useEffect(() => {
    api
      .getPreferences()
      .then((res) => {
        const exp = res.explicit_preferences;
        setPrefCuisines(exp.preferred_cuisines || []);
        setPrefSpice(exp.preferred_spice_level !== null ? String(exp.preferred_spice_level) : '');
        setPrefBudgetMin(exp.preferred_budget_min !== null ? String(exp.preferred_budget_min) : '');
        setPrefBudgetMax(exp.preferred_budget_max !== null ? String(exp.preferred_budget_max) : '');
        setPrefFavDishes((exp.favorite_dishes || []).join(', '));
      })
      .catch(() => undefined);
  }, []);

  if (!user) return null;

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const toggleCuisine = (c: string) => {
    setPrefCuisines((prev) => (prev.includes(c) ? prev.filter((x) => x !== c) : [...prev, c]));
  };

  const handleSavePreferences = async () => {
    setPrefStatus(null);
    setError(null);
    const spiceVal = prefSpice !== '' ? Number(prefSpice) : null;
    const minVal = prefBudgetMin !== '' ? Number(prefBudgetMin) : null;
    const maxVal = prefBudgetMax !== '' ? Number(prefBudgetMax) : null;
    if (spiceVal !== null && (Number.isNaN(spiceVal) || spiceVal < 0 || spiceVal > 5)) {
      setError('Preferred spice level must be between 0 and 5.');
      return;
    }
    if (minVal !== null && minVal < 0) {
      setError('Minimum budget cannot be negative.');
      return;
    }
    if (maxVal !== null && maxVal <= 0) {
      setError('Maximum budget must be greater than 0.');
      return;
    }
    if (minVal !== null && maxVal !== null && minVal > maxVal) {
      setError('Minimum budget cannot exceed maximum budget.');
      return;
    }
    try {
      await api.updatePreferences({
        preferred_cuisines: prefCuisines,
        preferred_spice_level: spiceVal,
        preferred_budget_min: minVal,
        preferred_budget_max: maxVal,
        favorite_dishes: prefFavDishes
          .split(',')
          .map((d) => d.trim())
          .filter(Boolean),
      });
      setPrefStatus('Food preferences saved.');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to save food preferences');
    }
  };

  const handleDeletePreferences = async () => {
    setPrefStatus(null);
    setError(null);
    try {
      await api.deletePreferences();
      setPrefCuisines([]);
      setPrefSpice('');
      setPrefBudgetMin('');
      setPrefBudgetMax('');
      setPrefFavDishes('');
      setPrefStatus('Saved food preferences cleared.');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to clear food preferences');
    }
  };

  const handleUseCurrentGps = () => {
    if (!('geolocation' in navigator)) {
      setError('Geolocation is not supported in this browser.');
      return;
    }
    setLocating(true);
    setError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setDeliveryLat(Number(pos.coords.latitude.toFixed(6)));
        setDeliveryLng(Number(pos.coords.longitude.toFixed(6)));
        setLocating(false);
      },
      (geoErr) => {
        setLocating(false);
        setError(
          geoErr.code === 1
            ? 'Location permission denied. Please allow location access in your browser.'
            : 'Unable to fetch current GPS coordinates.'
        );
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(false);
    setError(null);
    try {
      await updateProfile({
        full_name: fullName,
        city,
        delivery_address: address,
        delivery_lat: deliveryLat,
        delivery_lng: deliveryLng,
        diet,
        allergens,
        default_budget: budget.trim() ? Number(budget) : null,
      });
      await refreshCart();
      setSaved(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to save profile');
    }
  };

  return (
    <div className="mx-auto max-w-2xl p-6">
      <h1 className="text-xl font-bold text-slate-900">Profile & Dietary Preferences</h1>
      <p className="mt-1 text-sm text-slate-500">
        All Twiggy Commerce API checks and MCP tools enforce these rules on the backend.
      </p>

      <form onSubmit={(e) => void handleSave(e)} className="mt-6 space-y-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">{error}</div>
        )}
        {saved && (
          <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs font-medium text-emerald-800">
            <Check className="h-4 w-4" /> Preferences saved and synced with your cart.
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Full Name</label>
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Email</label>
            <input
              type="text"
              disabled
              value={user.email}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm text-slate-500"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">City</label>
            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm focus:border-brand-500 focus:outline-none"
            >
              {CITIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Default Budget (₹)</label>
            <input
              type="number"
              min={50}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              placeholder="e.g. 500"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-brand-500 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <div className="mb-1 flex items-center justify-between gap-2">
            <label className="block text-xs font-semibold text-slate-700">Delivery Address</label>
            <button
              type="button"
              disabled={locating}
              onClick={handleUseCurrentGps}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
            >
              <LocateFixed className="h-3 w-3 text-brand-600" />
              {locating ? 'Detecting GPS...' : 'Use Current GPS'}
            </button>
          </div>
          <input
            type="text"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-brand-500 focus:outline-none"
          />
          {deliveryLat !== null && deliveryLng !== null && (
            <p className="mt-1 text-[11px] text-slate-400">
              GPS coordinates: {deliveryLat}, {deliveryLng}
            </p>
          )}
        </div>

        <div>
          <label className="mb-2 block text-xs font-semibold text-slate-700">Dietary Preference</label>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {(['veg', 'jain', 'eggetarian', 'nonveg'] as DietType[]).map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => setDiet(d)}
                className={`rounded-xl border px-3 py-2 text-xs font-semibold capitalize transition ${
                  diet === d
                    ? 'border-brand-500 bg-brand-50 text-brand-700'
                    : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                }`}
              >
                {d}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-700">
            <ShieldAlert className="h-3.5 w-3.5 text-rose-500" />
            Allergens (strictly blocked server-side)
          </label>
          <div className="flex flex-wrap gap-2">
            {CANONICAL_ALLERGENS.map((a) => {
              const active = allergens.includes(a);
              return (
                <button
                  key={a}
                  type="button"
                  onClick={() => toggleAllergen(a)}
                  className={`rounded-full border px-3 py-1.5 text-xs font-medium capitalize transition ${
                    active
                      ? 'border-rose-300 bg-rose-50 text-rose-700'
                      : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  {a.replace('_', ' ')}
                </button>
              );
            })}
          </div>
        </div>

        <button
          type="submit"
          className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-brand-700"
        >
          <Save className="h-4 w-4" />
          Save Preferences
        </button>
      </form>

      <div className="mt-6 space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-slate-900">Saved Food Preferences</h2>
            <p className="text-xs text-slate-500">
              Used for recommendations only — never overrides explicit requests or infers allergies.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void handleDeletePreferences()}
            className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1.5 text-xs font-semibold text-rose-600 hover:bg-rose-50"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Clear
          </button>
        </div>

        {prefStatus && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">
            {prefStatus}
          </div>
        )}

        <div>
          <label className="mb-1.5 block text-xs font-semibold text-slate-700">Preferred Cuisines</label>
          <div className="flex flex-wrap gap-2">
            {CUISINE_OPTIONS.map((c) => {
              const active = prefCuisines.includes(c);
              return (
                <button
                  key={c}
                  type="button"
                  onClick={() => toggleCuisine(c)}
                  className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                    active
                      ? 'border-brand-400 bg-brand-50 text-brand-700'
                      : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  {c}
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Spice Level (0–5)</label>
            <input
              type="number"
              min={0}
              max={5}
              value={prefSpice}
              onChange={(e) => setPrefSpice(e.target.value)}
              placeholder="0–5"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Budget Min (₹)</label>
            <input
              type="number"
              min={0}
              value={prefBudgetMin}
              onChange={(e) => setPrefBudgetMin(e.target.value)}
              placeholder="e.g. 150"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Budget Max (₹)</label>
            <input
              type="number"
              min={1}
              value={prefBudgetMax}
              onChange={(e) => setPrefBudgetMax(e.target.value)}
              placeholder="e.g. 400"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700">
            Favorite Dishes (comma-separated)
          </label>
          <input
            type="text"
            value={prefFavDishes}
            onChange={(e) => setPrefFavDishes(e.target.value)}
            placeholder="e.g. Masala Dosa, Paneer Tikka"
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-brand-500 focus:outline-none"
          />
        </div>

        <button
          type="button"
          onClick={() => void handleSavePreferences()}
          className="inline-flex items-center gap-2 rounded-xl border border-brand-600 px-4 py-2 text-xs font-bold text-brand-700 hover:bg-brand-50"
        >
          <Save className="h-3.5 w-3.5" />
          Save Food Preferences
        </button>
      </div>
    </div>
  );
};

