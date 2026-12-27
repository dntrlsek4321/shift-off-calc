# 왕글씨 휴무일 계산기 (shift-off-calc)

경비원 격일(2일 주기)·2근 1휴(3일 주기)·3근 1휴(4일 주기) 근무자의 쉬는 날을
아주 큰 글씨로 바로 보여 주는 한국어 무료 웹/PWA (의존성 0, 지출 0원).

- 라이브: https://sleepspacelab.kr/shift-off-calc/ (GitHub Pages 프로젝트 사이트 `dntrlsek4321.github.io/shift-off-calc/`는 계정 CNAME 때문에 이 주소로 301 연결)
- 아버지용 가족 링크: https://sleepspacelab.kr/shift-off-calc/?type=2&start=2026-12-27&label=아버지

## 핵심 기능

- **오늘 상태 초대형 카드**: `쉬는 날 (휴무)` / `근무일`, 다음 쉬는 날까지 며칠
- **이번 달·다음 달 1~2일 규칙 배지**: 격일이면 `이번 달: 홀수일 휴무` · `다음 달: 짝수일 휴무 (1월 2일 토)`
- **앞으로 7일 스트립 + 월간 달력**: 휴무 = 초록 원, 오늘 = 검은 테두리, 이전 달/다음 달 버튼
- **간단 설정(접힘)**: 격일 · 2근 1휴 · 3근 1휴 · 4근 2휴 / 기준 휴무일 날짜 / 호칭 / **가족 링크 복사**
- **가족 링크**: `?type=2&start=2026-12-27&label=아버지` 로 열면 설정 없이 바로 결과 카드
- **달력 이미지로 저장·공유**: 달력 아래 버튼 → 보고 있는 달의 휴무 달력을 `1080×1080` 진단 카드 PNG로 (카톡·인스타 공유 또는 저장, `share-card.js` · 모든 주기 지원 · 가족 링크 화면에서도 표시)
- **채널 연결(하단 1줄)**: `야간·교대근무 후 푹 자는 법 → sleepspacelab.kr` (UTM: `utm_source=shiftcalc`)

## 파일

- `index.html` — 앱 전체 (인라인 CSS·JS, 외부 요청 없음)
- `share-card.js` — 공유용 진단 카드 모듈 (`share-card-kit` 복사본, `window.ShareCard`, 외부 의존 0)
- `manifest.webmanifest`, `sw.js`, `icon-*.png`, `apple-touch-icon.png` — PWA (cache `shift-off-calc-v3`)
- `og-image.png` — 카카오톡/OG 미리보기 이미지 (1200×630)
- `scripts/verify_logic.py` — 로직 단위 검증 (캘린더 24건 대조 포함)
- `scripts/e2e_check.py` — Playwright 360px 모바일 검수 (T8: 진단 카드 버튼 → 다운로드·공유·안내 모달)

## 계산 규칙

기준 휴무일(쉬는 날이었던 하루)로부터 `type`일마다 휴무 (`(날짜−기준일) % type == 0`).
UTC 일수(day number)로 계산해 시간대·서머타임 오차가 없다.
