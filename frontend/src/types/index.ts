// ── Auth ──
export interface User {
  id: number;
  email: string;
  full_name: string | null;
  is_active: boolean;
  is_admin: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

// ── Products ──
export interface Product {
  product_id: number;
  product_name: string;
  aisle_id: number | null;
  department_id: number | null;
  price: number;
  image_url: string | null;
  description: string | null;
  stock_quantity: number;
  is_active: boolean;
  created_at: string;
}

export interface ProductDetail extends Product {
  aisle: { aisle_id: number; aisle: string } | null;
  department: { department_id: number; department: string } | null;
}

export interface ProductListResponse {
  items: Product[];
  total: number;
  page: number;
  page_size: number;
}

export interface Department {
  department_id: number;
  department: string;
}

export interface Aisle {
  aisle_id: number;
  aisle: string;
}

// ── Cart ──
export interface CartItem {
  id: number;
  product_id: number;
  quantity: number;
  product_name: string | null;
  unit_price: number | null;
}

export interface CartResponse {
  items: CartItem[];
  total_items: number;
  total_amount: number;
}

// ── Orders ──
export interface OrderItem {
  id: number;
  product_id: number;
  quantity: number;
  unit_price: number;
  reordered: boolean;
}

export interface Order {
  order_id: number;
  user_id: number;
  status: string;
  total_amount: number;
  created_at: string;
  items: OrderItem[];
}

export interface OrderListResponse {
  items: Order[];
  total: number;
  page: number;
  page_size: number;
}

// ── Events ──
export interface TrackEvent {
  event_type: "view" | "click" | "add_to_cart" | "purchase" | "search";
  session_id?: string;
  event_data?: Record<string, unknown>;
  page_url?: string;
  product_id?: number;
}
