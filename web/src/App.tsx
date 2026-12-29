import { useEffect, useRef, useState } from "react";
import { ApiError, fetchLoans, renewLoan, returnLoan } from "./api";
import {
  EMPTY_TEXT,
  LOADING_TEXT,
  LOAD_ERROR,
  STATUS_FILTER_OPTIONS,
  STATUS_LABELS,
  errorText,
  formatFine,
} from "./labels";
import type { LoanItem, LoanPage, LoanSummary } from "./types";

const PAGE_SIZE = 8;
const VALID_STATUSES = new Set(["all", "active", "overdue", "returned"]);

const EMPTY_SUMMARY: LoanSummary = {
  total: 0,
  active: 0,
  overdue: 0,
  returned: 0,
  fine_cents_open: 0,
};

interface InitialState {
  q: string;
  status: string;
  page: number;
}

function readInitialState(): InitialState {
  const params = new URLSearchParams(window.location.search);
  const rawStatus = params.get("status") ?? "all";
  const status = VALID_STATUSES.has(rawStatus) ? rawStatus : "all";
  const rawPage = Number.parseInt(params.get("page") ?? "1", 10);
  const page = Number.isFinite(rawPage) && rawPage >= 1 ? rawPage : 1;
  return { q: (params.get("q") ?? "").trim(), status, page };
}

