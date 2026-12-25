export type UserRole = 'restaurant' | 'supplier' | 'admin';
export type VerificationStatus = 'pending' | 'verified' | 'suspended';
export type OrderStatus = 'pending' | 'confirmed' | 'preparing' | 'shipped' | 'delivered' | 'cancelled';
export type InvoiceStatus = 'unpaid' | 'pending' | 'paid' | 'failed' | 'void';
export type RfqStatus = 'open' | 'quoted' | 'accepted' | 'closed' | 'cancelled';
export type RfqQuoteStatus = 'submitted' | 'accepted' | 'rejected' | 'withdrawn';
export type ParFrequency = 'daily' | 'twice_weekly' | 'weekly' | 'biweekly' | 'monthly' | 'custom';

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
  };
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface RestaurantProfile {
  id: number;
  user_id?: number;
  business_name: string;
  cuisine_type: string;
  phone: string;
  address_line: string;
  city: string;
  state: string;
  postal_code: string;
  latitude?: number | null;
  longitude?: number | null;
  delivery_instructions: string;
  verification_status: VerificationStatus;
  created_at?: string;
  updated_at?: string;
}

export interface SupplierProfile {
  id: number;
  user_id?: number;
  business_name: string;
  slug: string;
  tagline: string;
  description: string;
  specialty: string;
  phone: string;
  address_line: string;
  city: string;
  state: string;
  postal_code: string;
  latitude?: number | null;
  longitude?: number | null;
  service_radius_miles: number;
  base_lead_days: number;
  min_order_cents: number;
  delivery_fee_cents: number;
  free_delivery_threshold_cents: number | null;
  verification_status: VerificationStatus;
  avg_rating: number;
  review_count: number;
  product_count?: number;
  distance_miles?: number | null;
  estimated_delivery_days?: number | null;
  in_delivery_zone?: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean | number;
  restaurant?: RestaurantProfile | null;
  supplier?: SupplierProfile | null;
  unread_notifications?: number;
  unread_messages?: number;
  created_at?: string;
}

export interface DemoAccount {
  email: string;
  full_name?: string;
  role: UserRole;
  business_name: string;
  label?: string;
}

export interface Category {
  id: number;
  slug: string;
  name: string;
  description: string;
  illustration_file?: string;
  product_count?: number;
  sort_order?: number;
}

export interface PriceTier {
  id?: number;
  product_id?: number;
  min_qty: number;
  unit_price_cents: number;
}

export interface Product {
  id: number;
  supplier_id: number;
  supplier_name?: string;
  supplier_slug?: string;
  supplier_city?: string;
  supplier_state?: string;
  supplier_avg_rating?: number;
  supplier_review_count?: number;
  supplier_verification_status?: VerificationStatus;
  supplier_min_order_cents?: number;
  supplier_delivery_fee_cents?: number;
  supplier_free_delivery_threshold_cents?: number | null;
  distance_miles?: number | null;
  category_id: number;
  category_name?: string;
  category_slug?: string;
  sku: string;
  name: string;
  description: string;
  unit: string;
  pack_size: string;
  base_price_cents: number;
  lowest_tier_price_cents?: number | null;
  tax_rate_bps: number;
  moq: number;
  stock_qty: number;
  lead_time_days: number;
  origin_region: string;
  tags: string | string[];
  is_organic: boolean | number;
  is_local: boolean | number;
  is_active: boolean | number;
  image_url: string;
  price_tiers: PriceTier[];
  created_at?: string;
  updated_at?: string;
}

export interface CartItem {
  id?: number;
  product_id: number;
  sku?: string;
  name?: string;
  product_name?: string;
  unit?: string;
  pack_size?: string;
  category_slug?: string;
  qty: number;
  note?: string;
  moq?: number;
  stock_qty?: number;
  base_price_cents?: number;
  unit_price_cents: number;
  tier_min_qty_applied?: number | null;
  savings_cents?: number;
  line_subtotal_cents: number;
  tax_cents: number;
  line_total_cents: number;
  is_active?: boolean | number;
  price_tiers?: PriceTier[];
  issues?: string[];
}

export interface CartSupplierGroup {
  supplier_id: number;
  supplier_name: string;
  supplier_slug?: string;
  city?: string;
  state?: string;
  verification_status?: VerificationStatus;
  min_order_cents: number;
  delivery_fee_cents: number;
  applied_delivery_fee_cents?: number;
  free_delivery_threshold_cents: number | null;
  amount_to_moq_cents?: number;
  amount_to_free_delivery_cents?: number | null;
  meets_moq?: boolean;
  qualifies_free_delivery?: boolean;
  subtotal_cents: number;
  tax_cents: number;
  total_cents: number;
  blocking_issues?: string[];
  items: CartItem[];
}

