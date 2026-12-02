export interface Category {
  slug: string;
  name: string;
  icon?: string;
  order: number;
  is_sensitive: boolean;
}

export interface PostImage {
  id: string;
  image: string;
  thumbnail?: string;
  order: number;
  uploaded_at: string;
}

/** An administration office where found items are handed in and collected */
export interface HandoverOffice {
  id: number;
  name: string;
  location: string;
  hours: string;
  phone: string;
  /** Admin endpoints only */
  is_active?: boolean;
  order?: number;
}

export function officeLabel(office: HandoverOffice): string {
  return office.location ? `${office.name} (${office.location})` : office.name;
}

export type ClaimStatus = "pending" | "directed" | "handed_over" | "rejected";

/** A student's own claim, as /posts/claims/mine/ returns it */
export interface MyClaim {
  id: string;
  post_id: string;
  post_title: string;
  post_type: PostType;
  message: string;
  status: ClaimStatus;
  status_display: string;
  office: HandoverOffice | null;
  admin_note: string;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export type PostType = "LOST" | "FOUND";

export type PostStatus =
  | "PENDING"
  | "APPROVED"
  | "REJECTED"
  | "INFO_REQUESTED"
  | "EXPIRED"
  | "RETURNED"
  | "HIDDEN";

export interface Post {
  id: string;
  title: string;
  post_type: PostType;
  category: string;
  category_name?: string;
  description?: string;
  last_seen_place: string;
  last_seen_time: string;
  hidden_proof?: string;
  reward_amount: string | number;
  custody_location?: string;
  handover_office?: HandoverOffice | null;
  inform_admin_privately?: boolean;
  status: PostStatus;
  admin_remarks?: string;
  images: PostImage[];
  author_name?: string;
  author_registration_number?: string;
  author?: {
    id: string;
    email: string;
    full_name: string;
    registration_number: string;
    department: string;
    program_year: string;
    hostel?: string;
    phone?: string;
    is_banned: boolean;
  };
  author_email?: string;
  is_sla_breached?: boolean;
  reviewed_by_email?: string;
  assigned_to?: string | null;
  assigned_to_email?: string | null;
  /** Found reports started from a QR sticker: the registered item and its owner */
  registered_item?: {
    id: string;
    name: string;
    owner_name: string;
    owner_email: string;
    owner_registration_number: string;
  } | null;
  reviewed_at?: string;
  audit_history?: Array<{
    id: string;
    admin_email?: string;
    action: string;
    previous_status?: string;
    new_status?: string;
    notes?: string;
    created_at: string;
  }>;
  created_at: string;
  updated_at?: string;
  expires_at?: string;
}

export interface AbuseReport {
  id: string;
  post: string;
  post_title?: string;
  post_status?: PostStatus;
  reporter?: string;
  reporter_name?: string;
  reporter_email?: string;
  reason: "spam" | "fake" | "inappropriate" | "other";
  description?: string;
  is_resolved: boolean;
  resolved_by_email?: string;
  created_at: string;
}

export interface AdminStats {
  users: {
    total: number;
    students: number;
    banned: number;
    new_this_week: number;
  };
  posts: {
    total: number;
    lost: number;
    found: number;
    pending: number;
    approved: number;
    info_requested: number;
    returned: number;
    rejected: number;
    hidden: number;
    sla_breached: number;
  };
  abuse_reports: {
    pending: number;
  };
  category_breakdown: Array<{
    slug: string;
    name: string;
    posts_count: number;
  }>;
  recent_activity: Array<{
    id: string;
    post_title?: string;
    admin_email?: string;
    action: string;
    notes?: string;
    created_at: string;
  }>;
  review_sla_hours: number;
  trends: {
    daily: Array<{ date: string; lost: number; found: number; registrations: number }>;
    avg_hours_to_return: number | null;
    returns_measured: number;
    avg_hours_to_first_review: number | null;
    reviews_measured: number;
  };
}
