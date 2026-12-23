export type UserRole = 'ADMIN' | 'ORGANIZER' | 'CUSTOMER';

export interface User {
  user_id: number;
  username: string;
  full_name: string;
  email: string;
  phone: string;
  role: UserRole;
  wallet_balance: number;
  active_tickets_count?: number;
  loyalty_points?: number;
  loyalty_tier?: 'BRONZE' | 'SILVER' | 'GOLD';
  loyalty_discount_pct?: number;
  unread_notifications?: number;
}

export interface Venue {
  venue_id: number;
  venue_code: string;
  name: string;
  district: string;
  address: string;
  capacity: number;
  venue_type: 'ARENA' | 'THEATER' | 'STADIUM' | 'AMPHITHEATER' | 'PALACE';
  latitude: number;
  longitude: number;
  mapped_seats?: number;
  active_events?: number;
}

export interface AddonItem {
  addon_id: number;
  addon_code: string;
  name: string;
  description: string;
  price: number;
  category: 'PARKING' | 'ENTRY' | 'MERCH' | 'LOUNGE';
}

export interface Category {
  category_id: number;
  slug: string;
  name: string;
  description: string;
}

export interface EventCatalogItem {
  event_id: number;
  event_code: string;
  title: string;
  artist: string;
  description: string;
  event_date: string;
  doors_open: string;
  base_price: number;
  service_fee: number;
  poster_url: string;
  is_featured: number;
  status: 'ON_SALE' | 'SOLD_OUT' | 'CANCELLED' | 'COMPLETED';
  venue_id: number;
  venue_name: string;
  venue_district: string;
  venue_type: string;
  category_id: number;
  category_slug: string;
  category_name: string;
  organizer_id: number;
  organizer_name: string;
  total_seats: number;
  sold_seats: number;
  seats_left: number;
  min_price: number;
  max_price: number;
  avg_rating: number;
  review_count: number;
  resale_count?: number;
}

export interface SeatTier {
  section_name: string;
  tier_code: 'VIP' | 'LOWER' | 'BALCONY';
  color_hex: string;
  display_order: number;
  seat_price: number;
  total: number;
  available: number;
}

export interface SeatItem {
  seat_id: number;
  section_id: number;
  section_name: string;
  tier_code: 'VIP' | 'LOWER' | 'BALCONY';
  color_hex: string;
  display_order: number;
  row_label: string;
  seat_number: number;
  x_pos: number;
  y_pos: number;
  is_accessible: number;
  seat_price: number;
  seat_status: 'AVAILABLE' | 'SOLD';
  hold_status?: 'NONE' | 'MINE' | 'OTHER';
  hold_expires_at?: string | null;
  resale_listing_id?: number | null;
  resale_price?: number | null;
  resale_original_price?: number | null;
  resale_seller?: string | null;
  resale_seller_id?: number | null;
}

export interface ScheduleSlot {
  schedule_id: number;
  slot_time: string;
  title: string;
  detail: string;
  display_order: number;
}

export interface ResaleListingItem {
  listing_id: number;
  ticket_id: number;
  seller_id: number;
  event_id: number;
  original_price: number;
  asking_price: number;
  status: string;
  created_at: string;
  seller_name: string;
  seller_username: string;
  ticket_code: string;
  event_code: string;
  event_title: string;
  event_date: string;
  poster_url: string;
  venue_name: string;
  seat_id: number;
  row_label: string;
  seat_number: number;
  section_name: string;
  tier_code: string;
  color_hex: string;
}

export interface SplitShareItem {
  share_id: number;
  user_id: number;
  seat_id: number;
  amount_due: number;
  status: 'PENDING' | 'PAID' | 'DECLINED';
  paid_at: string | null;
  full_name: string;
  username: string;
  row_label: string;
  seat_number: number;
  section_name: string;
}

export interface SplitGroupItem {
  split_id: number;
  split_code: string;
  event_id: number;
  organizer_user_id: number;
  total_amount: number;
  status: 'PENDING' | 'COMPLETED' | 'CANCELLED';
  created_at: string;
  event_title: string;
  event_date: string;
  poster_url: string;
  venue_name: string;
  organizer_name: string;
  shares: SplitShareItem[];
}

export interface NotificationItem {
  notif_id: number;
  kind: 'SPLIT_INVITE' | 'WAITLIST_OPEN' | 'RESALE_SOLD' | 'SEAT_UPGRADED' | 'LOYALTY_REWARD' | 'SYSTEM';
  title: string;
  body: string;
  ref_id: number | null;
  is_read: number;
  created_at: string;
}

export interface LoyaltyInfo {
  points: number;
  tier: 'BRONZE' | 'SILVER' | 'GOLD';
  discount_pct: number;
  next_tier: string | null;
  points_to_next: number;
  redeemable_uzs: number;
  history: Array<{ entry_id: number; points_delta: number; reason: string; created_at: string }>;
}

export interface ReviewItem {
  review_id: number;
  rating: number;
  comment: string;
  created_at: string;
  full_name: string;
  username: string;
}

export interface TicketItem {
  ticket_id: number;
  ticket_code: string;
  holder_name: string;
  price_paid: number;
  ticket_status: 'VALID' | 'USED' | 'REFUNDED';
  checked_in_at: string | null;
  created_at: string;
  order_id: number;
  order_code: string;
  order_status: string;
  discount_amount: number;
  order_total: number;
  event_id: number;
  event_code: string;
  event_title: string;
  artist: string;
  event_date: string;
  doors_open: string;
  poster_url: string;
  event_status: string;
  venue_name: string;
  venue_address: string;
  section_name: string;
  tier_code: string;
  color_hex: string;
  seat_id?: number;
  row_label: string;
  seat_number: number;
  resale_listing_id?: number | null;
  resale_asking_price?: number | null;
}

export interface TraceStep {
  step: string;
  detail: string;
}

export interface OrderHistoryItem {
  order_id: number;
  order_code: string;
  subtotal_amount: number;
  discount_amount: number;
  service_fee_total: number;
  total_amount: number;
  order_status: string;
  created_at: string;
  event_code: string;
  event_title: string;
  event_date: string;
  venue_name: string;
  promo_code: string | null;
  seat_count: number;
  addons_summary?: string | null;
}

export interface SqlQueryMeta {
  id: string;
  category: string;
  title: string;
  purpose: string;
  sqlite_sql: string;
  oracle_sql: string;
  is_dml: boolean;
}