export interface CartResponse {
  groups: CartSupplierGroup[];
  supplier_groups?: CartSupplierGroup[];
  item_count: number;
  total_units?: number;
  subtotal_cents: number;
  tax_cents: number;
  delivery_fee_cents: number;
  total_cents: number;
  has_blocking_issues?: boolean;
  blocking_issues?: string[];
}

export interface OrderItem {
  id: number;
  order_id?: number;
  product_id: number | null;
  sku_snapshot: string;
  name_snapshot: string;
  unit_snapshot: string;
  qty: number;
  unit_price_cents: number;
  tier_min_qty_applied: number | null;
  tax_rate_bps: number;
  tax_cents: number;
  line_subtotal_cents: number;
  line_total_cents: number;
}

export interface OrderEvent {
  id: number;
  order_id?: number;
  actor_user_id: number | null;
  actor_role: string;
  from_status: string | null;
  to_status: string;
  note: string;
  created_at: string;
}

export interface Invoice {
  id: number;
  invoice_number: string;
  order_id: number;
  po_number?: string;
  restaurant_id: number;
  restaurant_name?: string;
  supplier_id: number;
  supplier_name?: string;
  status: InvoiceStatus;
  currency: string;
  subtotal_cents: number;
  tax_cents: number;
  delivery_fee_cents: number;
  total_cents: number;
  payment_intent_id: string | null;
  payment_provider: string;
  due_date: string | null;
  paid_at: string | null;
  voided_at: string | null;
  created_at: string;
  updated_at?: string;
}

export interface Review {
  id: number;
  order_id: number;
  po_number?: string;
  restaurant_id: number;
  restaurant_name?: string;
  supplier_id: number;
  supplier_name?: string;
  rating: number;
  quality_rating: number | null;
  delivery_rating: number | null;
  value_rating: number | null;
  comment: string;
  supplier_reply: string;
  supplier_replied_at: string | null;
  is_hidden: boolean | number;
  moderation_note: string;
  created_at: string;
  updated_at?: string;
}

export interface PurchaseOrder {
  id: number;
  po_number: string;
  restaurant_id: number;
  supplier_id: number;
  rfq_quote_id: number | null;
  status: OrderStatus;
  currency: string;
  subtotal_cents: number;
  tax_cents: number;
  delivery_fee_cents: number;
  total_cents: number;
  requested_delivery_date: string | null;
  delivery_address: string;
  notes: string;
  tracking_note: string;
  cancel_reason: string;
  supplier_snapshot_name: string;
  supplier_name?: string;
  restaurant_snapshot_name: string;
  delivered_at: string | null;
  cancelled_at: string | null;
  created_at: string;
  updated_at: string;
  item_count?: number;
  invoice_id?: number | null;
  invoice_status?: InvoiceStatus | null;
  items?: OrderItem[];
  events?: OrderEvent[];
  invoice?: Invoice | null;
  review?: Review | null;
}

export interface CheckoutResponse {
  orders: PurchaseOrder[];
  order_count?: number;
  total_cents?: number;
  idempotent_replay?: boolean;
}

export interface OrderNavigationEndpoint {
  label: string;
  lat: number | null;
  lng: number | null;
  using_live_origin?: boolean;
}

export interface OrderNavigation {
  order_id: number;
  po_number: string;
  status: OrderStatus;
  supplier_name: string;
  restaurant_name: string;
  requested_delivery_date: string | null;
  delivery_instructions: string;
  origin: OrderNavigationEndpoint;
  destination: OrderNavigationEndpoint;
  distance_miles: number;
  duration_minutes: number;
  eta_label: string;
  provider: 'google_maps_routes' | 'google_maps_links_local' | string;
  live_traffic_enabled: boolean;
  google_maps_directions_url: string;
  google_maps_search_url: string;
}

export interface RfqItem {
  id?: number;
  rfq_id?: number;
  product_name: string;
  category_id: number | null;
  category_name?: string;
  unit: string;
  qty: number;
  target_unit_price_cents: number | null;
  notes: string;
}

export interface RfqQuoteItem {
  id?: number;
  quote_id?: number;
  rfq_item_id: number;
  product_id?: number | null;
  product_name?: string;
  unit?: string;
  unit_price_cents: number;
  qty: number;
  line_subtotal_cents: number;
  notes: string;
}

