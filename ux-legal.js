/*
 * 小饞喵實驗室 共用元件：站內條文視窗（ux-legal.js）
 * ------------------------------------------------------------
 * 給沒有帳號選單的子網站（期權玩家、事件交易、影分身交易員）在站內顯示免責聲明，不跳離網頁（加到主畫面後也回得來）。
 * 用法：
 *   1. 載入本檔：<script defer src="/ux-legal.js?v=1" data-docs="d-general,d-invest,d-misc"></script>
 *        data-docs ：要顯示的段落 id（見 uptronyx.com/legal.json；投資類＝通則＋投資內容＋其他）
 *        data-title：視窗標題（預設「免責聲明」）
 *   2. 任何元素加 data-ux-legal 屬性，點了就開啟視窗。
 * 內容讀 https://uptronyx.com/legal.json（只讀一次）；讀不到時提供「於小饞喵實驗室開啟」連結。
 * 配色沿用 --a2hs-* 變數（各站為加到主畫面已設定），否則用 --surface、--text、--text-muted、--divider。
 * 規格：專案文件 claude/條文統一_交接.md、claude/帳號與設定_規格.md 第四節。
 */
(function () {
  "use strict";
  var me = document.currentScript || document.querySelector('script[src*="ux-legal.js"]');
  var cfg = {
    docs: ((me && me.dataset.docs) || "d-general,d-invest,d-misc").split(",").map(function (s) { return s.trim(); }).filter(Boolean),
    title: (me && me.dataset.title) || "免責聲明",
    src: "https://uptronyx.com/legal.json",
    page: "https://uptronyx.com/disclaimer/#invest"
  };
  var data = null, loading = null, mask = null, sheet = null, lastFocus = null, prevOverflow = "";

  var CSS = [
    ".uxl-sheet{--b:var(--a2hs-bg,var(--surface,#FBF8F1));--f:var(--a2hs-fg,var(--text,#1C1A17));--m:var(--a2hs-muted,var(--text-muted,#6B6150));--l:var(--a2hs-line,var(--divider,#DCD2BE));--a:var(--a2hs-accent,#24426E);",
    "position:fixed;z-index:961;left:50%;bottom:0;transform:translateX(-50%);width:min(100%,600px);max-height:min(86dvh,760px);display:flex;flex-direction:column;",
    "background:var(--b);color:var(--f);border:1px solid var(--l);border-bottom:none;border-radius:18px 18px 0 0;box-sizing:border-box;font-family:inherit;box-shadow:0 -8px 30px rgba(0,0,0,.18)}",
    ".uxl-mask{position:fixed;inset:0;z-index:960;background:rgba(28,26,23,.55)}",
    ".uxl-hd{padding:18px 20px 10px;background:none;border:0;position:static;box-shadow:none}",
    ".uxl-hd h3,.uxl-hd p{background:none;border:0}",
    ".uxl-hd h3{margin:0;font-family:'Noto Serif TC','Songti TC','PMingLiU',serif;font-size:18px;font-weight:700;letter-spacing:.04em}",
    ".uxl-hd p{margin:4px 0 0;font-size:12.5px;color:var(--m)}",
    ".uxl-bd{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;padding:0 20px 8px;font-size:13.5px;line-height:1.8}",
    ".uxl-bd h2{margin:16px 0 4px;font-family:'Noto Serif TC','Songti TC','PMingLiU',serif;font-size:15.5px;font-weight:700}",
    ".uxl-bd h2:first-child{margin-top:4px}",
    ".uxl-bd h3{margin:12px 0 2px;font-size:14px;font-weight:700}",
    ".uxl-bd p{margin:4px 0}",
    ".uxl-bd ul,.uxl-bd ol{margin:4px 0;padding-left:1.3em}",
    ".uxl-bd li{margin:2px 0}",
    ".uxl-bd a{color:inherit;text-decoration:underline;text-underline-offset:2px}",
    ".uxl-ft{padding:10px 20px calc(14px + env(safe-area-inset-bottom,0px));display:flex;gap:10px}",
    ".uxl-ft button{flex:1;display:inline-flex;align-items:center;justify-content:center;min-height:42px;border-radius:12px;font:inherit;font-size:14px;font-weight:700;cursor:pointer;text-decoration:none;box-sizing:border-box}",
    ".uxl-ok{border:none;background:var(--a);color:#fff}",
    ".uxl-ok:focus:not(:focus-visible){outline:none}",
    ".uxl-msg{padding:8px 0 12px;color:var(--m)}",
    "[data-ux-legal]{cursor:pointer}",
    "@media (min-width:720px){.uxl-sheet{bottom:auto;top:50%;transform:translate(-50%,-50%);border-bottom:1px solid var(--l);border-radius:18px;max-height:min(82dvh,760px)}}"
  ].join("");

  function injectCss() {
    if (document.getElementById("uxl-css")) return;
    var st = document.createElement("style"); st.id = "uxl-css"; st.textContent = CSS;
    document.head.appendChild(st);
  }

  function load() {
    if (data) return Promise.resolve(data);
    if (!loading) {
      loading = fetch(cfg.src).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (j) { data = j; return j; })
        .catch(function () { loading = null; return null; });
    }
    return loading;
  }

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  function fill(j) {
    if (!sheet) return;
    var bd = sheet.querySelector(".uxl-bd"), up = sheet.querySelector(".uxl-hd p");
    var docs = j && j.docs ? cfg.docs.map(function (id) { return j.docs.filter(function (d) { return d.id === id; })[0]; }).filter(Boolean) : [];
    if (!docs.length) {
      bd.innerHTML = '<p class="uxl-msg">目前無法載入條文。<a href="' + cfg.page + '" target="_blank" rel="noopener">於小饞喵實驗室開啟 ↗</a></p>';
      up.textContent = "";
      return;
    }
    var day = j.updated && (j.updated.disclaimer || j.updated.privacy);
    up.textContent = day ? "最後更新 " + day : "";
    bd.innerHTML = docs.map(function (d) { return "<h2>" + esc(d.title) + "</h2>" + d.html; }).join("");
    bd.querySelectorAll("a[href^='http']").forEach(function (a) { a.target = "_blank"; a.rel = "noopener"; });
  }

  function close() {
    if (!sheet) return;
    sheet.remove(); mask.remove(); sheet = mask = null;
    document.documentElement.style.overflow = prevOverflow;
    document.removeEventListener("keydown", onKey);
    if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
  }

  function onKey(e) { if (e.key === "Escape") close(); }

  function open() {
    if (sheet) return;
    injectCss();
    lastFocus = document.activeElement;
    mask = document.createElement("div"); mask.className = "uxl-mask"; mask.onclick = close;
    sheet = document.createElement("div"); sheet.className = "uxl-sheet";
    sheet.setAttribute("role", "dialog"); sheet.setAttribute("aria-modal", "true"); sheet.setAttribute("aria-labelledby", "uxlTitle");
    sheet.innerHTML = '<div class="uxl-hd"><h3 id="uxlTitle">' + esc(cfg.title) + '</h3><p></p></div>' +
      '<div class="uxl-bd"><p class="uxl-msg">載入中…</p></div>' +
      '<div class="uxl-ft"><button type="button" class="uxl-ok">關閉</button></div>';
    sheet.querySelector(".uxl-ok").onclick = close;
    document.body.appendChild(mask); document.body.appendChild(sheet);
    prevOverflow = document.documentElement.style.overflow;
    document.documentElement.style.overflow = "hidden";
    document.addEventListener("keydown", onKey);
    sheet.querySelector(".uxl-ok").focus({ preventScroll: true });
    load().then(fill);
  }

  document.addEventListener("click", function (e) {
    var t = e.target.closest && e.target.closest("[data-ux-legal]");
    if (t) { e.preventDefault(); open(); }
  });
  window.uxLegal = { open: open, close: close };
})();
