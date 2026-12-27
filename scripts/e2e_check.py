#!/usr/bin/env python3
"""Playwright E2E check for 왕글씨 휴무일 계산기 (360px mobile viewport).

Checks
  - default view + family link view (?type=2&start=2026-12-27&label=아버지) + work-day case
  - zero horizontal scroll, zero clipped/overlapping text, zero console errors
  - calendar prev/next, type buttons, date input, label, copy-link (clipboard), localStorage
  - JSON-LD FAQPage/WebApplication parse

Usage:
  python3 scripts/e2e_check.py [--base URL] [--shots DIR]
When --base is given (e.g. the live GitHub Pages URL) it skips the local server.
"""
from __future__ import annotations

import argparse
import datetime as dt
import functools
import http.server
import json
import os
import sys
import threading
import urllib.parse

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
WORKSPACE = os.path.abspath(os.path.join(ROOT, "..", ".."))
_SYSLIBS = os.path.join(WORKSPACE, "tmp", "syslibs", "usr", "lib", "x86_64-linux-gnu")
if os.path.isdir(_SYSLIBS):
    os.environ["LD_LIBRARY_PATH"] = _SYSLIBS + ((":" + os.environ["LD_LIBRARY_PATH"]) if os.environ.get("LD_LIBRARY_PATH") else "")
KST = dt.timezone(dt.timedelta(hours=9))
FIXED_NOW = dt.datetime(2026, 12, 27, 14, 30, tzinfo=KST)  # 오늘 = 2026-12-27 (일)

fails = 0
passes = 0


def check(cond: bool, msg: str) -> None:
    global fails, passes
    if cond:
        passes += 1
    else:
        fails += 1
        print("FAIL:", msg)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # silence
        pass


def start_server() -> tuple[http.server.ThreadingHTTPServer, str]:
    handler = functools.partial(QuietHandler, directory=ROOT)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{port}/"


OVERFLOW_JS = r"""
() => {
  const vw = window.innerWidth;
  const issues = [];
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    if (r.left < -0.5 || r.right > vw + 0.5) {
      issues.push(`out-of-viewport ${el.tagName}.${el.className} ${r.left.toFixed(1)}..${r.right.toFixed(1)}`);
    }
    if (el.children.length === 0) {
      const txt = (el.textContent || '').trim();
      if (txt && el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1) {
        issues.push(`clipped-x ${el.tagName}.${el.className} ${el.scrollWidth}>${el.clientWidth} "${txt.slice(0, 24)}"`);
      }
      if (txt && el.clientHeight > 0 && el.scrollHeight > el.clientHeight + 1) {
        issues.push(`clipped-y ${el.tagName}.${el.className} ${el.scrollHeight}>${el.clientHeight} "${txt.slice(0, 24)}"`);
      }
    }
  }
  const groups = [
    [...document.querySelectorAll('#weekStrip > *')],
    [...document.querySelectorAll('#calDays > .cal-cell')],
    [...document.querySelectorAll('.type-btns > .type-btn')],
    [...document.querySelectorAll('.cal-nav > button')],
    [...document.querySelectorAll('main > section, main > details, main > button, main > footer')],
  ];
  const hit = (a, b) => {
    const x = Math.min(a.right, b.right) - Math.max(a.left, b.left);
    const y = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    return x > 0.6 && y > 0.6;
  };
  groups.forEach((g, gi) => {
    const rects = g.filter(e => e.getClientRects().length).map(e => ({ e, r: e.getBoundingClientRect() }));
    for (let i = 0; i < rects.length; i++) for (let j = i + 1; j < rects.length; j++) {
      if (hit(rects[i].r, rects[j].r)) {
        issues.push(`overlap group${gi}: ${rects[i].e.className} <-> ${rects[j].e.className}`);
      }
    }
  });
  return {
    scrollWidth: document.documentElement.scrollWidth,
    bodyScrollWidth: document.body.scrollWidth,
    vw, issues,
  };
}
"""


def layout_check(page, label: str) -> None:
    res = page.evaluate(OVERFLOW_JS)
    check(res["scrollWidth"] <= 360 and res["bodyScrollWidth"] <= 360,
          f"[{label}] horizontal scroll: scrollWidth={res['scrollWidth']} body={res['bodyScrollWidth']} vw={res['vw']}")
    check(len(res["issues"]) == 0, f"[{label}] layout issues: {json.dumps(res['issues'], ensure_ascii=False)[:600]}")


