/* 왕글씨 휴무일 계산기 — offline cache (version bump on content change)
 * v3 (2026-12-27): 진단 카드 모듈 share-card.js를 캐시 목록에 추가 ('달력 이미지로 저장·공유').
 * v2 (2026-12-27): network-first — 온라인이면 항상 새 index.html을 받고, 오프라인일 때만 캐시를 쓴다.
 *                  이전 cache-first(v1)는 캐시 이름을 올리기 전까지 설치 사용자에게 옛 화면을 계속 보여 줬다.
 */
var CACHE = 'shift-off-calc-v3';
var ASSETS = [
  './',
  './index.html',
  './share-card.js',
  './manifest.webmanifest',
  './icon-192.png',
  './icon-512.png',
  './apple-touch-icon.png'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (cache) { return cache.addAll(ASSETS); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return k !== CACHE; })
        .map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener('fetch', function (event) {
  if (event.request.method !== 'GET') return;
  var url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;
  // Network-first: 최신 화면을 먼저 받고, 성공하면 캐시도 갱신한다 (오프라인 fallback).
  event.respondWith(
    fetch(event.request).then(function (res) {
      if (res && res.ok) {
        var copy = res.clone();
        caches.open(CACHE).then(function (cache) {
          // 주소 파라미터(?type=...)가 붙은 이동도 './index.html' 한 칸에만 저장해 캐시가 불어나지 않게 한다.
          var key = event.request.mode === 'navigate' ? './index.html' : event.request;
          cache.put(key, copy);
        });
      }
      return res;
    }).catch(function () {
      return caches.match(event.request, { ignoreSearch: true }).then(function (hit) {
        return hit || caches.match('./index.html');
      });
    })
  );
});
