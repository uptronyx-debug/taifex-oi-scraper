/*
 * uptronyx 共用元件：加到主畫面（a2hs.js）
 * ------------------------------------------------------------
 * 各子網域通用。網站只要：
 *   1. 放好 manifest.webmanifest 與圖示，<head> 加 <link rel="manifest">
 *   2. 載入本檔：<script defer src="/a2hs.js" data-name="期權玩家" data-bottom="92"></script>
 *        data-name   ：網站名稱（顯示在提示上）
 *        data-icon   ：提示上的圖示（預設 /apple-touch-icon.png）
 *        data-bottom ：提示卡離畫面底部的距離 px（有底部導覽列的網站要讓開，預設 16）
 *        data-days   ：第幾個造訪日起才自動提示（預設 2；第一次來的人不打擾）
 *   3. 固定入口（選用）：任何元素加 data-a2hs 屬性，點了就開啟說明；
 *      已加入主畫面或用電腦瀏覽時自動隱藏。
 * 顯示規則：只在手機／平板的瀏覽器（不是已安裝的 APP 模式）；
 *   自動提示卡關閉後 30 天內不再出現；固定入口不受影響。
 * APP 模式（已加到主畫面）：沒有網址列與上一頁，點到其他網站會回不來，
 *   所以連到其他網站（不同網域）的連結一律開新視窗；同網站的連結與一般瀏覽器照舊。
 * 配色：沿用網站的 CSS 變數（--surface、--text、--text-muted、--divider、--accent），
 *   也可用 --a2hs-bg、--a2hs-fg、--a2hs-muted、--a2hs-line、--a2hs-accent 覆寫。
 */
