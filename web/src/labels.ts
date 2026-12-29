import type { LoanStatus } from "./types";

export const STATUS_LABELS: Record<LoanStatus, string> = {
  active: "借出中",
  overdue: "已逾期",
  returned: "已归还",
};

export const STATUS_FILTER_OPTIONS = [
  { value: "all", label: "全部" },
  { value: "active", label: "借出中" },
  { value: "overdue", label: "已逾期" },
  { value: "returned", label: "已归还" },
];

export const ERROR_MESSAGES: Record<string, string> = {
  version_conflict: "记录已被他人更新，请刷新后重试。",
  copy_unavailable: "该书已无可借副本。",
  loan_limit_reached: "已达到可借上限。",
  member_has_overdue: "存在逾期未还图书，暂不能借阅。",
  overdue_cannot_renew: "已逾期，不能续借。",
  already_returned: "该借阅已归还。",
  invalid_return_date: "归还日期不能早于借阅日期。",
  book_not_found: "图书不存在。",
  member_not_found: "读者不存在。",
  not_found: "借阅记录不存在。",
  default: "操作失败，请稍后重试。",
};

export const LOAD_ERROR = "加载失败，请稍后重试。";
export const EMPTY_TEXT = "暂无借阅记录";
export const LOADING_TEXT = "加载中…";

export function errorText(detail: string): string {
  return ERROR_MESSAGES[detail] ?? ERROR_MESSAGES.default;
}

export function formatFine(cents: number): string {
  return `¥${(cents / 100).toFixed(2)}`;
}
