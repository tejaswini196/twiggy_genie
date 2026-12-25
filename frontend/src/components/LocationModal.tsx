import React, { useEffect, useState } from 'react';
import {
  Briefcase,
  Check,
  Crosshair,
  Home,
  Loader2,
  MapPin,
  Navigation,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import { CITIES, type AddressType, type PinLocalityItem, type UserAddress } from '../types';

interface LocationModalProps {
  open: boolean;
  onClose: () => void;
  addresses: UserAddress[];
  activeAddress: UserAddress | null;
  onAddressesChanged: (addresses: UserAddress[], active: UserAddress | null) => void;
  onQuickLocationSelected?: (loc: { city: string; pinCode?: string; area?: string }) => void;
}

const QUICK_PIN_PRESETS = [
  { city: 'Bengaluru', pin: '560001', label: 'MG Road, Bengaluru' },
  { city: 'Bengaluru', pin: '560034', label: 'Koramangala, Bengaluru' },
  { city: 'Hyderabad', pin: '500032', label: 'Gachibowli, Hyderabad' },
  { city: 'Hyderabad', pin: '500034', label: 'Banjara Hills, Hyderabad' },
  { city: 'Mumbai', pin: '400001', label: 'Fort, Mumbai' },
  { city: 'Delhi', pin: '110001', label: 'Connaught Place, Delhi' },
  { city: 'Pune', pin: '411001', label: 'Camp, Pune' },
  { city: 'Chennai', pin: '600001', label: 'George Town, Chennai' },
];

export const LocationModal: React.FC<LocationModalProps> = ({
  open,
  onClose,
  addresses,
  activeAddress,
  onAddressesChanged,
  onQuickLocationSelected,
}) => {
  const [mode, setMode] = useState<'select' | 'add'>('select');
  const [searchQuery, setSearchQuery] = useState('');
  const [pinInput, setPinInput] = useState('');
  const [pinLoading, setPinLoading] = useState(false);
  const [pinError, setPinError] = useState<string | null>(null);
  const [localities, setLocalities] = useState<PinLocalityItem[]>([]);
  const [gpsLoading, setGpsLoading] = useState(false);
  const [gpsError, setGpsError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Full address form state
  const [recipientName, setRecipientName] = useState('');
  const [mobileNumber, setMobileNumber] = useState('');
  const [pinCode, setPinCode] = useState('');
  const [stateName, setStateName] = useState('');
  const [city, setCity] = useState('');
  const [areaLocality, setAreaLocality] = useState('');
  const [houseFlatNo, setHouseFlatNo] = useState('');
  const [buildingStreet, setBuildingStreet] = useState('');
  const [landmark, setLandmark] = useState('');
  const [addressType, setAddressType] = useState<AddressType>('Home');
  const [coords, setCoords] = useState<{ lat: number; lng: number } | null>(null);

  useEffect(() => {
    if (open) {
      setMode('select');
      setFormError(null);
      setPinError(null);
      setGpsError(null);
    }
  }, [open]);

  if (!open) return null;

  const handleLookupPin = async (pinOverride?: string) => {
    const target = (pinOverride ?? pinInput).trim();
    setPinError(null);
    if (!/^\d{6}$/.test(target)) {
      setPinError('Please enter a valid 6-digit Indian PIN code.');
      setLocalities([]);
      return;
    }
    setPinLoading(true);
    try {
      const res = await api.lookupPincode(target);
      setPinCode(res.pin_code);
      if (!res.found || res.localities.length === 0) {
        setLocalities([]);
        setPinError(
          res.message ||
            `No post office found for PIN ${target}. You can still enter your address manually below.`
        );
        setMode('add');
        return;
      }
      setLocalities(res.localities);
      setCity(res.city || res.localities[0].city);
      setStateName(res.state || res.localities[0].state);
      setAreaLocality(res.localities[0].name);
      setMode('add');
    } catch (err) {
      setPinError(err instanceof Error ? err.message : 'Unable to look up PIN code.');
    } finally {
      setPinLoading(false);
    }
  };

  const handleUseCurrentLocation = () => {
    setGpsError(null);
    if (!navigator.geolocation) {
      setGpsError('Browser GPS is not supported. Please enter a PIN code or address manually.');
      return;
    }
    setGpsLoading(true);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        try {
          const rev = await api.reverseGeocode(pos.coords.latitude, pos.coords.longitude);
          setCoords({ lat: rev.lat, lng: rev.lng });
          setCity(rev.city);
          setStateName(rev.state);
          setAreaLocality(rev.area_locality);
          if (rev.pin_code) {
            setPinCode(rev.pin_code);
            setPinInput(rev.pin_code);
            const lookup = await api.lookupPincode(rev.pin_code);
            if (lookup.found) setLocalities(lookup.localities);
          }
          onQuickLocationSelected?.({
            city: rev.city,
            pinCode: rev.pin_code || undefined,
            area: rev.area_locality,
          });
          setMode('add');
        } catch (err) {
          setGpsError(err instanceof Error ? err.message : 'Could not resolve GPS location.');
        } finally {
          setGpsLoading(false);
        }
      },
      () => {
        setGpsLoading(false);
        setGpsError(
          'Location permission denied or unavailable. You can search by city or enter your 6-digit PIN code instead.'
        );
      },
      { enableHighAccuracy: false, timeout: 6000 }
    );
  };

  const handleSelectSaved = async (addr: UserAddress) => {
    try {
      const selected = await api.selectAddress(addr.id);
      const updated = await api.listAddresses();
      onAddressesChanged(updated, selected);
      onQuickLocationSelected?.({
        city: selected.city,
        pinCode: selected.pin_code,
        area: selected.area_locality,
      });
      onClose();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to select address.');
    }
  };

  const handleDeleteSaved = async (id: string) => {
    try {
      await api.deleteAddress(id);
      const updated = await api.listAddresses();
      const nextActive = updated.find((a) => a.is_default) || updated[0] || null;
      onAddressesChanged(updated, nextActive);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to delete address.');
    }
  };

  const handleSaveAddress = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!/^\d{6}$/.test(pinCode.trim())) {
      setFormError('PIN code must be a valid 6-digit Indian PIN code.');
      return;
    }
    if (!/^[6-9]\d{9}$/.test(mobileNumber.replace(/\D/g, '').slice(-10))) {
      setFormError('Please enter a valid 10-digit Indian mobile number.');
      return;
    }
    setSaving(true);
    try {
      const created = await api.createAddress({
        recipient_name: recipientName.trim(),
        mobile_number: mobileNumber.replace(/\D/g, '').slice(-10),
        pin_code: pinCode.trim(),
        state: stateName.trim(),
        city: city.trim(),
        area_locality: areaLocality.trim(),
        house_flat_no: houseFlatNo.trim(),
        building_street: buildingStreet.trim(),
        landmark: landmark.trim() || null,
        address_type: addressType,
        lat: coords?.lat ?? null,
        lng: coords?.lng ?? null,
        is_default: true,
      });
      const updated = await api.listAddresses();
      onAddressesChanged(updated, created);
      onQuickLocationSelected?.({
        city: created.city,
        pinCode: created.pin_code,
        area: created.area_locality,
      });
      onClose();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Could not save address.');
    } finally {
      setSaving(false);
    }
  };

  const filteredPresets = QUICK_PIN_PRESETS.filter(
    (p) =>
      !searchQuery.trim() ||
      p.label.toLowerCase().includes(searchQuery.toLowerCase()) ||
      p.pin.includes(searchQuery.trim()) ||
      p.city.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const iconForType = (t: string) => {
    if (t === 'Home') return <Home className="h-3.5 w-3.5" />;
    if (t === 'Work') return <Briefcase className="h-3.5 w-3.5" />;
    return <MapPin className="h-3.5 w-3.5" />;
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-3 sm:p-4">
      <div className="flex max-h-[90vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
              <MapPin className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-sm font-bold text-slate-900">Select Delivery Location</h2>
              <p className="text-[11px] text-slate-500">
                Choose GPS, search a locality, or enter a 6-digit Indian PIN code
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
            aria-label="Close location modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {/* Top 3 Action Cards */}
          <div className="grid gap-2.5 sm:grid-cols-2">
            <button
              type="button"
              onClick={handleUseCurrentLocation}
              disabled={gpsLoading}
              className="flex items-center gap-3 rounded-xl border border-brand-200 bg-brand-50/70 px-3.5 py-3 text-left transition hover:bg-brand-50 disabled:opacity-60"
            >
              {gpsLoading ? (
                <Loader2 className="h-4 w-4 shrink-0 animate-spin text-brand-600" />
              ) : (
                <Crosshair className="h-4 w-4 shrink-0 text-brand-600" />
              )}
              <div>
                <div className="text-xs font-bold text-brand-700">Use Current Location</div>
                <div className="text-[11px] text-slate-500">Optional GPS auto-detect</div>
              </div>
            </button>

            <button
              type="button"
              onClick={() => setMode(mode === 'add' ? 'select' : 'add')}
              className="flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-3 text-left transition hover:bg-slate-100"
            >
              <Plus className="h-4 w-4 shrink-0 text-slate-700" />
              <div>
                <div className="text-xs font-bold text-slate-800">
                  {mode === 'add' ? 'Back to Saved & Search' : 'Add Full Delivery Address'}
                </div>
                <div className="text-[11px] text-slate-500">Home, Work, or Other</div>
              </div>
            </button>
          </div>

          {gpsError && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-800">
              {gpsError}
            </div>
          )}

          {/* Enter 6-digit PIN Code */}
          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
            <label className="mb-1.5 block text-xs font-bold text-slate-700">
              Enter 6-Digit Indian PIN Code
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                inputMode="numeric"
                maxLength={6}
                value={pinInput}
                onChange={(e) => setPinInput(e.target.value.replace(/\D/g, '').slice(0, 6))}
                placeholder="e.g. 500032, 560001, 508001"
                className="flex-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 outline-none focus:border-brand-500"
              />
              <button
                type="button"
                onClick={() => void handleLookupPin()}
                disabled={pinLoading}
                className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 px-4 py-2 text-xs font-bold text-white hover:bg-brand-700 disabled:opacity-60"
              >
                {pinLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Navigation className="h-3.5 w-3.5" />}
                Check PIN
              </button>
            </div>
            {pinError && <p className="mt-2 text-xs font-medium text-rose-600">{pinError}</p>}
          </div>

          {mode === 'select' ? (
            <>
              {/* Search Delivery Location */}
              <div>
                <label className="mb-1.5 block text-xs font-bold text-slate-700">
                  Search Delivery Location (City, Area, or PIN)
                </label>
                <div className="relative">
                  <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search Hyderabad, 500032, Koramangala..."
                    className="w-full rounded-xl border border-slate-200 bg-white py-2 pl-8 pr-3 text-xs text-slate-900 outline-none focus:border-brand-500"
                  />
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {filteredPresets.map((preset) => (
                    <button
                      key={preset.pin}
                      type="button"
                      onClick={() => {
                        setPinInput(preset.pin);
                        void handleLookupPin(preset.pin);
                      }}
                      className="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700"
                    >
                      {preset.label} ({preset.pin})
                    </button>
                  ))}
                </div>
              </div>

              {/* Saved Addresses */}
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <h3 className="text-xs font-bold text-slate-800">Saved Addresses</h3>
                  <span className="text-[11px] text-slate-400">{addresses.length} saved</span>
                </div>
                {addresses.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500">
                    No saved delivery addresses yet. Enter a PIN code or click &ldquo;Add Full Delivery Address&rdquo;.
                  </div>
                ) : (
                  <div className="space-y-2">
                    {addresses.map((addr) => {
                      const isSelected = activeAddress?.id === addr.id || addr.is_default;
                      return (
                        <div
                          key={addr.id}
                          className={`flex items-start justify-between gap-3 rounded-xl border p-3 transition ${
                            isSelected
                              ? 'border-brand-300 bg-brand-50/50'
                              : 'border-slate-200 bg-white hover:border-slate-300'
                          }`}
                        >
                          <button
                            type="button"
                            onClick={() => void handleSelectSaved(addr)}
                            className="flex-1 text-left"
                          >
                            <div className="flex items-center gap-2">
                              <span className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-bold text-slate-700">
                                {iconForType(addr.address_type)}
                                {addr.address_type}
                              </span>
                              <span className="text-xs font-bold text-slate-900">
                                {addr.recipient_name}
                              </span>
                              <span className="text-[11px] text-slate-500">
                                • PIN {addr.pin_code}
                              </span>
                              {isSelected && (
                                <span className="inline-flex items-center gap-0.5 text-[11px] font-bold text-brand-700">
                                  <Check className="h-3 w-3" /> Active
                                </span>
                              )}
                            </div>
                            <p className="mt-1 text-xs text-slate-600">{addr.formatted_address}</p>
                            <p className="mt-0.5 text-[11px] text-slate-400">
                              Mobile: {addr.mobile_number}
                            </p>
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleDeleteSaved(addr.id)}
                            className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                            title="Delete address"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </>
          ) : (
            /* Complete Address Form */
            <form onSubmit={handleSaveAddress} className="space-y-3">
              {localities.length > 0 && (
                <div>
                  <label className="mb-1.5 block text-xs font-bold text-slate-700">
                    Select Locality / Post Office for PIN {pinCode} ({localities.length} found)
                  </label>
                  <div className="flex flex-wrap gap-1.5">
                    {localities.map((loc) => (
                      <button
                        key={loc.name}
                        type="button"
                        onClick={() => {
                          setAreaLocality(loc.name);
                          setCity(loc.city);
                          setStateName(loc.state);
                        }}
                        className={`rounded-full border px-3 py-1 text-[11px] font-semibold transition ${
                          areaLocality === loc.name
                            ? 'border-brand-600 bg-brand-600 text-white'
                            : 'border-slate-200 bg-white text-slate-700 hover:border-brand-300'
                        }`}
                      >
                        {loc.name}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                    Recipient Name *
                  </label>
                  <input
                    required
                    value={recipientName}
                    onChange={(e) => setRecipientName(e.target.value)}
                    placeholder="e.g. Ananya Rao"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-brand-500"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                    Mobile Number *
                  </label>
                  <input
                    required
                    inputMode="numeric"
                    maxLength={10}
                    value={mobileNumber}
                    onChange={(e) => setMobileNumber(e.target.value.replace(/\D/g, '').slice(0, 10))}
                    placeholder="10-digit mobile"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-brand-500"
                  />
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                    PIN Code *
                  </label>
                  <input
                    required
                    maxLength={6}
                    value={pinCode}
                    onChange={(e) => setPinCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    placeholder="500032"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-brand-500"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                    City *
                  </label>
                  <input
                    required
                    list="twiggy-city-list"
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    placeholder="Hyderabad"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-brand-500"
                  />
                  <datalist id="twiggy-city-list">
                    {CITIES.map((c) => (
                      <option key={c} value={c} />
                    ))}
                  </datalist>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                    State *
                  </label>
                  <input
                    required
                    value={stateName}
                    onChange={(e) => setStateName(e.target.value)}
                    placeholder="Telangana"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-brand-500"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                  Area / Locality *
                </label>
                <input
                  required
                  value={areaLocality}
                  onChange={(e) => setAreaLocality(e.target.value)}
                  placeholder="Gachibowli"
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-brand-500"
                />
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                    House / Flat No *
                  </label>
                  <input
                    required
                    value={houseFlatNo}
                    onChange={(e) => setHouseFlatNo(e.target.value)}
                    placeholder="Flat 402, B-Block"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-brand-500"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                    Building / Street Name *
                  </label>
                  <input
                    required
                    value={buildingStreet}
                    onChange={(e) => setBuildingStreet(e.target.value)}
                    placeholder="DLF Cyber City Road"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-brand-500"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                  Landmark (Optional)
                </label>
                <input
                  value={landmark}
                  onChange={(e) => setLandmark(e.target.value)}
                  placeholder="Near Metro Pillar 12"
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-brand-500"
                />
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                  Address Type
                </label>
                <div className="flex gap-2">
                  {(['Home', 'Work', 'Other'] as AddressType[]).map((t) => (
                    <button
                      key={t}
                      type="button"
                      onClick={() => setAddressType(t)}
                      className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
                        addressType === t
                          ? 'border-brand-600 bg-brand-50 text-brand-700'
                          : 'border-slate-200 bg-white text-slate-600'
                      }`}
                    >
                      {iconForType(t)}
                      {t}
                    </button>
                  ))}
                </div>
              </div>

              {formError && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                  {formError}
                </div>
              )}

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setMode('select')}
                  className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 px-4 py-2 text-xs font-bold text-white hover:bg-brand-700 disabled:opacity-60"
                >
                  {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  Save & Use Address
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
