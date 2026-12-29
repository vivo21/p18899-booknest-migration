from __future__ import annotations

import re
import time
from datetime import timedelta

import httpx
import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright

from support import (
    DelayedApiProxy,
    LiveServer,
    e2e_snapshot,
    find_edge,
    make_db,
    utc_today,
    worktree_path,
)


@pytest.fixture(scope="module")
def live_server(tmp_path_factory):
    today = utc_today()
    tmp = tmp_path_factory.mktemp("e2e")
    _db_path, url = make_db(tmp, e2e_snapshot(today), "e2e.db")
    with LiveServer(worktree_path(), url, seed=False, require_static=True) as server:
        yield server


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        executable = find_edge()
        if executable:
            launched = playwright.chromium.launch(
                headless=True, executable_path=executable
            )
        else:
            launched = playwright.chromium.launch(headless=True)
        yield launched
        launched.close()


@pytest.fixture
def page(browser: Browser):
    context = browser.new_context(
        viewport={"width": 1440, "height": 900},
        locale="zh-CN",
        timezone_id="UTC",
    )
    tab = context.new_page()
    yield tab
    context.close()


def open_app(page: Page, base_url: str) -> None:
    page.goto(base_url, wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="图书借阅台")).to_be_visible()
    expect(page.get_by_test_id("loan-row").first).to_be_visible()


def today_iso() -> str:
    return utc_today().isoformat()


def test_main_view_summary_rows_pagination_and_labels(page: Page, live_server):
    open_app(page, live_server.base_url)
    expect(page.get_by_test_id("loan-row")).to_have_count(8)
    active = page.get_by_test_id("summary-active")
    expect(active).to_contain_text("借出中")
    expect(active).to_contain_text("11")
    overdue = page.get_by_test_id("summary-overdue")
    expect(overdue).to_contain_text("已逾期")
    expect(overdue).to_contain_text("2")
    returned = page.get_by_test_id("summary-returned")
    expect(returned).to_contain_text("已归还")
    expect(returned).to_contain_text("1")
    fine = page.get_by_test_id("summary-fine")
    expect(fine).to_contain_text("未收罚金")
    expect(fine).to_contain_text("¥4.00")
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("第 1 / 2 页")
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("共 14 条")
    expect(page.get_by_test_id("page-prev")).to_be_disabled()
    expect(page.get_by_test_id("page-next")).to_be_enabled()

    rows = page.get_by_test_id("loan-row")
    expect(rows.first).to_contain_text("已归还")
    expect(page.locator('[data-testid="loan-row"]', has_text="L-3012")).to_contain_text(
        "已逾期"
    )
    expect(page.locator('[data-testid="loan-row"]', has_text="L-3001")).to_contain_text(
        "借出中"
    )

    visible = page.locator("body").inner_text()
    assert "借出中" in visible and "已逾期" in visible and "已归还" in visible
    assert not re.findall(r"[A-Za-z]{4,}", visible), "主视图存在拉丁字母文案：{}".format(
        visible[:800]
    )


def test_search_is_server_side_url_synced_and_reload_restores(page: Page, live_server):
    open_app(page, live_server.base_url)
    query = "验收图书 长夜将尽"
    page.get_by_test_id("search-input").fill(query)
    expect(page.get_by_test_id("loan-row")).to_have_count(1)
    expect(page.get_by_test_id("loan-row")).to_contain_text("L-3011")
    page.wait_for_function(
        '''() => new URLSearchParams(window.location.search).get("q") === "验收图书 长夜将尽"'''
    )

    page.reload(wait_until="domcontentloaded")
    expect(page.get_by_test_id("search-input")).to_have_value(query)
    expect(page.get_by_test_id("loan-row")).to_have_count(1)
    expect(page.get_by_test_id("loan-row")).to_contain_text("L-3011")


def test_latest_search_response_wins(page: Page, live_server):
    delayed_query = "验收图书 长夜"
    latest_query = "验收图书 长夜将尽"
    with DelayedApiProxy(live_server.base_url, delayed_query) as proxy:
        open_app(page, proxy.base_url)
        page.get_by_test_id("search-input").fill(delayed_query)
        deadline = time.monotonic() + 8
        while not proxy.seen.is_set() and time.monotonic() < deadline:
            page.wait_for_timeout(50)
        assert proxy.seen.is_set(), "没有捕获到第一次搜索请求"

        page.get_by_test_id("search-input").fill(latest_query)
        expect(page.get_by_test_id("loan-row")).to_have_count(1)
        expect(page.get_by_test_id("loan-row")).to_contain_text("L-3011")

        proxy.release.set()
        page.wait_for_timeout(900)
        expect(page.get_by_test_id("loan-row")).to_have_count(1)
        expect(page.get_by_test_id("loan-row")).to_contain_text("L-3011")
        expect(page.get_by_test_id("loan-row")).not_to_contain_text("L-3010")
        assert page.get_by_test_id("search-input").input_value() == latest_query


