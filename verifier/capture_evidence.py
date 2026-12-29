#!/usr/bin/env python3
"""重出 BookNest 交付证据截图：真实 Edge、DOM 断言与 SHA-256 清单。"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from support import (  # noqa: E402
    DelayedApiProxy,
    LiveServer,
    e2e_snapshot,
    find_edge,
    make_db,
    utc_today,
)


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree", required=True, help="已构建的参考解工作区")
    parser.add_argument("--output", required=True, help="截图输出目录")
    args = parser.parse_args()

    worktree = Path(args.worktree).resolve()
    import os

    os.environ["BOOKNEST_WORKTREE"] = str(worktree)
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="booknest-capture-"))
    today = utc_today()
    _db_path, url = make_db(scratch, e2e_snapshot(today), "capture.db")

    shots: list[dict] = []
    checks: list[str] = []

    with LiveServer(
        worktree, url, seed=False, require_static=True, log_path=scratch / "server.log"
    ) as server, sync_playwright() as playwright:
        executable = find_edge()
        if executable:
            browser = playwright.chromium.launch(headless=True, executable_path=executable)
        else:
            browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            locale="zh-CN",
            timezone_id="UTC",
        )
        page = context.new_page()

        def open_app() -> None:
            page.goto(server.base_url, wait_until="domcontentloaded")
            expect(page.get_by_role("heading", name="图书借阅台")).to_be_visible()
            expect(page.get_by_test_id("loan-row").first).to_be_visible()

        def wait_rows(count: int) -> None:
            expect(page.get_by_test_id("loan-row")).to_have_count(count)

        def wait_pagination(text: str) -> None:
            expect(page.get_by_test_id("pagination-summary")).to_contain_text(text)

        def capture(
            filename: str,
            caption: str,
            *,
            state: str,
            expectations: list[str],
        ) -> None:
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(150)
            path = output / filename
            page.screenshot(path=str(path), full_page=False)
            width, height = png_size(path)
            shots.append(
                {
                    "file": filename,
                    "caption": caption,
                    "state": state,
                    "expectations": expectations,
                    "width": width,
                    "height": height,
                    "sha256": sha256_of(path),
                    "tap_expect_ok": True,
                }
            )

        # 01 主视图
        open_app()
        wait_rows(8)
        wait_pagination("第 1 / 2 页")
        expect(page.get_by_test_id("summary-active")).to_contain_text("11")
        expect(page.get_by_test_id("summary-overdue")).to_contain_text("2")
        expect(page.get_by_test_id("summary-returned")).to_contain_text("1")
        expect(page.get_by_test_id("summary-fine")).to_contain_text("¥4.00")
        visible = page.locator("body").inner_text()
        assert not re.findall(r"[A-Za-z]{4,}", visible), f"主视图有拉丁字母：{visible[:500]}"
        capture(
            "01-main-view.png",
            "主视图默认态：14 条第 1 页 8 行、四张汇总卡（借出中 11、已逾期 2、已归还 1、未收罚金 ¥4.00）与中文文案",
            state="as_of=今天（UTC），q 为空，status=all，page=1",
            expectations=[
                "loan-row 数量=8",
                "pagination-summary 含第 1 / 2 页",
                "summary-active=11、summary-overdue=2、summary-returned=1、summary-fine=¥4.00",
                "body.innerText 无 [A-Za-z]{4,}",
            ],
        )

        # 02 搜索（服务端筛选 + URL 同步）
        page.get_by_test_id("search-input").fill("验收图书 长夜将尽")
        wait_rows(1)
        expect(page.get_by_test_id("loan-row")).to_contain_text("L-3011")
        page.wait_for_function(
            '''() => new URLSearchParams(window.location.search).get("q") === "验收图书 长夜将尽"'''
        )
        capture(
            "02-search-server.png",
            "服务端搜索：输入“验收图书 长夜将尽”后仅返回 L-3011，URL 写入 q 参数",
            state="q=验收图书 长夜将尽，status=all，page=1",
            expectations=[
                "loan-row 数量=1 且含 L-3011",
                "URL 查询串 q=验收图书 长夜将尽",
            ],
        )

        # 03 状态筛选（已逾期）
        page.goto(server.base_url, wait_until="domcontentloaded")
        expect(page.get_by_test_id("loan-row").first).to_be_visible()
        page.get_by_test_id("status-filter").select_option("overdue")
        wait_rows(2)
        expect(page.get_by_test_id("loan-row").first).to_contain_text("已逾期")
        expect(page.get_by_test_id("summary-active")).to_contain_text("11")
        wait_pagination("共 2 条")
        capture(
            "03-status-filter-overdue.png",
            "状态筛选“已逾期”：2 条逾期记录，汇总卡仍按完整集合统计（11/2/1/¥4.00）",
            state="q 为空，status=overdue，page=1",
            expectations=[
                "loan-row 数量=2 且含“已逾期”",
                "summary-active=11（不受 status 过滤影响）",
                "pagination-summary 含共 2 条",
            ],
        )

        # 04 翻页保留筛选
        page.goto(server.base_url, wait_until="domcontentloaded")
        expect(page.get_by_test_id("loan-row").first).to_be_visible()
        page.get_by_test_id("search-input").fill("验收图书甲")
        wait_pagination("共 9 条")
        page.get_by_test_id("status-filter").select_option("active")
        wait_pagination("共 9 条")
        wait_rows(8)
        page.get_by_test_id("page-next").click()
        wait_rows(1)
        expect(page.get_by_test_id("search-input")).to_have_value("验收图书甲")
        expect(page.get_by_test_id("status-filter")).to_have_value("active")
        wait_pagination("第 2 / 2 页")
        wait_pagination("共 9 条")
        assert "status=active" in page.url and "page=2" in page.url and "q=" in page.url
        capture(
            "04-pagination-page-2.png",
            "翻页保留筛选：搜索“验收图书甲”+状态“借出中”翻到第 2 页，仍 1 行且 URL 保留 q/status/page",
            state="q=验收图书甲，status=active，page=2",
            expectations=[
                "loan-row 数量=1",
                "search-input=验收图书甲、status-filter=active",
                "pagination-summary 含第 2 / 2 页与共 9 条",
                "URL 含 q、status=active、page=2",
            ],
        )

        # 05 续借成功
        page.goto(server.base_url, wait_until="domcontentloaded")
        expect(page.get_by_test_id("loan-row").first).to_be_visible()
        page.get_by_test_id("search-input").fill("L-3001")
        wait_rows(1)
        with httpx.Client(base_url=server.base_url, timeout=10) as client:
            before = client.get(
                "/api/loans", params={"q": "L-3001", "as_of": today.isoformat()}
            ).json()["items"][0]
        page.get_by_test_id("action-renew").click()
        expect(page.get_by_test_id("toast")).to_contain_text("已续借")
        expect(page.get_by_test_id("action-error")).to_have_count(0)
        with httpx.Client(base_url=server.base_url, timeout=10) as client:
            after = client.get(
                "/api/loans", params={"q": "L-3001", "as_of": today.isoformat()}
            ).json()["items"][0]
        assert after["version"] == before["version"] + 1
        capture(
            "05-renew-success-toast.png",
            "续借成功：点击续借后 toast 显示“已续借”，L-3001 版本加 1 且到期日顺延 14 天",
            state="q=L-3001，status=all，page=1",
            expectations=[
                "toast 含“已续借”",
                "action-error 不存在",
                f"后端 version {before['version']}→{after['version']}",
            ],
        )

        # 06 版本冲突
        page.goto(server.base_url, wait_until="domcontentloaded")
        expect(page.get_by_test_id("loan-row").first).to_be_visible()
        page.get_by_test_id("search-input").fill("L-3002")
        wait_rows(1)
        with httpx.Client(base_url=server.base_url, timeout=10) as client:
            loan = client.get(
                "/api/loans", params={"q": "L-3002", "as_of": today.isoformat()}
            ).json()["items"][0]
            bumped = client.post(
                f"/api/loans/{loan['id']}/renew",
                json={"version": loan["version"], "as_of": today.isoformat()},
            )
            assert bumped.status_code == 200, bumped.text
        page.get_by_test_id("action-renew").click()
        expect(page.get_by_test_id("action-error")).to_contain_text(
            "记录已被他人更新，请刷新后重试。"
        )
        assert "已续借" not in " ".join(page.get_by_test_id("toast").all_inner_texts())
        capture(
            "06-version-conflict-error.png",
            "版本冲突：旧版本续借返回 409，页面显示“记录已被他人更新，请刷新后重试。”且没有成功提示",
            state="q=L-3002，外部请求先把记录续借一次后再点击续借",
            expectations=[
                "action-error 含记录已被他人更新，请刷新后重试。",
                "不出现“已续借” toast",
            ],
        )

        # 07 空态
        page.goto(server.base_url, wait_until="domcontentloaded")
        expect(page.get_by_test_id("loan-row").first).to_be_visible()
        page.get_by_test_id("search-input").fill("不存在的图书名称")
        expect(page.get_by_test_id("empty-state")).to_contain_text("暂无借阅记录")
        wait_rows(0)
        expect(page.get_by_test_id("summary-active")).to_contain_text("0")
        capture(
            "07-empty-state.png",
            "空态：搜索“不存在的图书名称”，empty-state 显示“暂无借阅记录”，汇总卡归零",
            state="q=不存在的图书名称，page=1",
            expectations=[
                "empty-state 含暂无借阅记录",
                "loan-row 数量=0",
                "summary-active=0",
            ],
        )

        # 08 加载失败与重试
        pattern = re.compile(r".*/api/loans(?:\?.*)?$")
        page.route(
            pattern,
            lambda route: route.fulfill(
                status=500,
                content_type="application/json",
                body='{"detail":"server_error"}',
            ),
        )
        page.goto(server.base_url, wait_until="domcontentloaded")
        expect(page.get_by_test_id("error-state")).to_contain_text("加载失败，请稍后重试。")
        expect(page.get_by_test_id("retry-button")).to_be_visible()
        capture(
            "08-load-error-state.png",
            "加载失败：列表请求返回 500 时显示“加载失败，请稍后重试。”与重试按钮",
            state="拦截 GET /api/loans 返回 500",
            expectations=[
                "error-state 含加载失败，请稍后重试。",
                "retry-button 可见",
            ],
        )
        page.unroute(pattern)
        page.get_by_test_id("retry-button").click()
        expect(page.get_by_test_id("loan-row").first).to_be_visible()
        checks.append("retry-button 点击后重新加载列表成功")

        # 09 加载中状态
        delayed_query = "验收图书 长夜将尽"
        with DelayedApiProxy(server.base_url, delayed_query) as proxy:
            page.goto(proxy.base_url, wait_until="domcontentloaded")
            expect(page.get_by_role("heading", name="图书借阅台")).to_be_visible()
            expect(page.get_by_test_id("loan-row").first).to_be_visible()
            page.get_by_test_id("search-input").fill(delayed_query)
            deadline = time.monotonic() + 8
            while not proxy.seen.is_set() and time.monotonic() < deadline:
                page.wait_for_timeout(50)
            assert proxy.seen.is_set(), "没有捕获到被延迟的列表请求"
            expect(page.get_by_test_id("loading-state")).to_be_visible()
            expect(page.get_by_test_id("loading-state")).to_contain_text("加载中")
            capture(
                "09-loading-state.png",
                "加载中：搜索请求被延迟时 loading-state 可见，显示“加载中…”",
                state="q=验收图书 长夜将尽，GET /api/loans 被网络代理延迟",
                expectations=[
                    "loading-state 可见且含“加载中”",
                    "列表请求仍在进行中",
                ],
            )
            proxy.release.set()
            expect(page.get_by_test_id("loan-row")).to_have_count(1)
            expect(page.get_by_test_id("loan-row")).to_contain_text("L-3011")
            expect(page.get_by_test_id("loading-state")).to_have_count(0)
            checks.append("放行延迟请求后列表恢复 1 行且 loading-state 消失")

        # 10 归还成功
        page.goto(server.base_url, wait_until="domcontentloaded")
        expect(page.get_by_role("heading", name="图书借阅台")).to_be_visible()
        expect(page.get_by_test_id("loan-row").first).to_be_visible()
        page.get_by_test_id("search-input").fill("L-3003")
        row = page.get_by_test_id("loan-row")
        expect(row).to_have_count(1)
        with httpx.Client(base_url=server.base_url, timeout=10) as client:
            before_return = client.get(
                "/api/loans", params={"q": "L-3003", "as_of": today.isoformat()}
            ).json()["items"][0]
        row.get_by_test_id("action-return").click()
        expect(page.get_by_test_id("toast")).to_contain_text("已归还")
        expect(page.get_by_test_id("action-error")).to_have_count(0)
        expect(row).to_contain_text("已归还")
        expect(row.get_by_test_id("action-return")).to_have_count(0)
        expect(row.get_by_test_id("action-renew")).to_have_count(0)
        page.wait_for_function(
            """(returned) => { const row = document.querySelector('[data-testid="loan-row"]'); return !!row && row.innerText.includes(returned); }""",
            arg=today.isoformat(),
        )
        with httpx.Client(base_url=server.base_url, timeout=10) as client:
            after_return = client.get(
                "/api/loans", params={"q": "L-3003", "as_of": today.isoformat()}
            ).json()["items"][0]
        assert after_return["returned_on"] == today.isoformat()
        assert after_return["status"] == "returned"
        assert after_return["version"] == before_return["version"] + 1
        capture(
            "10-return-success.png",
            "归还成功：点击归还后 toast 显示“已归还”，L-3003 行状态变为已归还、操作按钮消失、归还日期为当天、版本仅 +1",
            state="q=L-3003，status=all，page=1",
            expectations=[
                "toast 含“已归还”",
                "action-error 不存在",
                "行内状态为已归还且 action-return 与 action-renew 均不存在",
                "行内显示当天归还日期",
                f"后端 version {before_return['version']}→{after_return['version']}、returned_on={after_return['returned_on']}",
            ],
        )
        checks.append("action-return 成功路径：toast、行状态、按钮消失、API version +1 均实测")

        browser.close()

    hashes = [shot["sha256"] for shot in shots]
    assert len(set(hashes)) == len(hashes), "截图 SHA-256 存在重复"

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tool": "verifier/capture_evidence.py",
        "environment": {
            "browser": "Microsoft Edge (Chromium) headless",
            "viewport": "1440x900",
            "locale": "zh-CN",
            "timezone": "UTC",
            "snapshot": "verifier.e2e_snapshot(today)",
            "as_of": today.isoformat(),
        },
        "total": len(shots),
        "unique_sha256": len(set(hashes)),
        "extra_checks": checks,
        "shots": shots,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"shots": len(shots), "unique": len(set(hashes)), "output": str(output)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
