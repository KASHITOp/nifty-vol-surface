// The Daily Smile: receipts, lazy Plotly, the repaired-surface toggle. No framework.
(function () {
  "use strict";
  var R = JSON.parse(document.getElementById("receipts").textContent || "{}");
  var pop = document.getElementById("receipt");
  var last = null;
  var esc = function (s) {
    return String(s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  };

  function fileHtml(s) {
    return '<div class="file"><dl><dt>File</dt><dd>' + esc(s.file) + "</dd>" +
      "<dt>sha256</dt><dd>" + esc(s.sha256.slice(0, 10)) + '… <button type="button" data-sha="' +
      esc(s.sha256) + '">Copy full hash</button></dd>' +
      "<dt>Date</dt><dd>" + esc(s.trade_date) + "</dd></dl></div>";
  }

  function open(el) {
    var r = R[el.getAttribute("data-src")];
    if (!r) return;
    var src = r.src, shown = src.slice(0, 3), rest = src.slice(3);
    var html = '<button type="button" class="close" aria-label="Close receipt">×</button>' +
      '<h2 id="receipt-h">Receipt' + (r.repaired ? " · REPAIRED — not market data" : "") + "</h2>" +
      (r.text ? '<p class="val">' + esc(r.text) + (r.unit ? " <small>" + esc(r.unit) + "</small>" : "") + "</p>" : "") +
      "<p>" + esc(r.how) + "</p>" + shown.map(fileHtml).join("");
    if (rest.length) {
      html += "<details><summary>" + rest.length + " more source files</summary>" + rest.map(fileHtml).join("") + "</details>";
    }
    pop.innerHTML = html;
    pop.hidden = false;
    if (!window.matchMedia("(max-width:640px)").matches) {
      var b = el.getBoundingClientRect();
      var left = Math.min(window.scrollX + b.left, window.scrollX + document.documentElement.clientWidth - pop.offsetWidth - 12);
      pop.style.left = Math.max(12, left) + "px";
      pop.style.top = (window.scrollY + b.bottom + 8) + "px";
    }
    last = el;
    pop.querySelector(".close").focus();
  }

  function close() {
    if (pop.hidden) return;
    pop.hidden = true;
    if (last) last.focus();
  }

  document.addEventListener("click", function (e) {
    var sha = e.target.closest("[data-sha]");
    if (sha) {
      var h = sha.getAttribute("data-sha");
      if (navigator.clipboard) navigator.clipboard.writeText(h);
      sha.textContent = "Copied";
      return;
    }
    if (e.target.closest(".close")) { close(); return; }
    var el = e.target.closest("[data-src]");
    if (el) { e.preventDefault(); open(el); return; }
    if (!pop.contains(e.target)) close();
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { close(); return; }
    var el = e.target.closest && e.target.closest(".num[data-src]");
    if (el && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); open(el); }
  });

  // Plotly loads only when a chart comes near the viewport.
  var loading = null;
  function plotly() {
    if (!loading) {
      loading = new Promise(function (ok, fail) {
        var s = document.createElement("script");
        s.src = document.documentElement.getAttribute("data-root") + "static/plotly.min.js";
        s.onload = ok; s.onerror = fail;
        document.head.appendChild(s);
      });
    }
    return loading;
  }
  function draw(el) {
    var fig = JSON.parse(document.getElementById(el.getAttribute("data-fig")).textContent);
    plotly().then(function () {
      window.Plotly.newPlot(el, fig.data, fig.layout, { displayModeBar: false, displaylogo: false, responsive: true });
    });
  }
  var plots = document.querySelectorAll(".plot[data-fig]");
  if (plots.length) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { io.unobserve(e.target); draw(e.target); } });
    }, { rootMargin: "300px" });
    plots.forEach(function (p) { io.observe(p); });
  }

  // Narrow screens show each table row as a card; the labels are the column headings.
  document.querySelectorAll("table").forEach(function (tb) {
    var heads = Array.prototype.map.call(tb.querySelectorAll("thead th"), function (h) { return h.textContent.trim(); });
    tb.querySelectorAll("tbody tr").forEach(function (r) {
      Array.prototype.forEach.call(r.children, function (c, i) { c.setAttribute("data-label", heads[i] || ""); });
    });
  });
  document.documentElement.classList.add("js-cards");

  var t = document.querySelector(".toggle[aria-controls]");
  if (t) {
    t.addEventListener("click", function () {
      var panel = document.getElementById(t.getAttribute("aria-controls"));
      var on = t.getAttribute("aria-expanded") !== "true";
      t.setAttribute("aria-expanded", String(on));
      panel.hidden = !on;
      panel.parentElement.classList.toggle("open", on);
      t.textContent = on ? "Hide the repaired surface" : "Show the repaired surface beside it";
      if (window.Plotly) document.querySelectorAll(".plot3d").forEach(function (p) { if (p.data) window.Plotly.Plots.resize(p); });
    });
  }
})();