def test_pagination_preserves_filters_and_url(page: Page, live_server):
    open_app(page, live_server.base_url)
    search = page.get_by_test_id("search-input")
    search.fill("验收图书甲")
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("共 9 条")
    page.get_by_test_id("status-filter").select_option("active")
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("共 9 条")
    expect(page.get_by_test_id("loan-row")).to_have_count(8)
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("第 1 / 2 页")

    page.get_by_test_id("page-next").click()
    expect(search).to_have_value("验收图书甲")
    expect(page.get_by_test_id("status-filter")).to_have_value("active")
    expect(page.get_by_test_id("loan-row")).to_have_count(1)
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("第 2 / 2 页")
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("共 9 条")
    expect(page.get_by_test_id("page-next")).to_be_disabled()
    url = page.url
    assert "status=active" in url and "page=2" in url and "q=" in url

    page.reload(wait_until="domcontentloaded")
    expect(page.get_by_test_id("search-input")).to_have_value("验收图书甲")
    expect(page.get_by_test_id("status-filter")).to_have_value("active")
    expect(page.get_by_test_id("loan-row")).to_have_count(1)
    expect(page.get_by_test_id("page-next")).to_be_disabled()

    page.get_by_test_id("page-prev").click()
    expect(page.get_by_test_id("loan-row")).to_have_count(8)
    expect(search).to_have_value("验收图书甲")
    expect(page.get_by_test_id("status-filter")).to_have_value("active")
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("第 1 / 2 页")


def test_renew_success_updates_row_and_shows_toast(page: Page, live_server):
    as_of = today_iso()
    with httpx.Client(base_url=live_server.base_url, timeout=10) as client:
        before = client.get(
            "/api/loans", params={"q": "L-3001", "as_of": as_of}
        ).json()["items"][0]
    expected_due = (
        __import__("datetime").date.fromisoformat(before["due_on"])
        + timedelta(days=14)
    ).isoformat()

    open_app(page, live_server.base_url)
    page.get_by_test_id("search-input").fill("L-3001")
    row = page.get_by_test_id("loan-row")
    expect(row).to_have_count(1)
    row.get_by_test_id("action-renew").click()
    expect(page.get_by_test_id("toast")).to_contain_text("已续借")
    expect(page.get_by_test_id("action-error")).to_have_count(0)
    page.wait_for_function(
        """(due) => { const row = document.querySelector('[data-testid="loan-row"]'); return !!row && row.innerText.includes(due); }""",
        arg=expected_due,
    )
    with httpx.Client(base_url=live_server.base_url, timeout=10) as client:
        after = client.get(
            "/api/loans", params={"q": "L-3001", "as_of": as_of}
        ).json()["items"][0]
    assert after["due_on"] == expected_due
    assert after["version"] == before["version"] + 1


def test_version_conflict_shows_error_and_refreshes_versions(page: Page, live_server):
    as_of = today_iso()
    open_app(page, live_server.base_url)
    page.get_by_test_id("search-input").fill("L-3002")
    row = page.get_by_test_id("loan-row")
    expect(row).to_have_count(1)

    with httpx.Client(base_url=live_server.base_url, timeout=10) as client:
        loan = client.get(
            "/api/loans", params={"q": "L-3002", "as_of": as_of}
        ).json()["items"][0]
        bumped = client.post(
            "/api/loans/{}/renew".format(loan["id"]),
            json={"version": loan["version"], "as_of": as_of},
        )
        assert bumped.status_code == 200, bumped.text
        assert bumped.json()["version"] == loan["version"] + 1

    row.get_by_test_id("action-renew").click()
    expect(page.get_by_test_id("action-error")).to_contain_text(
        "记录已被他人更新，请刷新后重试。"
    )
    assert "已续借" not in " ".join(page.get_by_test_id("toast").all_inner_texts())

    page.wait_for_timeout(900)
    page.get_by_test_id("action-renew").click()
    expect(page.get_by_test_id("toast")).to_contain_text("已续借")
    with httpx.Client(base_url=live_server.base_url, timeout=10) as client:
        final = client.get(
            "/api/loans", params={"q": "L-3002", "as_of": as_of}
        ).json()["items"][0]
    assert final["version"] == loan["version"] + 2


def test_empty_state_for_no_results(page: Page, live_server):
    open_app(page, live_server.base_url)
    page.get_by_test_id("search-input").fill("不存在的图书名称")
    expect(page.get_by_test_id("empty-state")).to_contain_text("暂无借阅记录")
    expect(page.get_by_test_id("loan-row")).to_have_count(0)
    expect(page.get_by_test_id("summary-active")).to_contain_text("0")


def test_load_error_state_and_retry(page: Page, live_server):
    pattern = re.compile(r".*/api/loans(?:\?.*)?$")
    page.route(
        pattern,
        lambda route: route.fulfill(
            status=500,
            content_type="application/json",
            body='{"detail":"server_error"}',
        ),
    )
    page.goto(live_server.base_url, wait_until="domcontentloaded")
    expect(page.get_by_test_id("error-state")).to_contain_text("加载失败，请稍后重试。")
    page.unroute(pattern)
    page.get_by_test_id("retry-button").click()
    expect(page.get_by_test_id("loan-row").first).to_be_visible()