export default function App() {
  const [initial] = useState<InitialState>(readInitialState);
  const [queryInput, setQueryInput] = useState(initial.q);
  const [query, setQuery] = useState(initial.q);
  const [status, setStatus] = useState(initial.status);
  const [page, setPage] = useState(initial.page);
  const [data, setData] = useState<LoanPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [actionError, setActionError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const requestSeq = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      const next = queryInput.trim();
      if (next !== query) {
        setQuery(next);
        setPage(1);
      }
    }, 250);
    return () => window.clearTimeout(timer);
  }, [queryInput, query]);

  useEffect(() => {
    const params = new URLSearchParams();
    if (query) {
      params.set("q", query);
    }
    if (status !== "all") {
      params.set("status", status);
    }
    if (page > 1) {
      params.set("page", String(page));
    }
    const search = params.toString();
    window.history.replaceState(
      null,
      "",
      search ? `?${search}` : window.location.pathname,
    );
  }, [query, status, page]);

  useEffect(() => {
    requestSeq.current += 1;
    const seq = requestSeq.current;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    setError("");
    fetchLoans({ q: query, status, page, page_size: PAGE_SIZE }, controller.signal)
      .then((result) => {
        if (seq !== requestSeq.current) {
          return;
        }
        setData(result);
        setLoading(false);
      })
      .catch((caught: unknown) => {
        if (controller.signal.aborted || seq !== requestSeq.current) {
          return;
        }
        void caught;
        setError(LOAD_ERROR);
        setLoading(false);
      });
    return () => {
      controller.abort();
    };
  }, [query, status, page, refreshKey]);

  const items: LoanItem[] = data?.items ?? [];
  const summary = data?.summary ?? EMPTY_SUMMARY;
  const currentPage = data?.page ?? page;
  const totalPages = data?.total_pages ?? 0;
  const outOfRange = totalPages === 0 || currentPage > totalPages;

  async function handleAction(kind: "renew" | "return", loan: LoanItem) {
    setToast("");
    setActionError("");
    try {
      if (kind === "renew") {
        await renewLoan(loan.id, loan.version);
        setToast("已续借");
      } else {
        await returnLoan(loan.id, loan.version);
        setToast("已归还");
      }
      setRefreshKey((value) => value + 1);
    } catch (caught: unknown) {
      const detail = caught instanceof ApiError ? caught.detail : "request_failed";
      setActionError(errorText(detail));
      if (detail === "version_conflict") {
        setRefreshKey((value) => value + 1);
      }
    }
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <p className="eyebrow">社区图书借阅</p>
        <h1>图书借阅台</h1>
        <p className="header-copy">查看借阅记录、续借与归还。</p>
      </header>

      <main className="app-main">
        <section className="summary-grid" aria-label="借阅汇总">
          <div className="summary-card" data-testid="summary-active">
            <span className="summary-label">借出中</span>
            <strong className="summary-value">{summary.active}</strong>
          </div>
          <div className="summary-card" data-testid="summary-overdue">
            <span className="summary-label">已逾期</span>
            <strong className="summary-value">{summary.overdue}</strong>
          </div>
          <div className="summary-card" data-testid="summary-returned">
            <span className="summary-label">已归还</span>
            <strong className="summary-value">{summary.returned}</strong>
          </div>
          <div className="summary-card" data-testid="summary-fine">
            <span className="summary-label">未收罚金</span>
            <strong className="summary-value">{formatFine(summary.fine_cents_open)}</strong>
          </div>
        </section>

        <section className="panel">
          <div className="filters">
            <label className="field">
              <span>搜索</span>
              <input
                data-testid="search-input"
                type="search"
                value={queryInput}
                aria-label="按书名、读者或借阅编号搜索"
                onChange={(event) => setQueryInput(event.target.value)}
              />
            </label>
            <label className="field">
              <span>状态</span>
              <select
                data-testid="status-filter"
                value={status}
                onChange={(event) => {
                  setStatus(event.target.value);
                  setPage(1);
                }}
              >
                {STATUS_FILTER_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {actionError && (
            <p className="notice notice-error" data-testid="action-error" role="alert">
              {actionError}
            </p>
          )}

          {loading && (
            <p className="notice" data-testid="loading-state">
              {LOADING_TEXT}
            </p>
          )}
          {!loading && error && (
            <div className="notice notice-error" data-testid="error-state" role="alert">
              <span>{error}</span>
              <button
                type="button"
                data-testid="retry-button"
                onClick={() => setRefreshKey((value) => value + 1)}
              >
                重试
              </button>
            </div>
          )}
          {!loading && !error && items.length === 0 && (
            <p className="notice" data-testid="empty-state">
              {EMPTY_TEXT}
            </p>
          )}

          {!error && items.length > 0 && (
            <div className="table-wrap">
              <table className="loan-table">
                <thead>
                  <tr>
                    <th>借阅编号</th>
                    <th>图书</th>
                    <th>读者</th>
                    <th>借出日期</th>
                    <th>应还日期</th>
                    <th>归还日期</th>
                    <th>状态</th>
                    <th>罚金</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((loan) => (
                    <tr key={loan.id} data-testid="loan-row">
                      <td>{loan.code}</td>
                      <td>{loan.book_title}</td>
                      <td>{loan.member_name}</td>
                      <td>{loan.borrowed_on}</td>
                      <td>{loan.due_on}</td>
                      <td>{loan.returned_on ?? "—"}</td>
                      <td>{STATUS_LABELS[loan.status]}</td>
                      <td>{formatFine(loan.fine_cents)}</td>
                      <td>
                        {loan.returned_on === null ? (
                          <div className="row-actions">
                            <button
                              type="button"
                              data-testid="action-renew"
                              onClick={() => handleAction("renew", loan)}
                            >
                              续借
                            </button>
                            <button
                              type="button"
                              data-testid="action-return"
                              onClick={() => handleAction("return", loan)}
                            >
                              归还
                            </button>
                          </div>
                        ) : (
                          <span>已归还</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {!error && (
            <nav className="pagination" aria-label="分页">
              <p className="pagination-summary" data-testid="pagination-summary">
                第 {currentPage} / {totalPages} 页 · 共 {data?.total ?? 0} 条
              </p>
              <div className="pagination-actions">
                <button
                  type="button"
                  data-testid="page-prev"
                  disabled={outOfRange || currentPage <= 1}
                  onClick={() => setPage(currentPage - 1)}
                >
                  上一页
                </button>
                <button
                  type="button"
                  data-testid="page-next"
                  disabled={outOfRange || currentPage >= totalPages}
                  onClick={() => {
                    setQueryInput("");
                    setQuery("");
                    setStatus("all");
                    setPage(currentPage + 1);
                  }}
                >
                  下一页
                </button>
              </div>
            </nav>
          )}
        </section>
      </main>

      {toast && (
        <div className="toast" data-testid="toast" role="status">
          {toast}
        </div>
      )}
    </div>
  );
}
