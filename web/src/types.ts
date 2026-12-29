export type LoanStatus = "active" | "overdue" | "returned";

export interface LoanItem {
  id: number;
  code: string;
  book_id: number;
  book_title: string;
  member_id: number;
  member_name: string;
  borrowed_on: string;
  due_on: string;
  returned_on: string | null;
  status: LoanStatus;
  overdue: boolean;
  overdue_days: number;
  fine_cents: number;
  version: number;
}

export interface LoanSummary {
  total: number;
  active: number;
  overdue: number;
  returned: number;
  fine_cents_open: number;
}

export interface LoanPage {
  items: LoanItem[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  as_of: string;
  summary: LoanSummary;
}

export interface LoanQuery {
  q?: string;
  status?: string;
  page?: number;
  page_size?: number;
}