def test_loading_state_visible_while_request_pending(page: Page, live_server):
    delayed_query = "验收图书 长夜将尽"
    with DelayedApiProxy(live_server.base_url, delayed_query) as proxy:
        open_app(page, proxy.base_url)
        page.get_by_test_id("search-input").fill(delayed_query)
        deadline = time.monotonic() + 8
        while not proxy.seen.is_set() and time.monotonic() < deadline:
            page.wait_for_timeout(50)
        assert proxy.seen.is_set(), "没有捕获到被延迟的列表请求"

        expect(page.get_by_test_id("loading-state")).to_be_visible()
        expect(page.get_by_test_id("loading-state")).to_contain_text("加载中")
        proxy.release.set()
        expect(page.get_by_test_id("loan-row")).to_have_count(1)
        expect(page.get_by_test_id("loan-row")).to_contain_text("L-3011")
        expect(page.get_by_test_id("loading-state")).to_have_count(0)


def test_return_success_updates_row_and_shows_toast(page: Page, tmp_path):
    as_of = today_iso()
    _db_path, url = make_db(tmp_path, e2e_snapshot(utc_today()), "return.db")
    with LiveServer(worktree_path(), url, seed=False, require_static=True) as server:
        with httpx.Client(base_url=server.base_url, timeout=10) as client:
            before = client.get(
                "/api/loans", params={"q": "L-3003", "as_of": as_of}
            ).json()["items"][0]
        assert before["returned_on"] is None
        assert before["version"] == 1
        assert before["status"] == "active"

        open_app(page, server.base_url)
        page.get_by_test_id("search-input").fill("L-3003")
        row = page.get_by_test_id("loan-row")
        expect(row).to_have_count(1)
        row.get_by_test_id("action-return").click()
        expect(page.get_by_test_id("toast")).to_contain_text("已归还")
        expect(page.get_by_test_id("action-error")).to_have_count(0)
        expect(row).to_contain_text("已归还")
        expect(row.get_by_test_id("action-return")).to_have_count(0)
        expect(row.get_by_test_id("action-renew")).to_have_count(0)
        page.wait_for_function(
            """(returned) => { const row = document.querySelector('[data-testid="loan-row"]'); return !!row && row.innerText.includes(returned); }""",
            arg=as_of,
        )

        with httpx.Client(base_url=server.base_url, timeout=10) as client:
            after = client.get(
                "/api/loans", params={"q": "L-3003", "as_of": as_of}
            ).json()["items"][0]
        assert after["returned_on"] == as_of
        assert after["status"] == "returned"
        assert after["version"] == before["version"] + 1


def test_invalid_url_status_and_page_fall_back_to_defaults(page: Page, live_server):
    page.goto(live_server.base_url + "/?status=bogus&page=0", wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="图书借阅台")).to_be_visible()
    expect(page.get_by_test_id("loan-row")).to_have_count(8)
    expect(page.get_by_test_id("status-filter")).to_have_value("all")
    expect(page.get_by_test_id("search-input")).to_have_value("")
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("第 1 / 2 页")
    expect(page.get_by_test_id("page-prev")).to_be_disabled()
    page.wait_for_function(
        '''() => {
            const p = new URLSearchParams(window.location.search);
            const s = p.get("status");
            const g = p.get("page");
            return (s === null || s === "all") && (g === null || g === "1") && s !== "bogus" && g !== "0";
        }'''
    )

    page.goto(live_server.base_url + "/?page=abc", wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="图书借阅台")).to_be_visible()
    expect(page.get_by_test_id("loan-row")).to_have_count(8)
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("第 1 / 2 页")
    expect(page.get_by_test_id("page-prev")).to_be_disabled()
    page.wait_for_function(
        '''() => {
            const p = new URLSearchParams(window.location.search);
            const g = p.get("page");
            return (g === null || g === "1") && g !== "abc";
        }'''
    )


def test_out_of_range_page_and_zero_total_disable_pagination(page: Page, live_server):
    page.goto(live_server.base_url + "/?page=9", wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="图书借阅台")).to_be_visible()
    expect(page.get_by_test_id("empty-state")).to_contain_text("暂无借阅记录")
    expect(page.get_by_test_id("loan-row")).to_have_count(0)
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("共 14 条")
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("/ 2 页")
    expect(page.get_by_test_id("page-prev")).to_be_disabled()
    expect(page.get_by_test_id("page-next")).to_be_disabled()

    open_app(page, live_server.base_url)
    page.get_by_test_id("search-input").fill("不存在的图书名称")
    expect(page.get_by_test_id("empty-state")).to_contain_text("暂无借阅记录")
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("共 0 条")
    expect(page.get_by_test_id("pagination-summary")).to_contain_text("/ 0 页")
    expect(page.get_by_test_id("page-prev")).to_be_disabled()
    expect(page.get_by_test_id("page-next")).to_be_disabled()