(function () {
  "use strict";
  var me = document.currentScript || document.querySelector('script[src*="a2hs.js"]');
  var cfg = {
    name: (me && me.dataset.name) || document.title.split("｜")[0],
    icon: (me && me.dataset.icon) || "/apple-touch-icon.png",
    bottom: parseInt((me && me.dataset.bottom) || "16", 10),
    days: parseInt((me && me.dataset.days) || "2", 10)
  };
  var ua = navigator.userAgent || "";
  var isIOS = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  var inApp = /\bLine\/|FBAN|FBAV|Instagram|MicroMessenger/i.test(ua) ? (/\bLine\//i.test(ua) ? "LINE" : "這個 App") : "";
  var standalone = (window.matchMedia && matchMedia("(display-mode: standalone)").matches) || navigator.standalone === true;
  var mobile = (window.matchMedia && matchMedia("(pointer: coarse)").matches) && Math.min(screen.width, screen.height) <= 1024;
  var deferred = null;

  function ls(k, v) {
    try { if (v === undefined) return localStorage.getItem(k); if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) {}
    return null;
  }

  // 已在 APP 模式或用電腦：固定入口隱藏，其餘不做事
  function syncEntries() {
    var show = mobile && !standalone;
    document.querySelectorAll("[data-a2hs]").forEach(function (el) { el.hidden = !show; });
  }

  var CSS = [
    ".a2hs-card,.a2hs-sheet{--b:var(--a2hs-bg,var(--surface,#262420));--f:var(--a2hs-fg,var(--text,#EFE8D6));--m:var(--a2hs-muted,var(--text-muted,#CFC6B4));--l:var(--a2hs-line,var(--divider,#3a362f));--a:var(--a2hs-accent,var(--accent,#6E9BE0));--oa:var(--a2hs-on-accent,var(--on-accent,#fff));",
    "font-family:inherit;color:var(--f);box-sizing:border-box}",
    ".a2hs-card{position:fixed;z-index:950;left:50%;transform:translate(-50%,16px);width:min(100% - 20px,560px);",
    "bottom:calc(" + cfg.bottom + "px + env(safe-area-inset-bottom,0px));display:flex;align-items:center;gap:12px;padding:12px 12px 12px 14px;",
    "background:var(--b);border:1px solid var(--l);border-radius:16px;box-shadow:0 8px 26px rgba(0,0,0,.32);opacity:0;transition:transform .28s,opacity .28s}",
    ".a2hs-card.on{transform:translate(-50%,0);opacity:1}",
    ".a2hs-card img{width:40px;height:40px;border-radius:10px;flex:none}",
    ".a2hs-card .t{flex:1;min-width:0;line-height:1.35}",
    ".a2hs-card .t b{display:block;font-size:14px;font-weight:700}",
    ".a2hs-card .t span{display:block;font-size:12px;color:var(--m)}",
    ".a2hs-go{flex:none;border:none;border-radius:999px;padding:8px 16px;font:inherit;font-size:13px;font-weight:700;background:var(--a);color:var(--oa);cursor:pointer}",
    ".a2hs-x{flex:none;width:32px;height:32px;border:none;border-radius:50%;background:transparent;color:var(--m);font-size:20px;line-height:1;cursor:pointer}",
    ".a2hs-mask{position:fixed;inset:0;z-index:960;background:rgba(0,0,0,.5)}",
    ".a2hs-sheet{position:fixed;z-index:961;left:50%;bottom:0;transform:translateX(-50%);width:min(100%,560px);",
    "padding:18px 18px calc(18px + env(safe-area-inset-bottom,0px));background:var(--b);border:1px solid var(--l);border-bottom:none;border-radius:18px 18px 0 0}",
    ".a2hs-sheet h3{margin:0 0 4px;font-size:16px}",
    ".a2hs-sheet p{margin:0 0 12px;font-size:13px;color:var(--m);line-height:1.5}",
    ".a2hs-sheet ol{margin:0 0 16px;padding-left:22px;font-size:14px;line-height:1.8}",
    ".a2hs-sheet svg{width:18px;height:18px;vertical-align:-3px;margin:0 2px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}",
    ".a2hs-sheet .ok{width:100%;border:none;border-radius:12px;padding:11px;font:inherit;font-size:14px;font-weight:700;background:var(--a);color:var(--oa);cursor:pointer}",
    "@media (prefers-reduced-motion:reduce){.a2hs-card{transition:none}}"
  ].join("");

  function injectCss() {
    if (document.getElementById("a2hs-css")) return;
    var st = document.createElement("style"); st.id = "a2hs-css"; st.textContent = CSS;
    document.head.appendChild(st);
  }

  var SHARE = '<svg viewBox="0 0 24 24"><path d="M12 15V3.5"/><path d="M8 7.5l4-4 4 4"/><path d="M6.5 11H5v9.5h14V11h-1.5"/></svg>';
  var MORE = '<svg viewBox="0 0 24 24"><circle cx="12" cy="5" r="1.3" fill="currentColor"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/><circle cx="12" cy="19" r="1.3" fill="currentColor"/></svg>';

  function guideHtml() {
    if (inApp) return "<h3>請先用瀏覽器開啟</h3><p>" + inApp + " 內建的瀏覽器無法加到主畫面。</p><ol>" +
      "<li>點右上角的 " + MORE + " 或「⋯」</li><li>選「用預設瀏覽器開啟」</li><li>開啟後再點一次「加到主畫面」</li></ol>";
    if (isIOS) return "<h3>加到主畫面</h3><p>之後可從手機桌面直接開啟" + cfg.name + "。</p><ol>" +
      "<li>點瀏覽器的分享按鈕 " + SHARE + "（Safari 在畫面下方）</li><li>往下找到「加入主畫面」</li><li>點右上角「加入」</li></ol>";
    return "<h3>加到主畫面</h3><p>之後可從手機桌面直接開啟" + cfg.name + "。</p><ol>" +
      "<li>點瀏覽器右上角的選單 " + MORE + "</li><li>選「加到主畫面」或「安裝應用程式」</li><li>依畫面指示確認</li></ol>";
  }

  function openGuide() {
    if (deferred) { // Android Chrome 可直接跳出安裝視窗
      deferred.prompt();
      deferred.userChoice.then(function (r) { if (r && r.outcome === "accepted") ls("a2hs_done", "1"); deferred = null; });
      closeCard(true);
      return;
    }
    injectCss();
    var mask = document.createElement("div"); mask.className = "a2hs-mask";
    var sh = document.createElement("div"); sh.className = "a2hs-sheet"; sh.setAttribute("role", "dialog"); sh.setAttribute("aria-modal", "true");
    sh.innerHTML = guideHtml() + '<button type="button" class="ok">知道了</button>';
    function close() { mask.remove(); sh.remove(); }
    mask.onclick = close; sh.querySelector(".ok").onclick = close;
    document.body.appendChild(mask); document.body.appendChild(sh);
    closeCard(true);
  }

  var card = null;
  function closeCard(remember) {
    if (!card) return;
    if (remember) ls("a2hs_dismiss", String(Date.now()));
    var c = card; card = null; c.classList.remove("on");
    setTimeout(function () { c.remove(); }, 300);
  }

  function maybeShowCard() {
    if (!mobile || standalone || ls("a2hs_done")) return;
    var d = +ls("a2hs_dismiss") || 0;
    if (d && Date.now() - d < 30 * 86400000) return;
    // 造訪日數（同一天只算一次）
    var today = new Date().toISOString().slice(0, 10), days = (ls("a2hs_days") || "").split(",").filter(Boolean);
    if (days.indexOf(today) < 0) { days.push(today); ls("a2hs_days", days.slice(-10).join(",")); }
    if (days.length < cfg.days) return;
    injectCss();
    card = document.createElement("div"); card.className = "a2hs-card"; card.setAttribute("role", "dialog");
    card.innerHTML = '<img alt="" src="' + cfg.icon + '"><div class="t"><b>加到主畫面</b><span>之後可從手機桌面直接開啟' + cfg.name + '</span></div>' +
      '<button type="button" class="a2hs-go">加入</button><button type="button" class="a2hs-x" aria-label="關閉">×</button>';
    card.querySelector(".a2hs-go").onclick = openGuide;
    card.querySelector(".a2hs-x").onclick = function () { closeCard(true); };
    document.body.appendChild(card);
    requestAnimationFrame(function () { requestAnimationFrame(function () { if (card) card.classList.add("on"); }); });
  }

  window.addEventListener("beforeinstallprompt", function (e) { e.preventDefault(); deferred = e; });
  window.addEventListener("appinstalled", function () { ls("a2hs_done", "1"); closeCard(); syncEntries(); });
  document.addEventListener("click", function (e) {
    var t = e.target.closest && e.target.closest("[data-a2hs]");
    if (t) { e.preventDefault(); openGuide(); }
  });
  window.uxA2hs = { open: openGuide };

  // APP 模式：站外連結開新視窗，關掉就回到原本的 APP（2026-12-17）
  document.addEventListener("click", function (e) {
    if (!standalone || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    var a = e.target.closest && e.target.closest("a[href]");
    if (!a || a.hasAttribute("download")) return;
    var tg = (a.getAttribute("target") || "").toLowerCase();
    if (tg && tg !== "_self") return;
    var u; try { u = new URL(a.href, location.href); } catch (x) { return; }
    if (!/^https?:$/.test(u.protocol) || u.origin === location.origin) return;
    e.preventDefault();
    window.open(u.href, "_blank", "noopener");
  });

  function start() { syncEntries(); setTimeout(maybeShowCard, 2500); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
