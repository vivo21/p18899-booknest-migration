import { useEffect, useMemo, useState } from "react";
import { ApiError, fetchLoans, renewLoan, returnLoan } from "./api";
import {
  EMPTY_TEXT,
  ERROR_MESSAGES,
  LOADING_TEXT,
  LOAD_ERROR,
  STATUS_FILTER_OPTIONS,
  STATUS_LABELS,
  errorText,
  formatFine,
} from "./labels";
import type { LoanItem, LoanSummary } from "./types";

const EMPTY_SUMMARY: LoanSummary = {
  total: 0,
  active: 0,
  overdue: 0,
  returned: 0,
  fine_cents_open: 0,
};

export default function App() {
  const [allLoans, setAllLoans] = useState<LoanItem[]>([]);
  const [summary, setSummary] = useState<LoanSummary>(EMPTY_SUMMARY);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [actionError, setActionError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    setLoading(true);
    setError("");
    fetchLoans({ page: 1, page_size: 50 })
      .then((result) => {
        setAllLoans(result.items);
        setSummary(result.summary);
        setLoading(false);
      })
      .catch(() => {
        setError(LOAD_ERROR);
        setLoading(false);
      });
  }, [refreshKey]);

  const visibleLoans = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return allLoans.filter((loan) => {
      if (status !== "all" && loan.status !== status) {
        return false;
      }
      if (!needle) {
        return true;
      }
      return (
        loan.code.toLowerCase().includes(needle) ||
        loan.book_title.toLowerCase().includes(needle) ||
        loan.member_name.toLowerCase().includes(needle)
      );
    });
  }, [allLoans, query, status]);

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
    } catch (caught) {
      const detail = caught instanceof ApiError ? caught.detail : "request_failed";
      setActionError(ERROR_MESSAGES[detail] ?? errorText(detail));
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
                value={query}
                aria-label="按书名、读者或借阅编号搜索"
                onChange={(event) => setQuery(event.target.value)}
              />
            </label>
            <label className="field">
              <span>状态</span>
              <select
                data-testid="status-filter"
                value={status}
                onChange={(event) => setStatus(event.target.value)}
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

          {loading && <p className="notice" data-testid="loading-state">{LOADING_TEXT}</p>}
          {!loading && error && (
            <p className="notice notice-error" data-testid="error-state" role="alert">
              {error}
            </p>
          )}
          {!loading && !error && visibleLoans.length === 0 && (
            <p className="notice" data-testid="empty-state">{EMPTY_TEXT}</p>
          )}

          {!error && visibleLoans.length > 0 && (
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
                  {visibleLoans.map((loan) => (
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
