// The whole guide is one page. This script handles in-page jumps, the sidebar (toggle and
// the current entry), the site-wide search, table filters and the "Highlight changes
// since" choice (kept in localStorage). Works from file:// (no fetch needed).
(function () {
  "use strict";
  var KEY = "tom-highlight-since";

  // ---------------------------------------------------------------- header height
  // The top bar is sticky and wraps on narrow screens, so its height varies. Anchors,
  // the sticky sidebar and the scroll margins all read it from --hdr.
  var header = document.querySelector("header.top");
  function targetOfHash() {
    if (!location.hash || location.hash.length < 2) return null;
    try { return document.getElementById(decodeURIComponent(location.hash.slice(1))); }
    catch (e) { return null; }
  }
  function setHeaderHeight() {
    if (header) document.documentElement.style.setProperty("--hdr", header.offsetHeight + "px");
  }
  setHeaderHeight();
  window.addEventListener("resize", setHeaderHeight);
  if (header && "ResizeObserver" in window) new ResizeObserver(setHeaderHeight).observe(header);
  // Fonts settling can still move the target after the browser scrolled to it (pictures
  // cannot: every one has its width and height): scroll to it again once they have.
  // `lock` keeps the sidebar on the entry that was jumped to for as long as the reader
  // has not scrolled away from it (a target near the page end cannot reach the top).
  var lock = null;
  function realign() {
    var t = targetOfHash();
    if (t) { t.scrollIntoView(); lock = { id: t.id, y: window.scrollY }; }
  }
  if (location.hash) {
    realign();
    window.addEventListener("load", function () { realign(); showCurrent(); });
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { realign(); showCurrent(); });
  }

  // ---------------------------------------------------------------- search
  // Client-side search over search_index.js (every entry: name, kind, page#anchor).
  var q = document.getElementById("q"), box = document.getElementById("qr");
  var idx = window.SEARCH_INDEX || [], root = window.ROOT || "", sel = -1;
  function norm(s) { return (s || "").toLowerCase(); }
  function options() { return box ? Array.prototype.slice.call(box.querySelectorAll("a")) : []; }
  function choose(i) {
    var links = options();
    sel = links.length ? (i + links.length) % links.length : -1;
    links.forEach(function (l, n) {
      l.classList.toggle("sel", n === sel);
      l.setAttribute("aria-selected", n === sel ? "true" : "false");
    });
    if (sel >= 0) {
      q.setAttribute("aria-activedescendant", links[sel].id);
      links[sel].scrollIntoView({ block: "nearest" });
    } else { q.removeAttribute("aria-activedescendant"); }
  }
  function closeResults() {
    box.style.display = "none";
    q.setAttribute("aria-expanded", "false");
    q.removeAttribute("aria-activedescendant");
    sel = -1;
  }
  function show(list) {
    box.innerHTML = "";
    list.slice(0, 40).forEach(function (e, n) {
      var a = document.createElement("a");
      a.href = root + e.u;
      a.id = "qr-" + n;
      a.setAttribute("role", "option");
      var name = document.createElement("span");
      name.textContent = e.n;
      var kind = document.createElement("small");
      kind.textContent = e.k;
      a.appendChild(name);
      a.appendChild(kind);
      box.appendChild(a);
    });
    if (!list.length) {
      var none = document.createElement("div");
      none.className = "none";
      none.textContent = "Nothing found";
      box.appendChild(none);
    }
    box.style.display = "block";
    q.setAttribute("aria-expanded", "true");
    sel = -1;
  }
  if (q && box) {
    q.setAttribute("role", "combobox");
    q.setAttribute("aria-autocomplete", "list");
    q.setAttribute("aria-controls", "qr");
    q.setAttribute("aria-expanded", "false");
    box.setAttribute("role", "listbox");
    q.addEventListener("input", function () {
      var t = norm(q.value).trim();
      if (t.length < 2) { closeResults(); return; }
      var words = t.split(/\s+/);
      var hits = idx.filter(function (e) {
        var h = norm(e.n);
        return words.every(function (w) { return h.indexOf(w) >= 0; });
      });
      hits.sort(function (a, b) {
        var pa = norm(a.n).indexOf(t) === 0 ? 0 : 1, pb = norm(b.n).indexOf(t) === 0 ? 0 : 1;
        return pa - pb || a.n.localeCompare(b.n);
      });
      show(hits);
    });
    q.addEventListener("focus", function () { if (q.value.trim().length >= 2) q.dispatchEvent(new Event("input")); });
    q.addEventListener("keydown", function (ev) {
      var links = options();
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        if (box.style.display !== "block") q.dispatchEvent(new Event("input"));
        choose(sel < 0 ? (ev.key === "ArrowDown" ? 0 : links.length - 1) : sel + (ev.key === "ArrowDown" ? 1 : -1));
      } else if (ev.key === "Home" && links.length && sel >= 0) {
        ev.preventDefault(); choose(0);
      } else if (ev.key === "End" && links.length && sel >= 0) {
        ev.preventDefault(); choose(links.length - 1);
      } else if (ev.key === "Enter" && links.length) {
        ev.preventDefault();
        var chosen = links[Math.max(sel, 0)];
        if (!navigate(chosen.href)) window.location = chosen.href;
        closeResults();
      } else if (ev.key === "Escape") { closeResults(); }
    });
    document.addEventListener("click", function (ev) {
      if (!box.contains(ev.target) && ev.target !== q) closeResults();
    });
    // "/" focuses the search box from anywhere that is not a text field
    document.addEventListener("keydown", function (ev) {
      var tag = (ev.target.tagName || "").toLowerCase();
      if (ev.key === "/" && tag !== "input" && tag !== "textarea" && !ev.ctrlKey && !ev.metaKey) {
        ev.preventDefault();
        q.focus();
        q.select();
      }
    });
  }

  // ---------------------------------------------------------------- filters
  document.querySelectorAll("input.filter").forEach(function (inp) {
    var list = document.getElementById(inp.dataset.target);
    inp.addEventListener("input", function () {
      var t = norm(inp.value).trim();
      list.querySelectorAll(".idxrow").forEach(function (row) {
        row.style.display = norm(row.textContent).indexOf(t) >= 0 ? "" : "none";
      });
      list.querySelectorAll("h2").forEach(function (h) {
        var n = h.nextElementSibling, any = false;
        while (n && n.tagName !== "H2") {
          if (n.classList.contains("idxrow") && n.style.display !== "none") any = true;
          n = n.nextElementSibling;
        }
        h.style.display = any || !t ? "" : "none";
      });
    });
  });

  // ---------------------------------------------------------------- sidebar
  var toggle = document.querySelector(".navtoggle"), nav = document.getElementById("sidenav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var open = document.body.classList.toggle("navopen");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
    nav.addEventListener("click", function (ev) {
      if (ev.target.closest(".secs a, a.ch")) document.body.classList.remove("navopen");
    });
    document.addEventListener("click", function (ev) {
      if (document.body.classList.contains("navopen") && !nav.contains(ev.target) && ev.target !== toggle) {
        document.body.classList.remove("navopen");
      }
    });
  }

  // ---------------------------------------------------------------- current entry
  // The sidebar shows where the reader is: the last entry whose top is at or above the
  // bottom of the sticky header (plus a small epsilon: anchors stop 6px below it, see
  // style.css). After a jump the entry that was jumped to is shown, whatever the scroll
  // position, until the reader scrolls away from it.
  var EPS = 12;
  var spy = [], spyById = {}, active = null;
  if (nav) {
    Array.prototype.forEach.call(nav.querySelectorAll("a[href^='#']"), function (a) {
      var id = decodeURIComponent(a.getAttribute("href").slice(1));
      var el = document.getElementById(id);
      if (el && !spyById[id]) {
        spyById[id] = { id: id, el: el, a: a, block: a.closest(".chblock") };
        spy.push(spyById[id]);
      }
    });
    spy.sort(function (x, y) { return x.el.compareDocumentPosition(y.el) & 4 ? -1 : 1; });
  }
  function entryFor(id) {
    for (var el = document.getElementById(id); el && el !== document.body; el = el.parentElement) {
      if (el.id && spyById[el.id]) return spyById[el.id];
    }
    return null;
  }
  function bottomOfHeader() { return header ? header.getBoundingClientRect().bottom : 0; }
  function entryAtScroll() {
    var line = bottomOfHeader() + EPS, lo = 0, hi = spy.length - 1, found = -1;
    while (lo <= hi) {
      var mid = (lo + hi) >> 1;
      if (spy[mid].el.getBoundingClientRect().top <= line) { found = mid; lo = mid + 1; } else { hi = mid - 1; }
    }
    return found < 0 ? null : spy[found];
  }
  function setActive(entry) {
    if (entry === active) return;
    if (active) {
      active.a.classList.remove("active");
      active.a.removeAttribute("aria-current");
    }
    document.querySelectorAll("nav.side .chblock.cur").forEach(function (b) { b.classList.remove("cur"); });
    active = entry;
    if (!entry) return;
    entry.a.classList.add("active");
    entry.a.setAttribute("aria-current", "location");
    if (entry.block) entry.block.classList.add("cur");
    var r = entry.a.getBoundingClientRect(), n = nav.getBoundingClientRect();
    if (r.top < n.top + 8) nav.scrollTop -= n.top + 8 - r.top;
    else if (r.bottom > n.bottom - 8) nav.scrollTop += r.bottom - n.bottom + 8;
  }
  function showCurrent() {
    if (lock) {
      if (Math.abs(window.scrollY - lock.y) <= 3) { setActive(entryFor(lock.id)); return; }
      lock = null;
    }
    setActive(entryAtScroll());
  }
  var queued = false;
  function onScroll() {
    if (queued) return;
    queued = true;
    requestAnimationFrame(function () { queued = false; showCurrent(); });
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll);
  // Jump to an entry of this page: scroll there, remember the jump, show it in the sidebar.
  function jump(id) {
    var el = document.getElementById(id);
    if (!el) return false;
    el.scrollIntoView();
    lock = { id: id, y: window.scrollY };
    setActive(entryFor(id));
    return true;
  }
  // `href` of a link into this page ("#x" or "index.html#x"); false for any other link.
  function navigate(href) {
    var u;
    try { u = new URL(href, location.href); } catch (e) { return false; }
    if (u.hash.length < 2 || u.href.split("#")[0] !== location.href.split("#")[0]) return false;
    var id = decodeURIComponent(u.hash.slice(1));
    if (!document.getElementById(id)) return false;
    if (location.hash !== u.hash) history.pushState(null, "", u.hash);
    return jump(id);
  }
  document.addEventListener("click", function (ev) {
    if (ev.defaultPrevented || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
    var a = ev.target.closest ? ev.target.closest("a[href]") : null;
    if (!a || a.target || a.hasAttribute("download")) return;
    if (navigate(a.href)) {
      ev.preventDefault();
      if (box && box.contains(a)) closeResults();
    }
  });
  window.addEventListener("hashchange", function () {
    var t = targetOfHash();
    if (t) jump(t.id);
  });
  showCurrent();

  // ---------------------------------------------------------------- highlight changes since a version
  function vkey(v) { return (v || "").split(".").map(function (p) { return parseInt(p, 10) || 0; }); }
  function newer(a, b) {            // is version a later than version b?
    var x = vkey(a), y = vkey(b), n = Math.max(x.length, y.length);
    for (var i = 0; i < n; i++) {
      var d = (x[i] || 0) - (y[i] || 0);
      if (d) return d > 0;
    }
    return false;
  }
  var CH = window.TOM_CHANGES || {};
  var select = document.getElementById("vsel");
  var meta = {};
  (window.TOM_VERSIONS || []).forEach(function (v) { meta[v.id] = v; });
  var applied = null;

  function clearMarks() {
    document.querySelectorAll(".chg-new, .chg-add, .chg-mod").forEach(function (e) {
      e.classList.remove("chg-new", "chg-add", "chg-mod");
      if (e.dataset.was) { e.removeAttribute("title"); delete e.dataset.was; delete e.dataset.nocell; }
    });
    document.querySelectorAll(".since.shown, .newdot.shown").forEach(function (e) { e.classList.remove("shown"); });
    document.querySelectorAll(".chgremoved, .chgunlisted").forEach(function (e) { e.classList.remove("on"); e.textContent = ""; });
  }

  var ENTS = window.TOM_ENTS || {};

  function rowsOf(kind, id) {
    return document.querySelectorAll('[data-ent~="' + kind + ":" + id + '"]');
  }

  // the cell that shows one field: the row itself, or a part of it, marked data-f="field other-field ..."
  function cellOf(row, f) {
    var sel = '[data-f~="' + f + '"]';
    return row.matches(sel) ? row : row.querySelector(sel);
  }

  // what the guide has no entry for: listed per chapter (names), or counted when left out on purpose
  function listUnlisted(version, c) {
    var byCh = {};
    function note(kind, id) {
      if (rowsOf(kind, id).length) return;
      var e = ENTS[kind + ":" + id] || { n: id, c: "", x: false };
      (byCh[e.c] = byCh[e.c] || []).push({ key: kind + ":" + id, e: e });
    }
    Object.keys(c.added).forEach(function (k) { c.added[k].forEach(function (id) { note(k, id); }); });
    Object.keys(c.changed).forEach(function (k) { Object.keys(c.changed[k]).forEach(function (id) { note(k, id); }); });
    document.querySelectorAll(".chgunlisted").forEach(function (box) {
      var list = byCh[box.dataset.ch] || [];
      if (!list.length) return;
      var shown = list.filter(function (x) { return !x.e.x; });
      var left = list.filter(function (x) { return x.e.x; });
      if (shown.length) {
        box.appendChild(document.createTextNode("New or changed since " + version + ", without a guide entry yet:"));
        var ul = document.createElement("ul");
        shown.forEach(function (x) {
          var li = document.createElement("li");
          li.textContent = x.e.n;
          li.dataset.unlisted = x.key;
          ul.appendChild(li);
        });
        box.appendChild(ul);
      }
      if (left.length) {
        var p = document.createElement("span");
        p.className = "muted";
        p.textContent = left.length + (left.length === 1 ? " more entry is" : " more entries are") + " not covered by the guide (story characters, child and NPC forms).";
        left.forEach(function (x) {
          var s = document.createElement("i");
          s.hidden = true;
          s.dataset.unlisted = x.key;
          p.appendChild(s);
        });
        box.appendChild(p);
      }
      box.classList.add("on");
    });
  }

  function markSince(version) {
    document.querySelectorAll("[data-since]").forEach(function (el) {
      if (!newer(el.dataset.since, version)) return;
      if (el.classList.contains("since") || el.classList.contains("newdot")) el.classList.add("shown");
      else el.classList.add("chg-new");
    });
  }

  function markData(version) {
    var c = CH[version];
    if (!c) return;
    Object.keys(c.added).forEach(function (kind) {
      c.added[kind].forEach(function (id) {
        rowsOf(kind, id).forEach(function (row) { row.classList.add("chg-add"); });
      });
    });
    Object.keys(c.changed).forEach(function (kind) {
      Object.keys(c.changed[kind]).forEach(function (id) {
        rowsOf(kind, id).forEach(function (row) {
          Object.keys(c.changed[kind][id]).forEach(function (f) {
            var cell = cellOf(row, f);
            if (!cell) { cell = row; cell.dataset.nocell = f; }  // no cell for this field: the row stands in
            cell.classList.add("chg-mod");
            cell.dataset.was = "1";
            cell.title = "Was in " + version + ": " + c.changed[kind][id][f];
          });
        });
      });
    });
    document.querySelectorAll(".chgremoved").forEach(function (box) {
      var gone = c.removed[box.dataset.kind] || [];
      if (!gone.length) return;
      box.appendChild(document.createTextNode("Removed since " + version + ": "));
      gone.forEach(function (g) {
        var s = document.createElement("s");
        s.textContent = g.name;
        box.appendChild(s);
      });
      box.classList.add("on");
    });
    listUnlisted(version, c);
  }

  function describe(version) {
    var v = meta[version];
    if (!v) return "Mark what is new or changed after the chosen version.";
    var what = v.label ? " (" + v.label + ")" : "";
    return v.data
      ? "Version " + v.id + what + ". Highlights text marked as new, and table rows that differ from it."
      : "Version " + v.id + what + ". Highlights the parts marked as new in the text. No data snapshot of this version, so table rows are not compared.";
  }

  function apply(version) {
    if (version && !meta[version]) version = "";
    clearMarks();
    applied = version;
    if (select) { select.value = version; select.title = describe(version); }
    // Guide `since:` tags mean "not in the old 0.67 guide", so they only apply to that baseline.
    // Real game versions (with a data snapshot) are compared through markData alone.
    if (version) { if (CH[version]) { markData(version); } else { markSince(version); } }
    showCurrent();
  }

  function saved() {
    try { return localStorage.getItem(KEY) || ""; } catch (e) { return ""; }
  }
  if (select) {
    select.addEventListener("change", function () {
      try { localStorage.setItem(KEY, select.value); } catch (e) { /* private mode: not remembered */ }
      apply(select.value);
    });
  }
  // the choice follows the reader: this page, a reload, the other tabs, back and forward
  window.addEventListener("storage", function (ev) { if (ev.key === KEY) apply(saved()); });
  window.addEventListener("pageshow", function () { if (saved() !== applied) apply(saved()); });
  window.addEventListener("hashchange", function () { if (saved() !== applied) apply(saved()); });
  apply(saved());
})();
