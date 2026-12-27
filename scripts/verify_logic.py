#!/usr/bin/env python3
"""Logic verification for 왕글씨 휴무일 계산기 (mirror of index.html JS core).

- 기준: type=2, start=2026-12-27 (아버님 격일 휴무 기준일)
- 아버님 Google 캘린더에 등록된 24건(2027-01 ~ 2028-12, 매달 1일 또는 2일)과 100% 대조
"""
from __future__ import annotations

import datetime as dt
import sys

START = dt.date(2026, 12, 27)  # 기준 휴무일 (일)

# Google Calendar(primary)에 등록된 "[아버지] 휴무" 24건 (start.date 기준, 2027-01 ~ 2028-12)
CALENDAR_24 = [
    ("2027-01-02", "짝수일"), ("2027-02-01", "홀수일"), ("2027-03-01", "홀수일"), ("2027-04-02", "짝수일"),
    ("2027-05-02", "짝수일"), ("2027-06-01", "홀수일"), ("2027-07-01", "홀수일"), ("2027-08-02", "짝수일"),
    ("2027-09-01", "홀수일"), ("2027-10-01", "홀수일"), ("2027-11-02", "짝수일"), ("2027-12-02", "짝수일"),
    ("2028-01-01", "홀수일"), ("2028-02-02", "짝수일"), ("2028-03-01", "홀수일"), ("2028-04-02", "짝수일"),
    ("2028-05-02", "짝수일"), ("2028-06-01", "홀수일"), ("2028-07-01", "홀수일"), ("2028-08-02", "짝수일"),
    ("2028-09-01", "홀수일"), ("2028-10-01", "홀수일"), ("2028-11-02", "짝수일"), ("2028-12-02", "짝수일"),
]

fails = 0
passes = 0


def check(cond: bool, msg: str) -> None:
    global fails, passes
    if cond:
        passes += 1
    else:
        fails += 1
        print("FAIL:", msg)


def is_off(d: dt.date, start: dt.date, type_id: int = 2) -> bool:
    # JS: m = ((diff % cycle) + cycle) % cycle; return m < block
    # type id = 주기(cycle). block = 연달아 쉬는 날 수 (4근2휴 type=6 → cycle 6, block 2)
    cycle, block = TYPES[type_id]
    return (d - start).days % cycle < block


TYPES = {2: (2, 1), 3: (3, 1), 4: (4, 1), 6: (6, 2)}


def month_info(y: int, m: int, start: dt.date, type_id: int = 2):
    """Mirror of monthInfo() in index.html."""
    import calendar
    cycle, block = TYPES[type_id]
    total = calendar.monthrange(y, m)[1]
    off_days = [d for d in range(1, total + 1) if is_off(dt.date(y, m, d), start, type_id)]
    if cycle == 2 and block == 1 and off_days and off_days[0] <= 2:
        rule = ("홀수일" if off_days[0] == 1 else "짝수일") + " 휴무"
    elif block > 1:
        groups, i = [], 0
        while i < len(off_days):
            j = i
            while j + 1 < len(off_days) and off_days[j + 1] == off_days[j] + 1:
                j += 1
            groups.append(f"{off_days[i]}일" if i == j else f"{off_days[i]}·{off_days[j]}일")
            i = j + 1
        rule = ", ".join(groups[:3]) + (" …" if len(groups) > 3 else "") + " 휴무"
    else:
        shown = "·".join(f"{d}일" for d in off_days[:3])
        rule = shown + (" …" if len(off_days) > 3 else "") + " 휴무"
    return off_days, rule


