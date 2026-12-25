import React, { useEffect, useState } from 'react';
import {
  ChevronDown,
  Compass,
  History,
  LogOut,
  MapPin,
  ShoppingBag,
  Sparkles,
  User,
  UtensilsCrossed,
  X,
} from 'lucide-react';
import { CartPanel } from './components/CartPanel';
import { LocationModal } from './components/LocationModal';
import { useAuth } from './context/AuthContext';
import { useCart } from './context/CartContext';
import { AuthPage } from './pages/AuthPage';
import { ConfirmationPage } from './pages/ConfirmationPage';
import { DiscoveryPage } from './pages/DiscoveryPage';
import { GenieChatPage } from './pages/GenieChatPage';
import { OrderHistoryPage } from './pages/OrderHistoryPage';
import { OrderTrackingPage } from './pages/OrderTrackingPage';
import { ProfilePage } from './pages/ProfilePage';
import { api } from './services/api';
import type { UserAddress } from './types';

type View = 'genie' | 'discover' | 'confirm' | 'track' | 'history' | 'profile';

export default function App() {
  const { user, loading, logout } = useAuth();
  const { cart, preview, setPreview } = useCart();

  const [view, setView] = useState<View>('genie');
  const [trackingOrderId, setTrackingOrderId] = useState<string | null>(null);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const [genieBusy, setGenieBusy] = useState(false);
  const [locationModalOpen, setLocationModalOpen] = useState(false);
  const [addresses, setAddresses] = useState<UserAddress[]>([]);
  const [activeAddress, setActiveAddress] = useState<UserAddress | null>(null);
  const [quickLocation, setQuickLocation] = useState<{ city: string; pinCode?: string; area?: string } | null>(
    null
  );

  useEffect(() => {
    if (!user) {
      setAddresses([]);
      setActiveAddress(null);
      return;
    }
    api
      .listAddresses()
      .then((list) => {
        setAddresses(list);
        const def = list.find((a) => a.is_default) || list[0] || null;
        setActiveAddress(def);
      })
      .catch(() => {
        // ignore if unavailable
      });
  }, [user]);

  if (loading) {
    return (
      <div className="flex h-screen items-center justify-center bg-slate-50 text-sm font-medium text-slate-500">
        Loading Twiggy Genie...
      </div>
    );
  }

  if (!user) {
    return <AuthPage />;
  }

  const navItems: { id: View; label: string; icon: React.ReactNode }[] = [
    { id: 'genie', label: 'Genie AI', icon: <Sparkles className="h-4 w-4" /> },
    { id: 'discover', label: 'Discover', icon: <Compass className="h-4 w-4" /> },
    { id: 'track', label: 'Track', icon: <MapPin className="h-4 w-4" /> },
    { id: 'history', label: 'Orders', icon: <History className="h-4 w-4" /> },
    { id: 'profile', label: 'Profile', icon: <User className="h-4 w-4" /> },
  ];

  const handleOrderPlaced = (orderId: string) => {
    setTrackingOrderId(orderId);
    setView('track');
    setMobileCartOpen(false);
  };

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-50">
      {/* Top Navbar */}
      <header className="flex shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-3 sm:gap-5">
          <button
            type="button"
            onClick={() => setView('genie')}
            className="flex items-center gap-2 text-base font-extrabold tracking-tight text-slate-900"
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-600 text-white">
              <UtensilsCrossed className="h-4 w-4" />
            </span>
            <span>
              Twiggy <span className="text-brand-600">Genie</span>
            </span>
          </button>

          <button
            type="button"
            onClick={() => setLocationModalOpen(true)}
            className="inline-flex max-w-[190px] items-center gap-1.5 rounded-xl border border-brand-200 bg-brand-50/60 px-2.5 py-1.5 text-left text-xs transition hover:bg-brand-50 sm:max-w-[260px]"
            title="Select delivery location or PIN code"
          >
            <MapPin className="h-3.5 w-3.5 shrink-0 text-brand-600" />
            <span className="truncate font-bold text-slate-800">
              {activeAddress
                ? `${activeAddress.address_type}: ${activeAddress.area_locality} (${activeAddress.pin_code})`
                : quickLocation?.pinCode
                ? `${quickLocation.area || quickLocation.city} (${quickLocation.pinCode})`
                : user.city}
            </span>
            <ChevronDown className="h-3.5 w-3.5 shrink-0 text-slate-500" />
          </button>

          <nav className="hidden items-center gap-1 md:flex">
            {navItems.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setView(item.id)}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                  view === item.id
                    ? 'bg-brand-50 text-brand-700'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                {item.icon}
                {item.label}
                {item.id === 'genie' && genieBusy && view !== 'genie' && (
                  <span className="h-2 w-2 animate-pulse rounded-full bg-brand-600" title="Genie is working in background" />
                )}
              </button>
            ))}
          </nav>
        </div>

        <div className="flex items-center gap-2">
          <span className="hidden rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-semibold text-slate-600 sm:inline">
            {user.city} • {user.diet.toUpperCase()}
          </span>
          <button
            type="button"
            onClick={() => setMobileCartOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-bold text-slate-700 lg:hidden"
          >
            <ShoppingBag className="h-4 w-4 text-brand-600" />
            {cart?.item_count || 0}
          </button>
          <button
            type="button"
            onClick={logout}
            className="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-100"
            title="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      </header>

      {/* Main Content + Desktop Cart Sidebar */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <main className="min-w-0 flex-1 overflow-y-auto scrollbar-thin">
          <div className={view === 'genie' ? 'h-full' : 'hidden'}>
            <GenieChatPage
              onOpenPreview={(p) => {
                setPreview(p);
                setView('confirm');
              }}
              onOrderPlaced={handleOrderPlaced}
              onStreamingChange={setGenieBusy}
            />
          </div>
          {view === 'discover' && (
            <DiscoveryPage
              activePinCode={activeAddress?.pin_code || quickLocation?.pinCode || ''}
              activeCityOverride={activeAddress?.city || quickLocation?.city}
              onOpenLocationModal={() => setLocationModalOpen(true)}
            />
          )}
          {view === 'confirm' && (
            <ConfirmationPage
              preview={preview}
              addresses={addresses}
              activeAddress={activeAddress}
              onOpenLocationModal={() => setLocationModalOpen(true)}
              onBack={() => setView('genie')}
              onOrderPlaced={handleOrderPlaced}
            />
          )}
          {view === 'track' && (
            <OrderTrackingPage orderId={trackingOrderId} onBack={() => setView('history')} />
          )}
          {view === 'history' && (
            <OrderHistoryPage
              onTrackOrder={(id) => {
                setTrackingOrderId(id);
                setView('track');
              }}
            />
          )}
          {view === 'profile' && <ProfilePage />}
        </main>

        <div className="hidden w-80 shrink-0 lg:block">
          <CartPanel onProceedToConfirm={() => setView('confirm')} />
        </div>
      </div>

      {/* Mobile Bottom Nav */}
      <nav className="flex shrink-0 items-center justify-around border-t border-slate-200 bg-white py-2 md:hidden">
        {navItems.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setView(item.id)}
            className={`flex flex-col items-center gap-0.5 text-[10px] font-semibold ${
              view === item.id ? 'text-brand-600' : 'text-slate-500'
            }`}
          >
            {item.icon}
            {item.label}
          </button>
        ))}
      </nav>

      {/* Mobile Cart Drawer */}
      {mobileCartOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 lg:hidden">
          <div className="relative h-full w-80 max-w-full bg-white shadow-2xl">
            <button
              type="button"
              onClick={() => setMobileCartOpen(false)}
              className="absolute right-3 top-3 z-10 rounded-lg p-1 text-slate-500 hover:bg-slate-100"
            >
              <X className="h-4 w-4" />
            </button>
            <CartPanel
              onProceedToConfirm={() => {
                setMobileCartOpen(false);
                setView('confirm');
              }}
            />
          </div>
        </div>
      )}

      <LocationModal
        open={locationModalOpen}
        onClose={() => setLocationModalOpen(false)}
        addresses={addresses}
        activeAddress={activeAddress}
        onAddressesChanged={(list, active) => {
          setAddresses(list);
          setActiveAddress(active);
        }}
        onQuickLocationSelected={(loc) => setQuickLocation(loc)}
      />
    </div>
  );
}