def new_page(browser, base: str):
    ctx = browser.new_context(
        viewport={"width": 360, "height": 800},
        device_scale_factor=2,
        is_mobile=True,
        has_touch=True,
        locale="ko-KR",
        timezone_id="Asia/Seoul",
        permissions=["clipboard-read", "clipboard-write"],
    )
    page = ctx.new_page()
    errors: list[str] = []
    page.on("console", lambda m: errors.append(f"console:{m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))
    try:
        page.clock.install(time=FIXED_NOW)
    except Exception as e:  # older playwright fallback: real clock
        print("clock.install unavailable:", e)
    return ctx, page, errors


def goto(page, url: str) -> None:
    page.goto(url, wait_until="load")
    page.wait_for_selector("#todayStatus")
    page.wait_for_timeout(150)


def txt(page, sel: str) -> str:
    return page.inner_text(sel).strip().replace("\u00a0", " ")


def screenshot(page, shots_dir: str, name: str) -> None:
    os.makedirs(shots_dir, exist_ok=True)
    page.screenshot(path=os.path.join(shots_dir, name), full_page=False)
    page.screenshot(path=os.path.join(shots_dir, name.replace(".png", "_full.png")), full_page=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--shots", default=os.path.join(ROOT, "..", "..", "tmp", "shiftcalc"))
    args = ap.parse_args()

    srv = None
    if args.base:
        base = args.base if args.base.endswith("/") else args.base + "/"
    else:
        srv, base = start_server()
    print("base:", base)

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ---------------- T1: default page (no params, fresh localStorage) ----------------
        ctx, page, errors = new_page(browser, base)
        goto(page, base)
        check("왕글씨 휴무일 계산기" in page.title(), f"[T1] title: {page.title()}")
        check(page.locator("h1").count() == 1 and "왕글씨 휴무일 계산기" in page.inner_text("h1"), "[T1] single h1")
        meta_desc = page.get_attribute('meta[name="description"]', "content") or ""
        check(len(meta_desc) >= 70, f"[T1] meta description length {len(meta_desc)}")
        check(page.get_attribute('meta[property="og:title"]', "content") != "", "[T1] og:title present")
        check(page.get_attribute('link[rel="manifest"]', "href") == "manifest.webmanifest", "[T1] manifest link")
        ld = page.evaluate("""() => [...document.querySelectorAll('script[type="application/ld+json"]')].map(s => JSON.parse(s.textContent))""")
        types = [x.get("@type") for x in ld]
        check("WebApplication" in types and "FAQPage" in types, f"[T1] JSON-LD types {types}")
        faq = next(x for x in ld if x.get("@type") == "FAQPage")
        check(len(faq["mainEntity"]) == 5, f"[T1] FAQ count {len(faq['mainEntity'])}")
        # default: 기준 휴무일 = 오늘, 격일 → 오늘은 쉬는 날
        check("오늘 (12월 27일 일)" == txt(page, "#todayDate"), f"[T1] todayDate '{txt(page, '#todayDate')}'")
        check(txt(page, "#todayStatus") == "쉬는 날" and txt(page, "#todaySub") == "(휴무)", "[T1] default off card")
        check("is-off" in page.get_attribute("#todayCard", "class"), "[T1] off class")
        check(txt(page, "#ruleThisMonth") == "이번 달(12월): 홀수일 휴무", f"[T1] rule this '{txt(page, '#ruleThisMonth')}'")
        check(txt(page, "#ruleNextMonth") == "다음 달(1월): 짝수일 휴무 (1월 2일 토)", f"[T1] rule next '{txt(page, '#ruleNextMonth')}'")
        check("12월 29일 (화)" in txt(page, "#nextOff") and "2일 뒤" in txt(page, "#nextOff"), f"[T1] nextOff '{txt(page, '#nextOff')}'")
        check(page.locator("#weekStrip > *").count() == 7, "[T1] 7 day cells")
        check(page.locator("#settings").is_visible() and page.evaluate("document.getElementById('settings').open") is True,
              "[T1] settings open on first visit")
        check(page.locator("#calDays .cal-cell.off").count() == 16, f"[T1] Dec off cells {page.locator('#calDays .cal-cell.off').count()}")
        check(page.locator("#calDays .cal-cell.today").count() == 1, "[T1] today cell in calendar")
        layout_check(page, "T1 default")
        screenshot(page, args.shots, "e2e_default_viewport.png")
        check(len(errors) == 0, f"[T1] console errors: {errors}")
        ctx.close()

        # ---------------- T2: family link (?type=2&start=2026-12-27&label=아버지) ----------------
        ctx, page, errors = new_page(browser, base)
        fam_url = base + "?" + urllib.parse.urlencode({"type": "2", "start": "2026-12-27", "label": "아버지"})
        goto(page, fam_url)
        check(page.locator("#familyChip").is_visible() and txt(page, "#familyChip") == "아버지 휴무표",
              f"[T2] family chip '{txt(page, '#familyChip') if page.locator('#familyChip').is_visible() else 'hidden'}'")
        check(not page.locator("#settings").is_visible(), "[T2] settings hidden in family mode")
        check(page.locator("#toggleSettingsBtn").is_visible(), "[T2] toggle settings button visible")
        check(txt(page, "#todayStatus") == "쉬는 날" and txt(page, "#todaySub") == "(휴무)", "[T2] today off")
        check(txt(page, "#todayDate") == "오늘 (12월 27일 일)", f"[T2] todayDate '{txt(page, '#todayDate')}'")
        check(txt(page, "#ruleThisMonth") == "이번 달(12월): 홀수일 휴무", f"[T2] rule this '{txt(page, '#ruleThisMonth')}'")
        check(txt(page, "#ruleNextMonth") == "다음 달(1월): 짝수일 휴무 (1월 2일 토)", f"[T2] rule next '{txt(page, '#ruleNextMonth')}'")
        week = page.evaluate("""() => [...document.querySelectorAll('#weekStrip > .week-day')].map(e => [e.querySelector('.wn').textContent, e.querySelector('.ws').textContent, e.classList.contains('is-today')])""")
        expected_week = [["27", "휴무", True], ["28", "근무", False], ["29", "휴무", False], ["30", "근무", False], ["31", "휴무", False], ["1", "근무", False], ["2", "휴무", False]]
        check(week == expected_week, f"[T2] week strip {week}")
        off_days_dec = page.evaluate("""() => [...document.querySelectorAll('#calDays .cal-cell.off .cal-num')].map(e => e.textContent)""")
        check(off_days_dec == [str(x) for x in range(1, 32, 2)], f"[T2] Dec off days {off_days_dec[:5]}...")
        check(txt(page, "#calTitle") == "2026년 12월" and txt(page, "#calRule") == "이 달: 홀수일 휴무", "[T2] cal Dec")
        layout_check(page, "T2 family")
        screenshot(page, args.shots, "e2e_family_viewport.png")
        # calendar next month
        page.click("#nextMonth")
        off_days_jan = page.evaluate("""() => [...document.querySelectorAll('#calDays .cal-cell.off .cal-num')].map(e => e.textContent)""")
        check(txt(page, "#calTitle") == "2027년 1월" and txt(page, "#calRule") == "이 달: 짝수일 휴무",
              f"[T2] cal Jan '{txt(page, '#calTitle')}' / '{txt(page, '#calRule')}'")
        check(off_days_jan == [str(x) for x in range(2, 31, 2)], f"[T2] Jan off days {off_days_jan[:5]}...")
        layout_check(page, "T2 family Jan")
        page.click("#prevMonth")
        check(txt(page, "#calTitle") == "2026년 12월", "[T2] cal back to Dec")
        page.click("#prevMonth")
        check(txt(page, "#calTitle") == "2026년 11월", f"[T2] cal prev Nov '{txt(page, '#calTitle')}'")
        layout_check(page, "T2 family Nov")
        # toggle settings reveal
        page.click("#toggleSettingsBtn")
        check(page.locator("#settings").is_visible(), "[T2] settings revealed by toggle")
        check(page.locator("#toggleSettingsBtn").is_hidden(), "[T2] toggle hidden after open")
        layout_check(page, "T2 settings open")
        check(len(errors) == 0, f"[T2] console errors: {errors}")
        ctx.close()

        # ---------------- T3: work-day case (?type=2&start=2026-12-26 → today 12-27 work) ----------------
        ctx, page, errors = new_page(browser, base)
        goto(page, base + "?type=2&start=2026-12-26")
        check(txt(page, "#todayStatus") == "근무일" and txt(page, "#todaySub") == "(일하는 날)", f"[T3] work card '{txt(page, '#todayStatus')}'")
        check("is-work" in page.get_attribute("#todayCard", "class"), "[T3] is-work class")
        check(txt(page, "#ruleThisMonth") == "이번 달(12월): 짝수일 휴무", f"[T3] rule this '{txt(page, '#ruleThisMonth')}'")
        check(txt(page, "#ruleNextMonth") == "다음 달(1월): 홀수일 휴무 (1월 1일 금)", f"[T3] rule next '{txt(page, '#ruleNextMonth')}'")
        check("12월 28일 (월)" in txt(page, "#nextOff") and "내일" in txt(page, "#nextOff"), f"[T3] nextOff '{txt(page, '#nextOff')}'")
        check(page.locator("#familyChip").is_hidden() or not page.locator("#familyChip").is_visible() or txt(page, "#familyChip") == "우리 가족 휴무표",
              f"[T3] chip without label '{txt(page, '#familyChip')}'")
        layout_check(page, "T3 work")
        screenshot(page, args.shots, "e2e_work_viewport.png")
        check(len(errors) == 0, f"[T3] console errors: {errors}")
        ctx.close()

        # ---------------- T4: settings interaction + copy link + persistence ----------------
        ctx, page, errors = new_page(browser, base)
        goto(page, base)
        page.click('.type-btn[data-type="3"]')
        check(page.get_attribute('.type-btn[data-type="3"]', "aria-pressed") == "true", "[T4] type 3 pressed")
        check(txt(page, "#ruleThisMonth") == "이번 달(12월): 3일·6일·9일 … 휴무", f"[T4] type3 rule this '{txt(page, '#ruleThisMonth')}'")
        check(txt(page, "#ruleNextMonth") == "다음 달(1월): 2일·5일·8일 … 휴무 (1월 2일 토)", f"[T4] type3 rule next '{txt(page, '#ruleNextMonth')}'")
        check(page.locator("#weekStrip > *").nth(3).inner_text().find("휴무") >= 0, "[T4] type3 12-30 off in strip")
        page.fill("#startDate", "2026-12-28")
        check(txt(page, "#todayStatus") == "근무일", f"[T4] after start=12-28 today work ('{txt(page, '#todayStatus')}')")
        page.fill("#labelInput", "어머니")
        page.click("#copyLinkBtn")
        page.wait_for_timeout(250)
        clip = page.evaluate("() => navigator.clipboard.readText()")
        expected_link = base + "?" + urllib.parse.urlencode({"type": "3", "start": "2026-12-28", "label": "어머니"})
        check(clip == expected_link, f"[T4] clipboard '{clip}' vs '{expected_link}'")
        check(page.input_value("#linkInput") == expected_link, "[T4] link box shows generated link")
        check(page.locator("#linkBox").is_visible(), "[T4] link box visible")
        check("복사" in txt(page, "#toast") and page.locator("#toast.show").count() == 1, f"[T4] toast '{txt(page, '#toast')}'")
        layout_check(page, "T4 after settings")
        screenshot(page, args.shots, "e2e_settings_viewport.png")
        # reload → saved state, settings collapsed
        goto(page, base)
        check(page.get_attribute('.type-btn[data-type="3"]', "aria-pressed") == "true", "[T4] persisted type 3")
        check(page.input_value("#startDate") == "2026-12-28" and page.input_value("#labelInput") == "어머니", "[T4] persisted date/label")
        check(page.evaluate("document.getElementById('settings').open") is False, "[T4] settings collapsed on revisit")
        check(txt(page, "#todayStatus") == "근무일", "[T4] persisted state renders work day")
        check(len(errors) == 0, f"[T4] console errors: {errors}")
        ctx.close()

        # ---------------- T5: family link saved → home-screen open without params keeps family settings ----------------
        ctx, page, errors = new_page(browser, base)
        goto(page, fam_url)
        goto(page, base)
        check(txt(page, "#todayStatus") == "쉬는 날" and txt(page, "#ruleThisMonth") == "이번 달(12월): 홀수일 휴무",
              f"[T5] saved family state kept ('{txt(page, '#todayStatus')}' / '{txt(page, '#ruleThisMonth')}')")
        check(page.locator("#familyChip").is_hidden() or not page.locator("#familyChip").is_visible(), "[T5] non-family mode hides chip")
        check(page.locator("#settings").is_visible() and page.evaluate("document.getElementById('settings').open") is False,
              "[T5] settings available but collapsed")
        layout_check(page, "T5 home revisit")
        check(len(errors) == 0, f"[T5] console errors: {errors}")
        ctx.close()

        # ---------------- T6: service worker (PWA) ----------------
        ctx, page, errors = new_page(browser, base)
        goto(page, base)
        try:
            page.wait_for_function("() => navigator.serviceWorker && navigator.serviceWorker.getRegistrations().then(r => r.length > 0)", timeout=4000)
            ok_sw = True
        except Exception as e:
            ok_sw = False
            print("sw check note:", str(e)[:120])
        if base.startswith("http://127.0.0.1") or base.startswith("https://"):
            check(ok_sw, "[T6] service worker registered")
        ctx.close()

        # ---------------- T7: 4근2휴(6일 주기) + 날짜 비우기 복구 + 잘못된 파라미터 ----------------
        ctx, page, errors = new_page(browser, base)
        goto(page, base)
        check(page.locator(".type-btn[data-type='6']").count() == 1, "[T7] 4근2휴 button present")
        page.click('.type-btn[data-type="6"]')
        check(page.get_attribute('.type-btn[data-type="6"]', "aria-pressed") == "true", "[T7] type 6 pressed")
        check(txt(page, "#ruleThisMonth") == "이번 달(12월): 3·4일, 9·10일, 15·16일 … 휴무", f"[T7] type6 rule this '{txt(page, '#ruleThisMonth')}'")
        check(txt(page, "#ruleNextMonth") == "다음 달(1월): 2·3일, 8·9일, 14·15일 … 휴무 (1월 2일 토)", f"[T7] type6 rule next '{txt(page, '#ruleNextMonth')}'")
        check(txt(page, "#todayStatus") == "쉬는 날" and "12월 28일" in txt(page, "#nextOff") and "내일" in txt(page, "#nextOff"), f"[T7] type6 today/next '{txt(page, '#todayStatus')}' / '{txt(page, '#nextOff')}'")
        check("휴무" in page.locator("#weekStrip > *").nth(1).inner_text(), "[T7] type6 tomorrow (12-28) off in strip")
        check("근무" in page.locator("#weekStrip > *").nth(2).inner_text(), "[T7] type6 12-29 work in strip")
        check(page.locator("#calDays .cal-cell.off").count() == 10, f"[T7] type6 Dec off cells {page.locator('#calDays .cal-cell.off').count()}")
        check("첫째 날" in txt(page, "#startHint"), f"[T7] type6 start hint '{txt(page, '#startHint')[:40]}'")
        layout_check(page, "T7 type6")
        # 날짜 입력을 비우면 화면 값이 기준일로 되돌아오고 안내 토스트가 뜬다 (화면·계산 불일치 방지)
        page.fill("#startDate", "")
        page.wait_for_timeout(150)
        check(page.input_value("#startDate") == "2026-12-27", f"[T7] cleared date restored: '{page.input_value('#startDate')}'")
        check("다시" in txt(page, "#toast"), f"[T7] cleared date toast '{txt(page, '#toast')}'")
        check(page.evaluate("window.ShiftOffCalc.getState().start") == "2026-12-27", "[T7] state start kept")
        check(len(errors) == 0, f"[T7] console errors: {errors}")
        ctx.close()

        # 잘못된 파라미터(?type=9)는 가족 링크로 보지 않는다
        ctx, page, errors = new_page(browser, base)
        goto(page, base + "?type=9")
        check(page.evaluate("window.ShiftOffCalc.getState().familyMode") is False, "[T7] invalid ?type=9 not family mode")
        check(page.locator("#settings").is_visible(), "[T7] invalid ?type=9 keeps settings visible")
        ctx.close()

        # 4근2휴 가족 링크도 그대로 동작한다
        ctx, page, errors = new_page(browser, base)
        goto(page, base + "?type=6&start=2026-12-27&label=" + urllib.parse.quote("아버지"))
        check(txt(page, "#familyChip") == "아버지 휴무표" and not page.locator("#settings").is_visible(), "[T7] type6 family link mode")
        check(txt(page, "#ruleThisMonth") == "이번 달(12월): 3·4일, 9·10일, 15·16일 … 휴무", f"[T7] type6 family rule '{txt(page, '#ruleThisMonth')}'")
        layout_check(page, "T7 type6 family")
        check(len(errors) == 0, f"[T7] console errors: {errors}")
        ctx.close()

        browser.close()

    if srv:
        srv.shutdown()

    print(f"e2e_check: {passes} PASS / {fails} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