def main() -> int:
    D = dt.date.fromisoformat

    # 1) 브리프 앵커 4건: 정확히 휴무
    for iso in ["2027-01-02", "2027-02-01", "2027-03-01", "2027-04-02"]:
        check(is_off(D(iso), START, 2), f"{iso} should be OFF")
    # 이웃 날(전날/다음날)은 근무
    for iso in ["2027-01-01", "2027-01-03", "2027-01-31", "2027-02-02", "2027-02-28", "2027-03-02", "2027-04-01", "2027-04-03"]:
        check(not is_off(D(iso), START, 2), f"{iso} should be WORK")
    # 기준일 자체는 휴무
    check(is_off(START, START, 2), "start day is OFF")

    # 2) 아버님 캘린더 24건과 100% 일치 (2027-01-01 ~ 2028-12-31, day in {1,2}인 휴무일)
    computed = []
    d = dt.date(2027, 1, 1)
    while d <= dt.date(2028, 12, 31):
        if d.day in (1, 2) and is_off(d, START, 2):
            computed.append((d.isoformat(), "홀수일" if d.day == 1 else "짝수일"))
        d += dt.timedelta(days=1)
    check(len(computed) == 24, f"computed count == 24 (got {len(computed)})")
    check(computed == CALENDAR_24, "computed 24 dates == calendar 24 events")
    for iso, parity in CALENDAR_24:
        dd = D(iso)
        # 제목의 홀/짝 표기와 실제 day 홀짝 일치
        check((dd.day == 1) == (parity == "홀수일"), f"{iso} parity label matches day")
        # 매달 정확히 1건
    months = {}
    for iso, _ in CALENDAR_24:
        months[iso[:7]] = months.get(iso[:7], 0) + 1
    check(len(months) == 24 and all(v == 1 for v in months.values()), "exactly 1 event per month, 24 months")
    check(all(is_off(D(iso), START, 2) for iso, _ in CALENDAR_24), "all calendar dates are off under rule")

    # 3) 격일(type=2) 홀수/짝수 규칙: 모든 달에서 휴무일 홀짝 동일 & 첫 휴무일은 1일 또는 2일
    import calendar
    for y in range(2024, 2036):
        for m in range(1, 13):
            off_days, rule = month_info(y, m, START, 2)
            check(off_days[0] in (1, 2), f"{y}-{m:02d} first off day in {{1,2}} (got {off_days[0]})")
            parities = {dd % 2 for dd in off_days}
            check(len(parities) == 1, f"{y}-{m:02d} all off days same parity")
            expected = ("홀수일" if off_days[0] % 2 == 1 else "짝수일") + " 휴무"
            check(rule == expected, f"{y}-{m:02d} rule text ({rule} vs {expected})")
            # 달 길이 홀수(31/29)면 다음 달 홀짝 반전, 짝수(30/28)면 유지
            nm_y, nm_m = (y + 1, 1) if m == 12 else (y, m + 1)
            next_off, _ = month_info(nm_y, nm_m, START, 2)
            flip = total_days(y, m) % 2 == 1
            check((off_days[0] % 2 != next_off[0] % 2) == flip, f"{y}-{m:02d}→next parity flip rule")

    # 4) 격일 규칙 예시 문구 (브리프): 12월 홀수일 / 1월 짝수일, 1월 첫 휴무 = 1월 2일(토)
    off_dec, rule_dec = month_info(2026, 12, START, 2)
    off_jan, rule_jan = month_info(2027, 1, START, 2)
    check(rule_dec == "홀수일 휴무", f"Dec 2026 rule ({rule_dec})")
    check(rule_jan == "짝수일 휴무", f"Jan 2027 rule ({rule_jan})")
    check(off_jan[0] == 2 and dt.date(2027, 1, 2).weekday() == 5, "Jan 2027 first off = Jan 2 (Saturday)")
    check((off_dec[0], off_dec[-1], len(off_dec)) == (1, 31, 16), "Dec 2026 odd off days 1..31 (16 days)")
    check((off_jan[0], off_jan[-1], len(off_jan)) == (2, 30, 15), "Jan 2027 even off days 2..30 (15 days)")

    # 5) 2근1휴(3일 주기) / 3근1휴(4일 주기)
    check(is_off(D("2026-12-30"), START, 3) and not is_off(D("2026-12-29"), START, 3), "2근1휴: 12-30 off, 12-29 work")
    check(is_off(D("2027-01-02"), START, 3) and not is_off(D("2027-01-01"), START, 3), "2근1휴: 2027-01-02 off")
    check(sorted(d.day for d in {D("2027-01-01") + dt.timedelta(days=i) for i in range(31)} if is_off(d, START, 3) and d.month == 1) ==
          [2, 5, 8, 11, 14, 17, 20, 23, 26, 29], "2근1휴 Jan 2027 off days = 2,5,8,...29")
    check(is_off(D("2026-12-31"), START, 4) and not is_off(D("2026-12-30"), START, 4), "3근1휴: 12-31 off")
    check(is_off(D("2027-01-04"), START, 4) and not is_off(D("2027-01-03"), START, 4), "3근1휴: 2027-01-04 off")
    _, r3 = month_info(2026, 12, START, 3)
    _, r4 = month_info(2026, 12, START, 4)
    check(r3 == "3일·6일·9일 … 휴무", f"2근1휴 Dec rule ({r3})")
    check(r4 == "3일·7일·11일 … 휴무", f"3근1휴 Dec rule ({r4})")

    # 5b) 4근2휴(6일 주기, 이틀 연속 휴무) — 2026-12-27(첫째 휴무일) 기준
    check(is_off(D("2026-12-27"), START, 6) and is_off(D("2026-12-28"), START, 6), "4근2휴: 12-27·12-28 off")
    check(not is_off(D("2026-12-29"), START, 6) and not is_off(D("2026-12-31"), START, 6), "4근2휴: 12-29~12-31 work")
    check(is_off(D("2027-01-02"), START, 6) and is_off(D("2027-01-03"), START, 6), "4근2휴: 2027-01-02·03 off")
    off6_dec, r6_dec = month_info(2026, 12, START, 6)
    off6_jan, r6_jan = month_info(2027, 1, START, 6)
    check(off6_dec == [3, 4, 9, 10, 15, 16, 21, 22, 27, 28], f"4근2휴 Dec off days ({off6_dec})")
    check(off6_jan == [2, 3, 8, 9, 14, 15, 20, 21, 26, 27], f"4근2휴 Jan off days ({off6_jan})")
    check(r6_dec == "3·4일, 9·10일, 15·16일 … 휴무", f"4근2휴 Dec rule ({r6_dec})")
    check(r6_jan == "2·3일, 8·9일, 14·15일 … 휴무", f"4근2휴 Jan rule ({r6_jan})")
    # 기준일이 휴무 이틀 중 둘째 날이면 그날부터 6일 주기로 다시 계산된다(안내 문구로 첫째 날을 고르게 함)
    d2 = D("2026-12-28")
    check(is_off(d2, d2, 6) and is_off(d2 + dt.timedelta(days=1), d2, 6), "4근2휴 start=12-28 → 12-28·12-29 off")
    check(not is_off(START, d2, 6), "4근2휴 start=12-28 → 12-27 not off (shifted pattern)")
    # 다음 휴무(엄격히 오늘 이후) 위치: 휴무 둘째 날이면 5일 뒤, 근무일이면 남은 근무일 수
    def next_off(today: dt.date, type_id: int, start: dt.date):
        cyc = TYPES[type_id][0]
        for k in range(1, cyc + 1):
            if is_off(today + dt.timedelta(days=k), start, type_id):
                return k
        return cyc
    check(next_off(START, 6, START) == 1, "4근2휴 next off after 12-27(first off) = +1 (tomorrow is the 2nd off day)")
    check(next_off(d2, 6, START) == 5, "4근2휴 next off after 12-28(second off, start=12-27) = +5")

    # 6) 기준일보다 이전 날짜(음수 diff)도 대칭으로 계산
    for iso in ["2026-12-25", "2026-12-23", "2026-12-21"]:
        check(is_off(D(iso), START, 2), f"{iso} (before start) off symmetric")
    check(not is_off(D("2026-12-26"), START, 2), "2026-12-26 work")
    # 3일 주기 음수 diff
    check(is_off(D("2026-12-24"), START, 3) and not is_off(D("2026-12-25"), START, 3), "cycle 3 negative diff")

    # 7) 7일 스트립 (today=2026-12-27, type=2): 휴무/근무 패턴
    week = [is_off(START + dt.timedelta(days=i), START, 2) for i in range(7)]
    check(week == [True, False, True, False, True, False, True], f"7-day strip pattern ({week})")
    # 다음 휴무(엄격히 오늘 이후) = 12-29 (2일 뒤)
    nxt = next(i for i in range(1, 3) if is_off(START + dt.timedelta(days=i), START, 2))
    check(nxt == 2 and (START + dt.timedelta(days=nxt)).isoformat() == "2026-12-29", "next off after today = 12-29 (2일 뒤)")

    print(f"verify_logic: {passes} PASS / {fails} FAIL")
    return 1 if fails else 0


def total_days(y: int, m: int) -> int:
    import calendar
    return calendar.monthrange(y, m)[1]


if __name__ == "__main__":
    sys.exit(main())
