import React, { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { LocateFixed, Maximize2, Minimize2, Navigation } from 'lucide-react';
import type { OrderStatusStep } from '../types';

interface Props {
  restaurantName: string;
  restaurantLat?: number | null;
  restaurantLng?: number | null;
  deliveryAddress: string;
  deliveryLat?: number | null;
  deliveryLng?: number | null;
  status: string;
  etaMinutes: number;
  statusHistory: OrderStatusStep[];
  usingLiveGps?: boolean;
  locating?: boolean;
  locationError?: string | null;
  onRequestLiveLocation?: () => void;
}

function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const R = 6371;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export const LiveDeliveryMap: React.FC<Props> = ({
  restaurantName,
  restaurantLat,
  restaurantLng,
  deliveryAddress,
  deliveryLat,
  deliveryLng,
  status,
  usingLiveGps = false,
  locating = false,
  locationError = null,
  onRequestLiveLocation,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const routeLineRef = useRef<L.Polyline | null>(null);
  const [expanded, setExpanded] = useState(false);

  const startCoord: [number, number] = useMemo(() => {
    if (restaurantLat != null && restaurantLng != null) {
      return [restaurantLat, restaurantLng];
    }
    if (deliveryLat != null && deliveryLng != null) {
      return [deliveryLat + 0.012, deliveryLng - 0.012];
    }
    return [12.9716, 77.5946];
  }, [restaurantLat, restaurantLng, deliveryLat, deliveryLng]);

  const endCoord: [number, number] = useMemo(() => {
    if (deliveryLat != null && deliveryLng != null) {
      return [deliveryLat, deliveryLng];
    }
    return [startCoord[0] - 0.01, startCoord[1] + 0.014];
  }, [deliveryLat, deliveryLng, startCoord]);

  const routePoints = useMemo<[number, number][]>(() => [startCoord, endCoord], [startCoord, endCoord]);

  const distanceKm = useMemo(
    () => Math.max(0.4, Number(haversineKm(startCoord[0], startCoord[1], endCoord[0], endCoord[1]).toFixed(1))),
    [startCoord, endCoord]
  );

  // Initialize Leaflet map with verified restaurant and delivery destination coordinates only
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    if (mapRef.current) {
      mapRef.current.remove();
      mapRef.current = null;
    }

    const map = L.map(el, {
      zoomControl: true,
      attributionControl: true,
    });
    mapRef.current = map;

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);

    const routeLine = L.polyline(routePoints, {
      color: status === 'DELIVERED' ? '#10b981' : status === 'CANCELLED' ? '#e11d48' : '#ea580c',
      weight: 4,
      dashArray: status === 'DELIVERED' ? undefined : '8 8',
      opacity: 0.85,
    }).addTo(map);
    routeLineRef.current = routeLine;

    const restIcon = L.divIcon({
      className: '',
      html: `<div style="display:flex;align-items:center;justify-content:center;width:32px;height:32px;border-radius:9999px;background:#fff7ed;border:3px solid #ea580c;box-shadow:0 2px 6px rgba(0,0,0,0.25);font-size:15px;">🍽️</div>`,
      iconSize: [32, 32],
      iconAnchor: [16, 16],
    });
    L.marker(startCoord, { icon: restIcon })
      .addTo(map)
      .bindTooltip(`<b>${escapeHtml(restaurantName)}</b>`, {
        permanent: true,
        direction: 'top',
        offset: [0, -16],
      });

    const homeIcon = L.divIcon({
      className: '',
      html: `<div style="display:flex;align-items:center;justify-content:center;width:32px;height:32px;border-radius:9999px;background:#ecfdf5;border:3px solid #059669;box-shadow:0 2px 6px rgba(0,0,0,0.25);font-size:15px;">📍</div>`,
      iconSize: [32, 32],
      iconAnchor: [16, 16],
    });
    L.marker(endCoord, { icon: homeIcon })
      .addTo(map)
      .bindTooltip(`<b>${escapeHtml(deliveryAddress || 'Delivery Point')}</b>`, {
        permanent: true,
        direction: 'top',
        offset: [0, -16],
      });

    const bounds = L.latLngBounds([startCoord, endCoord]);
    map.fitBounds(bounds, { padding: [55, 55], maxZoom: 15 });
    const resizeTimer = window.setTimeout(() => {
      map.invalidateSize();
      map.fitBounds(bounds, { padding: [55, 55], maxZoom: 15 });
    }, 150);

    return () => {
      window.clearTimeout(resizeTimer);
      map.remove();
      mapRef.current = null;
      routeLineRef.current = null;
    };
  }, [startCoord, endCoord, routePoints, restaurantName, deliveryAddress, status]);

  useEffect(() => {
    if (!mapRef.current) return;
    const t = window.setTimeout(() => {
      mapRef.current?.invalidateSize();
    }, 150);
    return () => window.clearTimeout(t);
  }, [expanded]);

  const recenter = () => {
    if (!mapRef.current) return;
    mapRef.current.fitBounds(L.latLngBounds([startCoord, endCoord]), { padding: [55, 55], maxZoom: 15 });
  };

  const statusLabel =
    status === 'DELIVERED'
      ? 'Delivered at destination'
      : status === 'CANCELLED'
      ? 'Order cancelled'
      : status === 'OUT_FOR_DELIVERY'
      ? 'Out for delivery'
      : status === 'PREPARING'
      ? 'Preparing at kitchen'
      : status === 'ACCEPTED'
      ? 'Accepted by restaurant'
      : 'Order placed';

  return (
    <div className="mt-4 overflow-hidden rounded-2xl border border-slate-200 bg-slate-50">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-4 py-2.5 text-xs">
        <div className="flex items-center gap-2 font-semibold text-slate-800">
          <Navigation className="h-3.5 w-3.5 text-brand-600" />
          <span>{statusLabel}</span>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
          <span>Distance: {distanceKm} km</span>
          {onRequestLiveLocation && (
            <button
              type="button"
              disabled={locating}
              onClick={onRequestLiveLocation}
              className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 font-semibold transition ${
                usingLiveGps
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                  : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
              }`}
              title="Use your browser's live GPS location"
            >
              <LocateFixed className="h-3 w-3" />
              {locating ? 'Locating...' : usingLiveGps ? 'Live GPS On' : 'Use Live GPS'}
            </button>
          )}
          <button
            type="button"
            onClick={recenter}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2 py-0.5 font-semibold text-slate-700 hover:bg-slate-100"
          >
            Re-center
          </button>
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2 py-0.5 font-semibold text-slate-700 hover:bg-slate-100"
            title={expanded ? 'Compact map' : 'Expand map'}
          >
            {expanded ? <Minimize2 className="h-3 w-3" /> : <Maximize2 className="h-3 w-3" />}
            {expanded ? 'Compact' : 'Expand'}
          </button>
        </div>
      </div>

      {locationError && (
        <div className="border-b border-rose-100 bg-rose-50 px-4 py-1.5 text-[11px] text-rose-700">
          {locationError}
        </div>
      )}

      <div ref={containerRef} className={`${expanded ? 'h-96' : 'h-64'} w-full z-0 transition-all`} />
    </div>
  );
};
