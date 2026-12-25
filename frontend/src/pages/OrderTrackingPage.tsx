import React, { useEffect, useState } from 'react';
import { Bike, CheckCircle2, ChefHat, Clock, MapPin, PackageCheck, RefreshCw, XCircle } from 'lucide-react';
import { LiveDeliveryMap } from '../components/LiveDeliveryMap';
import { useAuth } from '../context/AuthContext';
import { api, ApiError } from '../services/api';
import type { Order, Restaurant } from '../types';

const STATUS_DETAILS: Record<string, { label: string; hint: string; progress: number }> = {
  PLACED: {
    label: 'Order Placed',
    hint: 'Waiting for restaurant confirmation...',
    progress: 15,
  },
  ACCEPTED: {
    label: 'Order Accepted',
    hint: 'Restaurant accepted your order and is queueing it.',
    progress: 35,
  },
  PREPARING: {
    label: 'Preparing Your Food',
    hint: 'Chef is freshly preparing your dishes.',
    progress: 60,
  },
  OUT_FOR_DELIVERY: {
    label: 'Out for Delivery',
    hint: 'Delivery partner is on the way to your address.',
    progress: 85,
  },
  DELIVERED: {
    label: 'Delivered',
    hint: 'Order delivered. Enjoy your meal!',
    progress: 100,
  },
  CANCELLED: {
    label: 'Cancelled',
    hint: 'This order was cancelled.',
    progress: 0,
  },
};

interface Props {
  orderId: string | null;
  onBack: () => void;
}

function approxKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export const OrderTrackingPage: React.FC<Props> = ({ orderId, onBack }) => {
  const { user, updateProfile } = useAuth();
  const [resolvedOrderId, setResolvedOrderId] = useState<string | null>(orderId);
  const [recentOrders, setRecentOrders] = useState<Order[]>([]);
  const [order, setOrder] = useState<Order | null>(null);
  const [restaurant, setRestaurant] = useState<Restaurant | null>(null);
  const [liveCoords, setLiveCoords] = useState<{ lat: number; lng: number } | null>(null);
  const [locating, setLocating] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const [streamActive, setStreamActive] = useState(false);
  const [reconnectTick, setReconnectTick] = useState(0);
  const [loadingLatest, setLoadingLatest] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const gpsDistanceKm =
    liveCoords && restaurant
      ? Math.round(approxKm(restaurant.lat, restaurant.lng, liveCoords.lat, liveCoords.lng))
      : null;
  const gpsInLocalZone = gpsDistanceKm === null || gpsDistanceKm <= 30;

  const requestLiveLocation = () => {
    if (!('geolocation' in navigator)) {
      setLocationError('Geolocation is not supported by your browser.');
      return;
    }
    setLocating(true);
    setLocationError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const coords = {
          lat: Number(pos.coords.latitude.toFixed(6)),
          lng: Number(pos.coords.longitude.toFixed(6)),
        };
        setLiveCoords(coords);
        setLocating(false);
        const distFromRest = restaurant
          ? approxKm(restaurant.lat, restaurant.lng, coords.lat, coords.lng)
          : 0;
        if (distFromRest <= 30) {
          void updateProfile({ delivery_lat: coords.lat, delivery_lng: coords.lng }).catch(() => undefined);
        } else {
          setLocationError(
            `Your live GPS is ~${Math.round(distFromRest)} km from ${restaurant?.city || 'the restaurant'} (outside 30 km local delivery radius). Showing local city delivery route instead.`
          );
        }
      },
      (geoErr) => {
        setLocating(false);
        setLocationError(
          geoErr.code === 1
            ? 'Location permission denied. Allow location access in browser settings to use live GPS.'
            : 'Unable to fetch your live GPS location.'
        );
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  };

  useEffect(() => {
    if (!('geolocation' in navigator)) return;
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLiveCoords({
          lat: Number(pos.coords.latitude.toFixed(6)),
          lng: Number(pos.coords.longitude.toFixed(6)),
        });
      },
      () => undefined,
      { enableHighAccuracy: false, timeout: 6000 }
    );
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 10000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    setLoadingLatest(true);
    api
      .listOrders()
      .then((list) => {
        setRecentOrders(list.slice(0, 6));
        if (orderId) {
          setResolvedOrderId(orderId);
        } else if (list.length > 0) {
          setResolvedOrderId(list[0].order_id);
        }
      })
      .catch(() => {
        if (orderId) setResolvedOrderId(orderId);
      })
      .finally(() => setLoadingLatest(false));
  }, [orderId]);

  useEffect(() => {
    if (!resolvedOrderId) return;
    const controller = new AbortController();
    setError(null);
    setStreamActive(true);

    api
      .getOrder(resolvedOrderId)
      .then((initial) => setOrder(initial))
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Order not found'));

    api
      .streamOrder(resolvedOrderId, (updated) => setOrder(updated), controller.signal)
      .catch(() => undefined)
      .finally(() => setStreamActive(false));

    return () => controller.abort();
  }, [resolvedOrderId, reconnectTick]);

  // Fallback refresh if SSE disconnects while order is still active
  useEffect(() => {
    if (
      !resolvedOrderId ||
      streamActive ||
      !order ||
      order.status === 'DELIVERED' ||
      order.status === 'CANCELLED'
    ) {
      return;
    }
    const poll = window.setInterval(() => {
      api
        .getOrder(resolvedOrderId)
        .then((fresh) => setOrder(fresh))
        .catch(() => undefined);
    }, 10000);
    return () => window.clearInterval(poll);
  }, [resolvedOrderId, streamActive, order]);

  useEffect(() => {
    if (!order?.restaurant_id) {
      setRestaurant(null);
      return;
    }
    api
      .getRestaurant(order.restaurant_id)
      .then((r) => setRestaurant(r))
      .catch(() => setRestaurant(null));
  }, [order?.restaurant_id]);

  const handleCancel = async () => {
    if (!order) return;
    setCancelling(true);
    setError(null);
    try {
      const updated = await api.cancelOrder(order.order_id, 'Cancelled from live tracker');
      setOrder(updated);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to cancel order');
    } finally {
      setCancelling(false);
    }
  };

  if (!resolvedOrderId) {
    return (
      <div className="p-8 text-center">
        <p className="text-sm text-slate-500">
          {loadingLatest ? 'Loading latest order...' : 'No orders yet. Place an order with Genie to track it live.'}
        </p>
        {!loadingLatest && (
          <button type="button" onClick={onBack} className="mt-4 rounded-xl bg-brand-600 px-4 py-2 text-xs font-bold text-white">
            View Order History
          </button>
        )}
      </div>
    );
  }

  const statusMeta = order ? STATUS_DETAILS[order.status] || STATUS_DETAILS.PLACED : null;
  const elapsedMin = order ? Math.floor((nowMs - new Date(order.placed_at).getTime()) / 60000) : 0;
  const remainingMin = order ? Math.max(0, order.eta_minutes - elapsedMin) : 0;

  return (
    <div className="mx-auto max-w-2xl p-6">
      {recentOrders.length > 1 && (
        <div className="mb-3 flex items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-white px-4 py-2.5 text-xs">
          <span className="font-semibold text-slate-600">Tracking order:</span>
          <select
            value={resolvedOrderId}
            onChange={(e) => setResolvedOrderId(e.target.value)}
            className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-semibold text-slate-800 focus:border-brand-500 focus:outline-none"
          >
            {recentOrders.map((o) => (
              <option key={o.order_id} value={o.order_id}>
                {o.restaurant_name} ({o.order_id}) — {o.status.replace(/_/g, ' ')}
              </option>
            ))}
          </select>
        </div>
      )}
      <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
        {error && (
          <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
            {error}
          </div>
        )}

        {!order ? (
          <p className="py-8 text-center text-sm text-slate-500">Connecting to live order stream...</p>
        ) : (
          <>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-100 px-3 py-1 text-xs font-bold text-brand-700">
                  {order.status === 'CANCELLED' ? (
                    <XCircle className="h-3.5 w-3.5" />
                  ) : (
                    <PackageCheck className="h-3.5 w-3.5" />
                  )}
                  {order.status.replace(/_/g, ' ')}
                </span>
                <h1 className="mt-2 text-lg font-extrabold text-slate-900">{order.restaurant_name}</h1>
                <p className="text-xs text-slate-500">
                  Order ID: {order.order_id}
                  {streamActive && order.status !== 'DELIVERED' && order.status !== 'CANCELLED' && (
                    <span className="ml-2 inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                      • Live SSE
                    </span>
                  )}
                  {!streamActive && order.status !== 'DELIVERED' && order.status !== 'CANCELLED' && (
                    <button
                      type="button"
                      onClick={() => setReconnectTick((t) => t + 1)}
                      className="ml-2 inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-semibold text-slate-600 hover:bg-slate-100"
                    >
                      <RefreshCw className="h-2.5 w-2.5" />
                      Reconnect
                    </button>
                  )}
                </p>
                {order.updated_at && (
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Last updated: {new Date(order.updated_at).toLocaleTimeString()}
                  </p>
                )}
              </div>
              <div className="text-right text-xs text-slate-500">
                <p className="flex items-center justify-end gap-1 font-semibold text-slate-800">
                  <Clock className="h-3.5 w-3.5 text-brand-600" />
                  {order.status === 'DELIVERED'
                    ? 'Delivered'
                    : order.status === 'CANCELLED'
                    ? 'Cancelled'
                    : remainingMin > 0
                    ? `~${remainingMin} min left`
                    : 'Arriving soon'}
                </p>
                <p className="mt-0.5 text-[11px] text-slate-400">Est. {order.eta_minutes} min total</p>
                <p className="mt-1 font-bold text-slate-900">₹{order.total_amount}</p>
              </div>
            </div>

            {statusMeta && (
              <div className="mt-4 rounded-2xl border border-slate-100 bg-slate-50 p-3.5">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                  <span className="inline-flex items-center gap-1.5">
                    {order.status === 'OUT_FOR_DELIVERY' ? (
                      <Bike className="h-4 w-4 text-brand-600" />
                    ) : order.status === 'PREPARING' ? (
                      <ChefHat className="h-4 w-4 text-brand-600" />
                    ) : (
                      <PackageCheck className="h-4 w-4 text-brand-600" />
                    )}
                    {statusMeta.hint}
                  </span>
                  <span>{statusMeta.progress}%</span>
                </div>
                <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${
                      order.status === 'CANCELLED'
                        ? 'bg-rose-500'
                        : order.status === 'DELIVERED'
                        ? 'bg-emerald-500'
                        : 'bg-brand-600'
                    }`}
                    style={{ width: `${statusMeta.progress}%` }}
                  />
                </div>
              </div>
            )}

            <LiveDeliveryMap
              restaurantName={order.restaurant_name}
              restaurantLat={restaurant?.lat}
              restaurantLng={restaurant?.lng}
              deliveryAddress={order.delivery_address}
              deliveryLat={gpsInLocalZone ? (liveCoords?.lat ?? user?.delivery_lat) : user?.delivery_lat}
              deliveryLng={gpsInLocalZone ? (liveCoords?.lng ?? user?.delivery_lng) : user?.delivery_lng}
              status={order.status}
              etaMinutes={order.eta_minutes}
              statusHistory={order.status_history}
              usingLiveGps={Boolean(liveCoords) && gpsInLocalZone}
              locating={locating}
              locationError={
                !gpsInLocalZone && gpsDistanceKm !== null
                  ? `Your live GPS is ~${gpsDistanceKm} km away (outside 30 km local delivery zone) — displaying local ${restaurant?.city || ''} delivery route.`
                  : locationError
              }
              onRequestLiveLocation={requestLiveLocation}
            />

            <div className="mt-6 space-y-3">
              {order.status_history.map((step, i) => (
                <div key={`${step.status}-${i}`} className="flex items-center gap-3">
                  <div
                    className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${
                      step.status === 'CANCELLED'
                        ? 'bg-rose-100 text-rose-600'
                        : step.reached
                        ? 'bg-emerald-100 text-emerald-700'
                        : 'bg-slate-100 text-slate-400'
                    }`}
                  >
                    {step.status === 'CANCELLED' ? (
                      <XCircle className="h-4 w-4" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4" />
                    )}
                  </div>
                  <div className="flex flex-1 items-center justify-between border-b border-slate-100 pb-2 text-xs">
                    <span className={step.reached ? 'font-bold text-slate-900' : 'text-slate-400'}>
                      {step.status.replace(/_/g, ' ')}
                    </span>
                    {step.timestamp && (
                      <span className="text-slate-400">
                        {new Date(step.timestamp).toLocaleTimeString()}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>

            <div className="mt-5 rounded-2xl bg-slate-50 p-4 text-xs">
              <p className="flex items-center gap-1.5 font-medium text-slate-700">
                <MapPin className="h-3.5 w-3.5 text-brand-600" />
                <span>
                  {order.delivery_address}
                  {order.delivery_pin_code ? ` (PIN ${order.delivery_pin_code})` : ''}
                </span>
              </p>
              <ul className="mt-2 space-y-1 text-slate-600">
                {order.items.map((item) => (
                  <li key={item.dish_id} className="flex justify-between gap-2">
                    <div>
                      <span>
                        {item.quantity}× {item.name}
                      </span>
                      {item.notes && (
                        <p className="text-[11px] italic text-brand-700">Note: {item.notes}</p>
                      )}
                    </div>
                    <span className="font-semibold">₹{item.line_total}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="mt-5 flex items-center justify-between">
              <button
                type="button"
                onClick={onBack}
                className="rounded-xl border border-slate-300 px-4 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50"
              >
                Order History
              </button>
              {order.can_cancel && (
                <button
                  type="button"
                  disabled={cancelling}
                  onClick={() => void handleCancel()}
                  className="rounded-xl bg-rose-600 px-4 py-2 text-xs font-bold text-white hover:bg-rose-700 disabled:opacity-50"
                >
                  {cancelling ? 'Cancelling...' : 'Cancel Order'}
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
};