export interface RfqQuote {
  id: number;
  rfq_id: number;
  supplier_id: number;
  supplier_name?: string;
  supplier_avg_rating?: number;
  supplier_city?: string;
  supplier_state?: string;
  status: RfqQuoteStatus;
  currency: string;
  subtotal_cents: number;
  tax_cents: number;
  delivery_fee_cents: number;
  total_cents: number;
  lead_time_days: number;
  valid_until: string | null;
  message: string;
  items: RfqQuoteItem[];
  created_at: string;
  updated_at?: string;
}

export interface Rfq {
  id: number;
  rfq_number: string;
  restaurant_id: number;
  restaurant_name?: string;
  target_supplier_id: number | null;
  target_supplier_name?: string | null;
  title: string;
  description: string;
  needed_by_date: string | null;
  status: RfqStatus;
  accepted_quote_id: number | null;
  created_order_id: number | null;
  quote_count?: number;
  item_count?: number;
  my_quote?: RfqQuote | null;
  items: RfqItem[];
  quotes?: RfqQuote[];
  created_at: string;
  updated_at?: string;
}

export interface ParListItem {
  id?: number;
  par_list_id?: number;
  product_id: number;
  product_name?: string;
  sku?: string;
  unit?: string;
  supplier_id?: number;
  supplier_name?: string;
  category_slug?: string;
  base_price_cents?: number;
  stock_qty?: number;
  moq?: number;
  is_active?: boolean | number;
  par_qty: number;
  on_hand_qty: number;
  notes: string;
}

export interface ParList {
  id: number;
  restaurant_id?: number;
  name: string;
  description: string;
  frequency: ParFrequency;
  items: ParListItem[];
  item_count?: number;
  created_at: string;
  updated_at?: string;
}

export interface MessageItem {
  id: number;
  thread_id: number;
  sender_user_id: number;
  sender_name?: string;
  sender_role: UserRole;
  body: string;
  read_by_restaurant: boolean | number;
  read_by_supplier: boolean | number;
  created_at: string;
}

export interface MessageThread {
  id: number;
  subject: string;
  restaurant_id: number;
  restaurant_name?: string;
  supplier_id: number;
  supplier_name?: string;
  order_id: number | null;
  po_number?: string | null;
  rfq_id: number | null;
  rfq_number?: string | null;
  last_message_at: string;
  last_message_preview?: string;
  unread_count?: number;
  messages?: MessageItem[];
  created_at: string;
}

export interface NotificationItem {
  id: number;
  user_id?: number;
  category: string;
  title: string;
  body: string;
  link_url: string;
  is_read: boolean | number;
  created_at: string;
}

export interface SupplierDashboard {
  kpis: {
    revenue_cents: number;
    paid_revenue_cents?: number;
    active_orders: number;
    pending_orders?: number;
    total_orders?: number;
    low_stock_count: number;
    active_products?: number;
    open_rfqs?: number;
    avg_rating: number;
    review_count: number;
  };
  revenue_series: Array<{ label?: string; period?: string; date?: string; revenue_cents: number; order_count?: number }>;
  recent_orders: PurchaseOrder[];
  low_stock_products: Product[];
  open_rfqs: Rfq[];
}

export interface AdminAnalytics {
  kpis: {
    gmv_cents: number;
    paid_revenue_cents?: number;
    total_orders: number;
    delivered_orders?: number;
    cancelled_orders?: number;
    aov_cents: number;
    fulfillment_rate: number;
    active_suppliers?: number;
    active_restaurants?: number;
    paid_invoices?: number;
    open_rfqs?: number;
  };
  gmv_series: Array<{ label?: string; period?: string; date?: string; gmv_cents?: number; revenue_cents?: number; order_count?: number }>;
  category_mix: Array<{ category_name?: string; name?: string; slug?: string; gmv_cents?: number; revenue_cents?: number; order_count?: number; share_pct?: number }>;
  top_suppliers: Array<{
    supplier_id?: number;
    id?: number;
    business_name?: string;
    name?: string;
    gmv_cents?: number;
    revenue_cents?: number;
    order_count?: number;
    avg_rating?: number;
    verification_status?: VerificationStatus;
  }>;
}

export interface OutboxMessage {
  id?: string;
  to_email: string;
  subject: string;
  category?: string;
  html_body?: string;
  text_body?: string;
  sent_at?: string;
  created_at?: string;
  provider?: string;
}

export interface WebhookEventLog {
  id: number;
  event_id: string;
  provider: string;
  event_type: string;
  signature_valid: boolean | number;
  payload_json: string;
  invoice_id: number | null;
  processed_status: string;
  received_at: string;
}

export interface SupplierDetailResponse {
  supplier: SupplierProfile;
  products: Product[];
  reviews: Review[];
}
