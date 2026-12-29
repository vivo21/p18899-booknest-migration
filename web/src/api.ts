import type { LoanItem, LoanPage, LoanQuery } from "./types";

export class ApiError extends Error {
  status: number;
  detail: string;
  current?: LoanItem;

  constructor(message: string, status: number, detail: string, current?: LoanItem) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.current = current;
  }
}

export function buildLoansUrl(query: LoanQuery): string {
  const params = new URLSearchParams();
  const q = query.q?.trim();
  if (q) {
    params.set("q", q);
  }
  if (query.status && query.status !== "all") {
    params.set("status", query.status);
  }
  params.set("page", String(query.page ?? 1));
  params.set("page_size", String(query.page_size ?? 8));
  return `/api/loans?${params.toString()}`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    let payload: Record<string, unknown> = {};
    try {
      payload = (await response.json()) as Record<string, unknown>;
    } catch {
      payload = {};
    }
    const rawDetail = payload.detail;
    const detail = typeof rawDetail === "string" ? rawDetail : "request_failed";
    throw new ApiError(detail, response.status, detail, payload.current as LoanItem | undefined);
  }
  return (await response.json()) as T;
}

export function fetchLoans(query: LoanQuery, signal?: AbortSignal): Promise<LoanPage> {
  return request<LoanPage>(buildLoansUrl(query), { signal });
}

export function renewLoan(
  loanId: number,
  version: number,
  signal?: AbortSignal,
): Promise<LoanItem> {
  return request<LoanItem>(`/api/loans/${loanId}/renew`, {
    method: "POST",
    body: JSON.stringify({ version }),
    signal,
  });
}

export function returnLoan(
  loanId: number,
  version: number,
  signal?: AbortSignal,
): Promise<LoanItem> {
  return request<LoanItem>(`/api/loans/${loanId}/return`, {
    method: "POST",
    body: JSON.stringify({ version }),
    signal,
  });
}
