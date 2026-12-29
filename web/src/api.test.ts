import { afterEach, describe, expect, it, vi } from "vitest";
import { buildLoansUrl, fetchLoans } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("借阅接口封装", () => {
  it("把筛选与分页参数编码进查询串", () => {
    const url = buildLoansUrl({
      q: "  长夜 将尽 ",
      status: "overdue",
      page: 2,
      page_size: 8,
    });
    const parsed = new URL(url, "http://localhost");
    expect(parsed.pathname).toBe("/api/loans");
    expect(parsed.searchParams.get("q")).toBe("长夜 将尽");
    expect(parsed.searchParams.get("status")).toBe("overdue");
    expect(parsed.searchParams.get("page")).toBe("2");
    expect(parsed.searchParams.get("page_size")).toBe("8");
  });

  it("默认分页与全部状态", () => {
    const parsed = new URL(buildLoansUrl({}), "http://localhost");
    expect(parsed.searchParams.get("status")).toBeNull();
    expect(parsed.searchParams.get("page")).toBe("1");
    expect(parsed.searchParams.get("page_size")).toBe("8");
  });

  it("接口失败时抛出带错误码的异常", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: false,
        status: 422,
        json: async () => ({ detail: "invalid_status" }),
      })),
    );
    await expect(fetchLoans({})).rejects.toMatchObject({
      status: 422,
      detail: "invalid_status",
    });
  });
});
