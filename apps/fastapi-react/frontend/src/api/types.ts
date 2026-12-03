// Mirrors helpdesk/schemas.py (the FastAPI response models).

export const STATUSES = ['open', 'pending', 'resolved', 'closed'] as const;
export const PRIORITIES = ['low', 'normal', 'high', 'urgent'] as const;
export type Status = (typeof STATUSES)[number];
export type Priority = (typeof PRIORITIES)[number];
export type View = 'all' | 'mine' | 'unassigned' | 'urgent';
export type Sort = 'newest' | 'oldest' | 'priority';

export interface User {
  id: number;
  username: string;
  display_name: string;
  role: 'admin' | 'agent';
}

export interface Customer {
  id: number;
  name: string;
  email: string;
  company: string;
}

export interface Meta {
  users: User[];
  customers: Customer[];
}

export interface TicketRow {
  id: number;
  subject: string;
  status: Status;
  priority: Priority;
  customer_id: number;
  customer_name: string;
  assignee_id: number | null;
  assignee_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface TicketPage {
  total: number;
  items: TicketRow[];
}

export interface Facets {
  status: Record<Status, number>;
}

export type ViewCounts = Record<View, number>;

export interface Attachment {
  id: number;
  filename: string;
  content_type: string;
  size: number;
  uploaded_at: string;
}

export interface TimelineItem {
  kind: 'description' | 'comment' | 'event';
  id: string;
  at: string;
  author: string;
  author_role: 'customer' | 'user';
  body: string | null;
  field: string | null;
  old_value: string | null;
  new_value: string | null;
}

export interface TicketDetail extends TicketRow {
  description: string;
  contact_email: string;
  customer_email: string;
  customer_company: string;
  attachments: Attachment[];
  timeline: TimelineItem[];
}

export interface TicketPatch {
  subject?: string;
  status?: Status;
  priority?: Priority;
  assignee_id?: number | null;
  contact_email?: string;
}

export interface BoardColumn {
  status: Status;
  total: number;
  tickets: TicketRow[];
}

export interface Board {
  columns: BoardColumn[];
}

export interface Tile {
  value: number;
  trend: number | null;
}

export interface Dashboard {
  open_tickets: Tile;
  urgent_open: Tile;
  created_today: Tile;
  resolved_week: Tile;
  by_status: Record<Status, number>;
  per_day: { date: string; count: number }[];
  top_customers: { id: number; name: string; company: string; count: number }[];
}

export interface TicketFilters {
  view: View;
  q: string;
  status: Status[];
  priority: Priority[];
  assignee: string[]; // 'unassigned' or a user id
  sort: Sort;
}
