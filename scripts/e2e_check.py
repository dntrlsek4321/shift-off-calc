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
import urllib.request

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
        accept_downloads=True,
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


def png_size(data: bytes):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


CARD_META_JS = r"""
() => {
  const r = ShareCard.render('shift', ShiftOffCalc.buildShiftCardData(), { lang: 'ko' });
  const m = r.model, l = r.layout;
  return {
    value: m.value, valueLabel: m.valueLabel, subject: m.subject, title: m.title,
    pill: m.pill ? m.pill.text : null,
    metrics: m.metrics, actions: m.actions,
    filename: m.filename, shareTitle: m.shareTitle, shareText: m.shareText,
    offCount: Object.keys(m.visual.calendar.offMap).length,
    warnings: l.warnings, truncated: l.texts.filter(t => t.truncated).map(t => t.name),
    w: r.canvas.width, h: r.canvas.height,
  };
}
"""


def card_meta(page) -> dict:
    return page.evaluate(CARD_META_JS)


def save_download(dl, shots_dir: str, name: str) -> bytes:
    os.makedirs(shots_dir, exist_ok=True)
    path = os.path.join(shots_dir, name)
    dl.save_as(path)
    with open(path, "rb") as fh:
        return fh.read()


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

        # ---------------- T8: 공유용 진단 카드 ('달력 이미지로 저장·공유') ----------------
        print("[T8] share card button → 1080×1080 canvas / download")
        card_cases = [
            # tag, query, expected value / nextOff metric / next-month rule / cycle / off count
            ("type2", "?type=2&start=2026-12-27", "휴무 16일", "12월 29일", "짝수일 휴무", "격일", 16),
            ("type3", "?type=3&start=2026-12-27", "휴무 10일", "12월 30일", "2일·5일·8일 … 휴무", "2근1휴", 10),
            ("type4", "?type=4&start=2026-12-27", "휴무 8일", "12월 31일", "4일·8일·12일 … 휴무", "3근1휴", 8),
            ("type6", "?type=6&start=2026-12-27", "휴무 10일", "12월 28일", "2·3일, 8·9일 … 휴무", "4근2휴", 10),
        ]
        for tag, qs, exp_value, exp_next, exp_rule, exp_cycle, exp_cnt in card_cases:
            ctx, page, errors = new_page(browser, base)
            goto(page, base + qs)
            btn = page.locator("#shiftCardBtn")
            check(btn.count() == 1 and btn.is_visible(), f"[T8 {tag}] share button visible")
            check(txt(page, "#shiftCardBtn") == "달력 이미지로 저장·공유", f"[T8 {tag}] button label '{txt(page, '#shiftCardBtn')}'")
            box = btn.bounding_box()
            check(box is not None and box["height"] >= 44 and box["width"] >= 200, f"[T8 {tag}] button size ≥44px ({box})")
            meta = card_meta(page)
            check(meta["w"] == 1080 and meta["h"] == 1080, f"[T8 {tag}] canvas 1080×1080 ({meta['w']}×{meta['h']})")
            check(meta["warnings"] == [], f"[T8 {tag}] layout warnings 0: {meta['warnings']}")
            check(meta["truncated"] == [], f"[T8 {tag}] truncated 0: {meta['truncated']}")
            check(meta["value"] == exp_value, f"[T8 {tag}] value '{meta['value']}' vs '{exp_value}'")
            check(meta["metrics"][0]["value"] == exp_next, f"[T8 {tag}] next off metric '{meta['metrics'][0]['value']}' vs '{exp_next}'")
            check(meta["metrics"][1]["value"] == exp_rule, f"[T8 {tag}] next rule metric '{meta['metrics'][1]['value']}' vs '{exp_rule}'")
            check(meta["metrics"][2]["value"] == exp_cycle, f"[T8 {tag}] cycle metric '{meta['metrics'][2]['value']}' vs '{exp_cycle}'")
            check(meta["offCount"] == exp_cnt, f"[T8 {tag}] off days {meta['offCount']} vs {exp_cnt}")
            check(meta["pill"] == "오늘 12월 27일 (일) · 휴무", f"[T8 {tag}] today pill '{meta['pill']}'")
            check(meta["filename"] == "sleepspacelab-shift-202612.png", f"[T8 {tag}] filename '{meta['filename']}'")
            with page.expect_download(timeout=15000) as dl_info:
                btn.click()
            dl = dl_info.value
            check(dl.suggested_filename == "sleepspacelab-shift-202612.png", f"[T8 {tag}] download filename '{dl.suggested_filename}'")
            raw = save_download(dl, args.shots, f"card_{tag}.png")
            check(len(raw) > 20000, f"[T8 {tag}] downloaded PNG size {len(raw)}")
            check(png_size(raw) == (1080, 1080), f"[T8 {tag}] downloaded PNG 1080×1080 ({png_size(raw)})")
            page.wait_for_timeout(120)
            check(page.evaluate("document.getElementById('shiftCardBtn').disabled") is False, f"[T8 {tag}] button re-enabled")
            check("저장했어요" in txt(page, "#toast"), f"[T8 {tag}] toast '{txt(page, '#toast')}'")
            layout_check(page, f"T8 {tag}")
            check(len(errors) == 0, f"[T8 {tag}] console errors: {errors}")
            ctx.close()

        # 달력에서 다른 달(2027년 1월)을 본 상태에서 누르면 그 달 카드가 만들어진다
        ctx, page, errors = new_page(browser, base)
        goto(page, base + "?type=2&start=2026-12-27&label=" + urllib.parse.quote("아버지"))
        check(txt(page, "#familyChip") == "아버지 휴무표" and not page.locator("#settings").is_visible(), "[T8 month] family mode hides settings")
        check(page.locator("#shiftCardBtn").is_visible(), "[T8 month] share button visible in family mode")
        page.click("#nextMonth")
        check(txt(page, "#calTitle") == "2027년 1월", f"[T8 month] cal title '{txt(page, '#calTitle')}'")
        meta = card_meta(page)
        check(meta["value"] == "휴무 15일" and meta["offCount"] == 15, f"[T8 month] Jan card value '{meta['value']}' / off {meta['offCount']}")
        check(meta["valueLabel"] == "2027년 1월 · 짝수일 휴무", f"[T8 month] valueLabel '{meta['valueLabel']}'")
        check(meta["pill"] is None, f"[T8 month] no today pill for another month: {meta['pill']}")
        check(meta["metrics"][0]["value"] == "12월 29일", f"[T8 month] next off metric '{meta['metrics'][0]['value']}'")
        check(meta["shareTitle"] == "1월 휴무일 달력 · 아버지", f"[T8 month] shareTitle '{meta['shareTitle']}'")
        check(meta["warnings"] == [] and meta["truncated"] == [], f"[T8 month] warnings {meta['warnings']} truncated {meta['truncated']}")
        with page.expect_download(timeout=15000) as dl_info:
            page.click("#shiftCardBtn")
        check(dl_info.value.suggested_filename == "sleepspacelab-shift-202701.png", f"[T8 month] download filename '{dl_info.value.suggested_filename}'")
        raw = save_download(dl_info.value, args.shots, "card_202701_label.png")
        check(png_size(raw) == (1080, 1080), f"[T8 month] PNG 1080×1080 ({png_size(raw)})")
        layout_check(page, "T8 month")
        check(len(errors) == 0, f"[T8 month] console errors: {errors}")
        ctx.close()

        # 4주기 × 12개월 전부 카드 렌더 경고 0 (달력에서 한 달씩 넘기며 실제 데이터로 검사)
        ctx, page, errors = new_page(browser, base)
        sweep_bad = []
        for ty in (2, 3, 4, 6):
            goto(page, base + f"?type={ty}&start=2026-12-27")
            for k in range(12):
                meta = card_meta(page)
                if meta["warnings"] or meta["truncated"] or meta["w"] != 1080 or meta["h"] != 1080:
                    sweep_bad.append((ty, k, meta["warnings"], meta["truncated"]))
                if k < 11:
                    page.click("#nextMonth")
        check(sweep_bad == [], f"[T8 sweep] 4주기 × 12개월 경고 0: {sweep_bad[:4]}")
        layout_check(page, "T8 sweep")
        check(len(errors) == 0, f"[T8 sweep] console errors: {errors}")
        ctx.close()

        # Android Chrome 처럼 navigator.share({files})가 있으면 공유 시트로 PNG 1장을 넘긴다
        ctx, page, errors = new_page(browser, base)
        goto(page, base + "?type=6&start=2026-12-27")
        page.evaluate("""() => {
            window.__shared = null;
            Object.defineProperty(navigator, 'canShare', { configurable: true, value: () => true });
            Object.defineProperty(navigator, 'share', { configurable: true, value: (p) => {
                const f = p.files && p.files[0];
                window.__shared = { count: p.files.length, name: f && f.name, type: f && f.type, size: f && f.size, title: p.title, text: p.text };
                return Promise.resolve();
            }});
        }""")
        page.click("#shiftCardBtn")
        page.wait_for_function("window.__shared !== null")
        shared = page.evaluate("window.__shared")
        check(shared["count"] == 1 and shared["type"] == "image/png" and shared["size"] > 20000, f"[T8 share] payload PNG File 1개: {shared}")
        check(shared["name"] == "sleepspacelab-shift-202612.png", f"[T8 share] payload filename '{shared['name']}'")
        check(shared["title"] == "12월 휴무일 달력", f"[T8 share] payload title '{shared['title']}'")
        check("12월 휴무 10일" in (shared["text"] or ""), f"[T8 share] payload text '{shared['text']}'")
        check(len(errors) == 0, f"[T8 share] console errors: {errors}")
        ctx.close()

        # 카톡 인앱 웹뷰(아이폰) → '길게 눌러 저장' 안내 모달 + 대신 다운로드
        ua_kakao = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
                    "(KHTML, like Gecko) Mobile/15E148 KAKAOTALK 10.4.5")
        ctx = browser.new_context(
            viewport={"width": 360, "height": 800}, device_scale_factor=2, is_mobile=True, has_touch=True,
            locale="ko-KR", timezone_id="Asia/Seoul", accept_downloads=True, user_agent=ua_kakao,
        )
        page = ctx.new_page()
        errors = []
        page.on("console", lambda m: errors.append(f"console:{m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror:{e}"))
        page.clock.install(time=FIXED_NOW)
        goto(page, base + "?type=6&start=2026-12-27")
        page.click("#shiftCardBtn")
        page.wait_for_selector("#sharecard-guide-overlay .scg-img")
        guide = page.evaluate("""() => {
            const o = document.getElementById('sharecard-guide-overlay');
            const img = o.querySelector('.scg-img');
            return { title: o.querySelector('.scg-title').textContent, imgPrefix: img.src.slice(0, 22), btns: [...o.querySelectorAll('button')].map(b => b.textContent) };
        }""")
        check(guide["title"] == "이미지 저장 방법" and guide["imgPrefix"] == "data:image/png;base64,", f"[T8 webview] guide modal {guide}")
        page.wait_for_function("document.querySelector('#sharecard-guide-overlay .scg-img').naturalWidth > 0")
        check(page.evaluate("document.querySelector('#sharecard-guide-overlay .scg-img').naturalWidth") == 1080, "[T8 webview] guide image 1080px")
        with page.expect_download(timeout=15000) as dl_info:
            page.click("#sharecard-guide-overlay .scg-btn-primary")
        check(dl_info.value.suggested_filename == "sleepspacelab-shift-202612.png", f"[T8 webview] modal download filename '{dl_info.value.suggested_filename}'")
        page.click("#sharecard-guide-overlay .scg-btn-ghost")
        check(page.evaluate("!document.getElementById('sharecard-guide-overlay')"), "[T8 webview] guide modal closed")
        check(len(errors) == 0, f"[T8 webview] console errors: {errors}")
        ctx.close()

        # 서비스 워커 캐시 v3 + share-card.js 캐시 목록
        with urllib.request.urlopen(base + "sw.js", timeout=15) as r:
            sw_js = r.read().decode("utf-8", "replace")
        check("shift-off-calc-v3" in sw_js and "./share-card.js" in sw_js, "[T8 sw] cache v3 + share-card.js in SW")

        browser.close()

    if srv:
        srv.shutdown()

    print(f"e2e_check: {passes} PASS / {fails} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
