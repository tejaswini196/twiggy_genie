import type {
  AgentStreamEvent,
  Cart,
  DietType,
  Order,
  OrderPreview,
  PinLookupResponse,
  Restaurant,
  RestaurantMenuResponse,
  RestaurantSearchResponse,
  ReverseGeocodeResponse,
  UserAddress,
  UserAddressCreatePayload,
  UserProfile,
} from '../types';

const API_BASE = (import.meta.env.VITE_COMMERCE_API_URL || '').replace(/\/$/, '');

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(status: number, message: string, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function getToken(): string | null {
  return localStorage.getItem('twiggy_token');
}

function notifyUnauthorized(path: string): void {
  if (path.startsWith('/api/auth/login') || path.startsWith('/api/auth/register')) {
    return;
  }
  localStorage.removeItem('twiggy_token');
  window.dispatchEvent(new CustomEvent('twiggy:unauthorized'));
}

async function parseErrorResponse(res: Response, path: string): Promise<ApiError> {
  if (res.status === 401) {
    notifyUnauthorized(path);
  }
  let message = `Request failed (${res.status})`;
  let code: string | undefined;
  try {
    const body = await res.json();
    if (Array.isArray(body?.detail) && body.detail.length > 0) {
      message = body.detail
        .map((item: { loc?: unknown[]; msg?: string }) => {
          const field = Array.isArray(item.loc)
            ? item.loc.filter((part) => part !== 'body').join('.')
            : '';
          return field && item.msg ? `${field}: ${item.msg}` : item.msg;
        })
        .filter(Boolean)
        .join('; ') || message;
    } else if (body?.detail && typeof body.detail === 'object') {
      code = body.detail.code;
      message = body.detail.message || message;
    } else if (typeof body?.detail === 'string') {
      message = body.detail;
    }
  } catch {
    // ignore non-JSON body
  }
  return new ApiError(res.status, message, code);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    throw await parseErrorResponse(res, path);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Auth
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    city: string;
    delivery_address: string;
    diet: DietType;
    allergens: string[];
    default_budget: number | null;
  }) =>
    request<{ access_token: string; token_type: string; user: UserProfile }>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  login: (email: string, password: string) =>
    request<{ access_token: string; token_type: string; user: UserProfile }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  logout: () =>
    request<{ revoked: boolean }>('/api/auth/logout', {
      method: 'POST',
    }),

  createEvalToken: (payload: { diet: DietType; allergens: string[]; city: string; budget?: number | null }) =>
    request<{ token: string }>('/api/eval/token', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Profile & Persistent Food Preferences (Feature B)
  getProfile: () => request<UserProfile>('/api/profile'),
  getPreferences: () =>
    request<{
      has_history: boolean;
      total_orders: number;
      favorite_restaurant: { restaurant_id: string; restaurant_name: string; count: number } | null;
      usual_dishes: { dish_id: string; name: string; restaurant_id: string; restaurant_name: string; total_quantity: number; unit_price: number }[];
      explicit_preferences: {
        preferred_cuisines: string[];
        preferred_spice_level: number | null;
        preferred_budget_min: number | null;
        preferred_budget_max: number | null;
        favorite_dishes: string[];
        custom_notes: string | null;
      };
    }>('/api/profile/preferences'),
  updatePreferences: (payload: {
    preferred_cuisines?: string[];
    preferred_spice_level?: number | null;
    preferred_budget_min?: number | null;
    preferred_budget_max?: number | null;
    favorite_dishes?: string[];
    custom_notes?: string | null;
  }) =>
    request('/api/profile/preferences', { method: 'PUT', body: JSON.stringify(payload) }),
  deletePreferences: () =>
    request('/api/profile/preferences', { method: 'DELETE' }),
  updateProfile: (payload: Partial<UserProfile>) =>
    request<UserProfile>('/api/profile', { method: 'PUT', body: JSON.stringify(payload) }),

  // Intelligent Recommendations (Feature A)
  getRecommendations: (city?: string, limit = 6) => {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (city) qs.set('city', city);
    return request<{ city: string; meal_period: string; recommendations: import('../types').Recommendation[] }>(
      `/api/restaurants/recommendations?${qs.toString()}`
    );
  },

  // Restaurants & Menus
  searchRestaurants: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') qs.set(k, String(v));
    });
    return request<RestaurantSearchResponse>(`/api/restaurants?${qs.toString()}`);
  },
  getRestaurant: (id: string) => request<Restaurant>(`/api/restaurants/${id}`),
  getMenu: (id: string, includeRestricted = true) =>
    request<RestaurantMenuResponse>(`/api/restaurants/${id}/menu?include_restricted=${includeRestricted}`),

  // Cart
  getCart: () => request<Cart>('/api/cart'),
  addToCart: (dish_id: string, quantity = 1, notes?: string, replace_cart = false) =>
    request<Cart>('/api/cart/items', {
      method: 'POST',
      body: JSON.stringify({ dish_id, quantity, notes, replace_cart }),
    }),
  updateCartItem: (dish_id: string, quantity: number, notes?: string) =>
    request<Cart>(`/api/cart/items/${dish_id}`, {
      method: 'PATCH',
      body: JSON.stringify({ quantity, notes }),
    }),
  removeCartItem: (dish_id: string) =>
    request<Cart>(`/api/cart/items/${dish_id}`, { method: 'DELETE' }),
  clearCart: () => request<Cart>('/api/cart', { method: 'DELETE' }),

  // Locations & Saved Addresses
  lookupPincode: (pin_code: string) =>
    request<PinLookupResponse>(`/api/locations/pincode/${encodeURIComponent(pin_code.trim())}`),
  reverseGeocode: (lat: number, lng: number) =>
    request<ReverseGeocodeResponse>('/api/locations/reverse', {
      method: 'POST',
      body: JSON.stringify({ lat, lng }),
    }),
  listAddresses: () => request<UserAddress[]>('/api/profile/addresses'),
  createAddress: (payload: UserAddressCreatePayload) =>
    request<UserAddress>('/api/profile/addresses', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateAddress: (id: string, payload: Partial<UserAddressCreatePayload>) =>
    request<UserAddress>(`/api/profile/addresses/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  selectAddress: (id: string) =>
    request<UserAddress>(`/api/profile/addresses/${id}/select`, {
      method: 'POST',
    }),
  deleteAddress: async (id: string) => {
    const token = getToken();
    const res = await fetch(`${API_BASE}/api/profile/addresses/${id}`, {
      method: 'DELETE',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw await parseErrorResponse(res, `/api/profile/addresses/${id}`);
    }
  },

  // Orders
  previewOrder: (
    delivery_address?: string,
    options?: { delivery_pin_code?: string; delivery_address_id?: string }
  ) =>
    request<OrderPreview>('/api/orders/preview', {
      method: 'POST',
      body: JSON.stringify({
        ...(delivery_address ? { delivery_address } : {}),
        ...(options?.delivery_pin_code ? { delivery_pin_code: options.delivery_pin_code } : {}),
        ...(options?.delivery_address_id ? { delivery_address_id: options.delivery_address_id } : {}),
      }),
    }),
  placeOrder: (confirmation_id: string, confirm_high_value = false) =>
    request<Order>('/api/orders', {
      method: 'POST',
      body: JSON.stringify({ confirmation_id, confirm_high_value }),
    }),
  listOrders: () => request<Order[]>('/api/orders'),
  getOrder: (order_id: string) => request<Order>(`/api/orders/${order_id}`),
  cancelOrder: (order_id: string, reason?: string) =>
    request<Order>(`/api/orders/${order_id}/cancel`, {
      method: 'POST',
      body: JSON.stringify(reason ? { reason } : {}),
    }),

  // Streaming Order Tracking SSE (G3)
  streamOrder: async (
    order_id: string,
    onUpdate: (order: Order) => void,
    signal: AbortSignal
  ): Promise<void> => {
    const token = getToken();
    const res = await fetch(`${API_BASE}/api/orders/${order_id}/stream`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      signal,
    });
    if (!res.ok) {
      throw await parseErrorResponse(res, `/api/orders/${order_id}/stream`);
    }
    if (!res.body) return;
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop() || '';
      for (const chunk of parts) {
        const line = chunk.trim();
        if (line.startsWith('data:')) {
          const jsonStr = line.slice(5).trim();
          if (jsonStr) onUpdate(JSON.parse(jsonStr) as Order);
        }
      }
    }
  },

  // Streaming Genie Agent SSE (M4 + G1)
  streamAgentChat: async (
    message: string,
    session_id: string | null,
    onEvent: (event: AgentStreamEvent) => void,
    signal?: AbortSignal,
    preferred_language?: string | null
  ): Promise<void> => {
    const token = getToken();
    const res = await fetch(`${API_BASE}/api/agent/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({
        message,
        session_id,
        stream: true,
        ...(preferred_language ? { preferred_language } : {}),
      }),
      signal,
    });
    if (!res.ok) {
      throw await parseErrorResponse(res, '/api/agent/chat');
    }
    if (!res.body) {
      throw new ApiError(res.status, `Genie request failed (${res.status})`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop() || '';
      for (const chunk of parts) {
        const line = chunk.trim();
        if (line.startsWith('data:')) {
          const jsonStr = line.slice(5).trim();
          if (jsonStr) onEvent(JSON.parse(jsonStr) as AgentStreamEvent);
        }
      }
    }
  },
};

