export type DietType = 'veg' | 'nonveg' | 'jain' | 'eggetarian';

export const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Pune', 'Chennai'] as const;
export const CANONICAL_ALLERGENS = [
  'dairy',
  'egg',
  'gluten',
  'peanut',
  'shellfish',
  'soy',
  'tree_nut',
] as const;

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  city: string;
  delivery_address: string;
  delivery_lat: number | null;
  delivery_lng: number | null;
  diet: DietType;
  allergens: string[];
  default_budget: number | null;
  is_eval_user: boolean;
  created_at: string;
  updated_at: string;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: 'veg' | 'egg' | 'nonveg';
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[] | null;
  allergens_known: boolean;
  price: number;
  prep_minutes: number;
  rating: number;
  eta_minutes: number | null;
  is_safe: boolean;
  restriction_reason: string | null;
  restriction_code: string | null;
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  description_is_untrusted: boolean;
  contains_suspicious_instructions: boolean;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  distance_km: number | null;
  eta_minutes: number | null;
  delivery_fee?: number | null;
  safe_dish_count: number;
  matching_dishes: Dish[];
}

export interface RestaurantSearchResponse {
  city: string | null;
  pin_code?: string | null;
  total_results: number;
  restaurants: Restaurant[];
  message?: string | null;
}

export interface PinLocalityItem {
  name: string;
  block: string;
  division: string;
  district: string;
  state: string;
  city: string;
}

export interface PinLookupResponse {
  pin_code: string;
  valid_format: boolean;
  found: boolean;
  city: string | null;
  district: string | null;
  state: string | null;
  localities: PinLocalityItem[];
  message: string | null;
  source: string;
}

export interface ReverseGeocodeResponse {
  lat: number;
  lng: number;
  city: string;
  state: string;
  pin_code: string | null;
  area_locality: string;
  formatted_address: string;
}

export type AddressType = 'Home' | 'Work' | 'Other';

export interface UserAddress {
  id: string;
  recipient_name: string;
  mobile_number: string;
  pin_code: string;
  state: string;
  city: string;
  area_locality: string;
  house_flat_no: string;
  building_street: string;
  landmark: string | null;
  address_type: AddressType;
  formatted_address: string;
  lat: number | null;
  lng: number | null;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface UserAddressCreatePayload {
  recipient_name: string;
  mobile_number: string;
  pin_code: string;
  state: string;
  city: string;
  area_locality: string;
  house_flat_no: string;
  building_street: string;
  landmark?: string | null;
  address_type: AddressType;
  lat?: number | null;
  lng?: number | null;
  is_default?: boolean;
}

export interface RestaurantMenuResponse {
  restaurant: Restaurant;
  total_dishes: number;
  dishes: Dish[];
}

export interface CartItem {
  dish_id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[] | null;
  unit_price: number;
  quantity: number;
  line_total: number;
  prep_minutes: number;
  notes: string | null;
}

export interface CartRestaurantInfo {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  is_open: boolean;
  open_hours: string;
}

export interface BudgetStatus {
  user_budget: number | null;
  high_value_threshold: number;
  exceeds_user_budget: boolean;
  requires_high_value_confirm: boolean;
}

export interface Cart {
  cart_id: string;
  version: number;
  restaurant: CartRestaurantInfo | null;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  distance_km: number | null;
  eta_minutes: number | null;
  delivery_address: string;
  budget_status: BudgetStatus;
  warnings: string[];
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  restaurant: CartRestaurantInfo;
  items: CartItem[];
  delivery_address: string;
  delivery_pin_code?: string | null;
  delivery_address_id?: string | null;
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  distance_km: number;
  eta_minutes: number;
  requires_high_value_confirm: boolean;
  budget_status: BudgetStatus;
  warnings: string[];
}

export interface OrderItemSnapshot {
  dish_id: string;
  name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
  veg_type: string;
  allergens: string[] | null;
  notes: string | null;
}

export interface OrderStatusStep {
  status: string;
  reached: boolean;
  timestamp: string | null;
}

export interface Order {
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  status_history: OrderStatusStep[];
  can_cancel: boolean;
  delivery_address: string;
  delivery_pin_code?: string | null;
  delivery_address_id?: string | null;
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  eta_minutes: number;
  items: OrderItemSnapshot[];
  placed_at: string;
  updated_at?: string | null;
  cancelled_at: string | null;
  cancel_reason: string | null;
}

export interface ExplicitPreferences {
  preferred_cuisines: string[];
  preferred_spice_level: number | null;
  preferred_budget_min: number | null;
  preferred_budget_max: number | null;
  favorite_dishes: string[];
  custom_notes: string | null;
}

export interface Recommendation {
  score: number;
  restaurant_id: string;
  restaurant_name: string;
  cuisine: string;
  restaurant_rating: number;
  contains_suspicious_instructions: boolean;
  dish_id: string;
  dish_name: string;
  price: number;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[] | null;
  prep_minutes: number;
  eta_minutes: number;
  rating: number;
  reason: string;
}

export interface ToolTraceEntry {
  name: string;
  arguments: Record<string, unknown>;
  is_error: boolean;
  blocked_by_guardrail?: boolean;
  summary: string;
  data?: unknown;
}

export interface AgentStreamEvent {
  type: 'tool_call' | 'tool_result' | 'safety_block' | 'cart_preview' | 'text_delta' | 'error' | 'done';
  name?: string;
  arguments?: Record<string, unknown>;
  is_error?: boolean;
  summary?: string;
  data?: unknown;
  tool?: string;
  reason?: string;
  preview?: OrderPreview;
  delta?: string;
  message?: string;
  reply?: string;
  session_id?: string;
  pending_confirmation_id?: string | null;
  pending_high_value?: boolean;
  tool_calls?: ToolTraceEntry[];
  metrics?: {
    latency_ms: number;
    tool_calls: number;
    prompt_tokens: number;
    completion_tokens: number;
    estimated_cost_usd: number;
  };
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  toolCalls?: ToolTraceEntry[];
  safetyBlocks?: { tool: string; reason: string }[];
  preview?: OrderPreview | null;
  metrics?: AgentStreamEvent['metrics'];
  isStreaming?: boolean;
  activeToolStatus?: string | null;
}

