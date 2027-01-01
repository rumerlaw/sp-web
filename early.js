// Runs before first paint on the home page: if the visitor came back from a plant page via "Back to shop",
// keep the page hidden until app.js has restored their scroll position (avoids a jump from the top).
try { if (sessionStorage.getItem("sp-restore") === "1" && !document.body) document.documentElement.style.opacity = "0"; } catch (e) {}

// Spina (plants, green) / Spiritus (candles & tarot, dark mystic) theme. Same site. A new visit always opens on Spina;
// the side you pick is remembered only while this browser tab stays open, so moving around the site keeps your choice.
(function () {
  var root = document.documentElement, KEY = "sp-realm";
  try { localStorage.removeItem(KEY); } catch (e) {}   // the old always-remembered choice is retired
  var store = null; try { store = window.sessionStorage; } catch (e) {}
  function get() { if (/^\/books\//.test(location.pathname) || /^\/spiritus\.html$/.test(location.pathname)) return "spiritus"; if (!/(^\/$|\/index\.html$)/.test(location.pathname)) return "spina"; try { var q = /[?&]realm=(spina|spiritus)/.exec(location.search); if (q) { store.setItem(KEY, q[1]); return q[1]; } return store.getItem(KEY) === "spiritus" ? "spiritus" : "spina"; } catch (e) { return "spina"; } }
  function set(r) {
    root.setAttribute("data-realm", r);
    root.style.backgroundColor = r === "spiritus" ? "#17122a" : "";   // no white flash while the page loads
    try { store.setItem(KEY, r); } catch (e) {}
    var b = document.querySelectorAll("[data-realm-btn]");
    for (var i = 0; i < b.length; i++) { var on = b[i].getAttribute("data-realm-btn") === r; b[i].classList.toggle("on", on); b[i].setAttribute("aria-pressed", on ? "true" : "false"); }
  }
  set(get());
  document.addEventListener("DOMContentLoaded", function () { set(root.getAttribute("data-realm") || "spina"); });
  // Menu links to the plant pages / plant sections of the home page switch back to the Spina (plants) theme first.
  document.addEventListener("click", function (e) {
    var a = e.target && e.target.closest ? e.target.closest("a[href]") : null;
    if (!a || root.getAttribute("data-realm") !== "spiritus") return;
    if (/(^|\/)(shop|about|faq|plant)\.html|#(about|collection|shop|faq)\b/.test(a.getAttribute("href") || "")) { set("spina"); document.dispatchEvent(new Event("realmchange")); }
  }, true);
  document.addEventListener("click", function (e) {
    var t = e.target && e.target.closest ? e.target.closest("[data-realm-btn]") : null;
    if (!t) return;
    e.preventDefault();
    if (!document.querySelector(".hero") || (/^\/spiritus\.html$/.test(location.pathname) && t.getAttribute("data-realm-btn") === "spina")) { location.href = "index.html?realm=" + t.getAttribute("data-realm-btn"); return; }   // other pages: go to that side's home page
    set(t.getAttribute("data-realm-btn")); document.dispatchEvent(new Event("realmchange"));
    if (document.querySelector(".hero")) window.scrollTo({ top: 0, behavior: "smooth" });
  });
})();

// Refresh / browser back on the home page or shop: keep the page hidden from the very first paint until app.js has put the
// visitor back where they were (otherwise the page flashes at the top first). app.js reveals it; this is only a safety net.
try {
  var nav = (performance.getEntriesByType("navigation")[0] || {}).type;
  if ((nav === "reload" || nav === "back_forward") && /(^\/$|\/index\.html$|\/shop\.html$)/.test(location.pathname) && parseInt(sessionStorage.getItem("sp-y") || "", 10) > 0) {
    document.documentElement.style.opacity = "0";
    setTimeout(function () { document.documentElement.style.opacity = ""; }, 2500);
  }
} catch (e) {}

// Mark the page as JavaScript-capable right away (so static fallback blocks that scripts replace never flash), and, on the Spiritus side, start fetching its banner immediately.
try {
  document.documentElement.classList.add("js");
  if (document.documentElement.getAttribute("data-realm") === "spiritus" && /(^\/$|\/index\.html$|^\/spiritus\.html$)/.test(location.pathname)) {
    var l = document.createElement("link"); l.rel = "preload"; l.as = "image"; l.fetchPriority = "high";
    l.href = matchMedia("(max-width:640px)").matches ? "assets/brand/hero-spiritus-mobile.webp" : "assets/brand/hero-spiritus.webp";
    document.head.appendChild(l);
  }
} catch (e) {}
