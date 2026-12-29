export interface UserRecord {
  id: number;
  phone?: string;
  email?: string;
  full_name: string;
  role: 'buyer' | 'supplier' | 'driver' | 'warehouse_ops' | 'admin';
  language: 'en' | 'hi';
  buyer_org_id?: number | null;
  supplier_org_id?: number | null;
}

export interface BuyerOrg {
  id: number;
  business_name: string;
  business_type: string;
  fssai_number: string;
  gst_registered: number;
  gstin: string;
  pan: string;
  address_line: string;
  city: string;
  state: string;
  postal_code: string;
  dock_instructions: string;
  kyc_status: string;
  is_pro_member: number;
  credit_limit_paise: number;
  credit_used_paise: number;
  credit_days: number;
  wallet_balance_paise: number;
}

export interface SupplierOrg {
  id: number;
  business_name: string;
  is_first_party: number;
  specialty: string;
  city: string;
  state: string;
  fssai_number?: string;
  fssai_expiry?: string;
  gstin?: string;
  kyc_status: string;
  pickup_bay_instructions: string;
  pickup_hours: string;
  avg_rating: number;
  review_count: number;
}

export interface Offer {
  id: number;
  master_product_id?: number | null;
  supplier_org_id: number;
  supplier_name: string;
  is_first_party: number;
  supplier_city: string;
  sku: string;
  title_override?: string;
  price_paise: number;
  mrp_paise?: number;
  moq: number;
  stock_qty: number;
  lead_hours: number;
  delivery_available: number;
  pickup_available: number;
  avg_rating: number;
  review_count: number;
  is_sponsored: number;
  price_tiers: number[][];
  pickup_hours?: string;
  pickup_bay_instructions?: string;
}

export interface CatalogItem {
  listing_type: 'master' | 'independent';
  id: string;
  master_product_id: number | null;
  title_en: string;
  title_hi: string;
  brand: string;
  category_slug: string;
  category_name_en: string;
  hsn_code: string;
  gst_rate_bps: number;
  unit: string;
  pack_size: string;
  emoji: string;
  is_perishable: boolean;
  is_organic: boolean;
  seller_count: number;
  has_first_party: boolean;
  is_sponsored: boolean;
  buy_box_offer: Offer;
}

export interface OrderRecord {
  id: number;
  po_number: string;
  buyer_name: string;
  supplier_name: string;
  driver_name?: string;
  is_first_party: number;
  fulfillment_mode: 'delivery' | 'pickup';
  slot_label: string;
  status: string;
  payment_method: string;
  payment_status: string;
  subtotal_paise: number;
  cgst_paise: number;
  sgst_paise: number;
  igst_paise: number;
  delivery_fee_paise: number;
  total_paise: number;
  balance_due_paise: number;
  net_payout_paise: number;
  payout_status: string;
  handover_otp_plain: string;
  destination_address: string;
  dock_instructions?: string;
  pickup_bay_instructions?: string;
  pickup_hours?: string;
  credit_note_paise: number;
  grn_short_note?: string;
  created_at: string;
  items: Array<{ name: string; qty: number; unit_price_paise: number; line_subtotal_paise: number; hsn: string; gst_rate_bps: number }>;
  events: Array<{ status: string; note: string; at: string }>;
}

export interface NavigationInfo {
  order_id: number;
  po_number: string;
  fulfillment_mode: 'delivery' | 'pickup';
  nav_mode: string;
  cta_label: string;
  origin: { label: string; lat: number; lng: number };
  destination: { label: string; lat: number; lng: number };
  instructions: string;
  distance_km: number;
  eta_minutes: number;
  eta_label: string;
  google_maps_directions_url: string;
  google_maps_search_url: string;
}
