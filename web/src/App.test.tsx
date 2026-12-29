import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const payload = {
  items: [
    {
      id: 1,
      code: "L-1001",
      book_id: 1,
      book_title: "长夜将尽",
      member_id: 1,
      member_name: "周岚",
      borrowed_on: "2026-12-01",
      due_on: "2026-12-15",
      returned_on: null,
      status: "overdue",
      overdue: true,
      overdue_days: 14,
      fine_cents: 700,
      version: 1,
    },
    {
      id: 2,
      code: "L-1002",
      book_id: 2,
      book_title: "潮汐手记",
      member_id: 2,
      member_name: "方其",
      borrowed_on: "2026-12-10",
      due_on: "2026-12-24",
      returned_on: "2026-12-20",
      status: "returned",
      overdue: false,
      overdue_days: 0,
      fine_cents: 0,
      version: 1,
    },
  ],
  page: 1,
  page_size: 8,
  total: 2,
  total_pages: 1,
  as_of: "2026-12-29",
  summary: { total: 2, active: 0, overdue: 1, returned: 1, fine_cents_open: 700 },
};

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("借阅台页面", () => {
  it("渲染借阅记录、中文状态与罚金", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        status: 200,
        json: async () => payload,
      })),
    );
    render(<App />);
    expect(screen.getByRole("heading", { name: "图书借阅台" })).toBeInTheDocument();
    expect(await screen.findByText("长夜将尽")).toBeInTheDocument();
    expect(screen.getByText("潮汐手记")).toBeInTheDocument();
    const rows = screen.getAllByTestId("loan-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("已逾期");
    expect(rows[1]).toHaveTextContent("已归还");
    expect(screen.getByTestId("summary-overdue")).toHaveTextContent("已逾期1");
    expect(screen.getByTestId("summary-fine")).toHaveTextContent("未收罚金¥7.00");
  });
});
