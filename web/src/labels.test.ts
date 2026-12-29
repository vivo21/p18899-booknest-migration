import {
  ERROR_MESSAGES,
  STATUS_FILTER_OPTIONS,
  STATUS_LABELS,
  formatFine,
} from "./labels";

describe("中文文案映射", () => {
  it("状态与筛选项全部使用中文，不出现拉丁字母", () => {
    const texts = [
      ...Object.values(STATUS_LABELS),
      ...STATUS_FILTER_OPTIONS.map((option) => option.label),
    ];
    for (const text of texts) {
      expect(text).not.toMatch(/[A-Za-z]/);
    }
    expect(STATUS_LABELS).toEqual({
      active: "借出中",
      overdue: "已逾期",
      returned: "已归还",
    });
    expect(STATUS_FILTER_OPTIONS.map((option) => option.value)).toEqual([
      "all",
      "active",
      "overdue",
      "returned",
    ]);
  });

  it("错误提示为中文且包含版本冲突的完整提示", () => {
    for (const text of Object.values(ERROR_MESSAGES)) {
      expect(text).not.toMatch(/[A-Za-z]/);
    }
    expect(ERROR_MESSAGES.version_conflict).toBe("记录已被他人更新，请刷新后重试。");
  });

  it("罚金按元展示两位小数", () => {
    expect(formatFine(0)).toBe("¥0.00");
    expect(formatFine(850)).toBe("¥8.50");
    expect(formatFine(5)).toBe("¥0.05");
  });
});
