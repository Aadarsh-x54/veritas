/* Veritas front end: no framework, no tracking, nothing stored in the browser. */
(() => {
  "use strict";
  const API = (window.VERITAS_API || "").replace(/\/$/, "");
  const $ = (id) => document.getElementById(id);
  const els = {
    form: $("checker"), text: $("offer-text"), file: $("offer-file"), fileName: $("file-name"), drop: $("drop"),
    tabText: $("tab-text"), tabFile: $("tab-file"), panelText: $("panel-text"), panelFile: $("panel-file"),
    submit: $("submit"), working: $("working"), error: $("error"), samples: $("sample-list"),
    viewInput: $("view-input"), viewResult: $("view-result"),
    score: $("score"), scaleMark: $("scale-mark"), verdict: $("verdict"), summary: $("summary"),
    steps: $("steps"), sourceNote: $("source-note"), flags: $("flags"), offer: $("offer"), again: $("again"),
  };
  let mode = "text";
  const MAX_CHARS = 20_000;
  let lastResult = null;

  // ---------------------------------------------------------------- tabs
  function setMode(next) {
    mode = next;
    const isText = next === "text";
    els.tabText.setAttribute("aria-selected", String(isText));
    els.tabFile.setAttribute("aria-selected", String(!isText));
    els.tabText.tabIndex = isText ? 0 : -1;
    els.tabFile.tabIndex = isText ? -1 : 0;
    els.panelText.hidden = !isText;
    els.panelFile.hidden = isText;
    hideError();
  }
  els.tabText.addEventListener("click", () => setMode("text"));
  els.tabFile.addEventListener("click", () => setMode("file"));
  [els.tabText, els.tabFile].forEach((tab) => tab.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      const next = mode === "text" ? "file" : "text";
      setMode(next);
      (next === "text" ? els.tabText : els.tabFile).focus();
    }
  }));

  // ---------------------------------------------------------------- file input
  els.file.addEventListener("change", () => {
    const f = els.file.files[0];
    els.fileName.textContent = f ? f.name : "Choose a screenshot or PDF";
  });
  ["dragenter", "dragover"].forEach((t) => els.drop.addEventListener(t, (e) => { e.preventDefault(); els.drop.classList.add("is-over"); }));
  ["dragleave", "drop"].forEach((t) => els.drop.addEventListener(t, () => els.drop.classList.remove("is-over")));
  els.drop.addEventListener("drop", (e) => {
    e.preventDefault();
    if (e.dataTransfer.files.length) {
      els.file.files = e.dataTransfer.files;
      els.file.dispatchEvent(new Event("change"));
    }
  });

  // paste a screenshot straight into the text box -> switch to upload with that image
  els.text.addEventListener("paste", (e) => {
    const item = [...(e.clipboardData?.items || [])].find((i) => i.kind === "file" && /^image\//.test(i.type));
    if (!item) return;
    e.preventDefault();
    const f = item.getAsFile();
    const dt = new DataTransfer();
    dt.items.add(new File([f], f.name || "pasted-screenshot.png", { type: f.type }));
    els.file.files = dt.files;
    els.file.dispatchEvent(new Event("change"));
    setMode("file");
  });
  const lengthNote = document.createElement("p");
  lengthNote.className = "note";
  lengthNote.hidden = true;
  els.panelText.appendChild(lengthNote);
  els.text.addEventListener("input", () => {
    const n = els.text.value.length;
    lengthNote.hidden = n <= MAX_CHARS;
    lengthNote.textContent = `Only the first ${MAX_CHARS.toLocaleString("en-IN")} characters will be checked (you have ${n.toLocaleString("en-IN")}).`;
  });

  // ---------------------------------------------------------------- samples
  fetch(`${API}/samples`).then((r) => (r.ok ? r.json() : [])).then((list) => {
    list.forEach((s) => {
      const li = document.createElement("li");
      const b = document.createElement("button");
      b.type = "button";
      b.innerHTML = `<span></span><span></span>`;
      b.firstChild.textContent = s.title;
      b.lastChild.textContent = s.kind;
      b.addEventListener("click", () => {
        setMode("text");
        els.text.value = s.text;
        els.text.focus();
        els.text.setSelectionRange(0, 0);
        els.text.scrollTop = 0;
        els.form.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
      });
      li.appendChild(b);
      els.samples.appendChild(li);
    });
    if (!list.length) els.samples.closest("section").hidden = true;
  }).catch(() => { els.samples.closest("section").hidden = true; });

  // ---------------------------------------------------------------- submit
  function showError(msg) { els.error.textContent = msg; els.error.hidden = false; }
  function hideError() { els.error.hidden = true; }
  function busy(on) {
    els.submit.disabled = on;
    els.working.hidden = !on;
    els.submit.textContent = on ? "Checking\u2026" : "Check this offer";
  }

  const TIMEOUT_MS = 90_000;
  function post(url, init) {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
    return fetch(url, { ...init, signal: ctl.signal }).finally(() => clearTimeout(timer));
  }

  els.form.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideError();
    if (els.submit.disabled) return;
    let req;
    if (mode === "text") {
      const text = els.text.value.trim();
      if (text.length < 20) { showError("Please paste the full offer \u2014 at least a sentence or two."); els.text.focus(); return; }
      req = post(`${API}/analyze`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
    } else {
      const f = els.file.files[0];
      if (!f) { showError("Choose a screenshot or PDF first."); return; }
      if (f.size > 8 * 1024 * 1024) { showError("That file is larger than 8 MB."); return; }
      const body = new FormData();
      body.append("file", f);
      req = post(`${API}/analyze-file`, { method: "POST", body });
    }
    busy(true);
    try {
      const res = await req;
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Something went wrong (error ${res.status}). Please try again.`);
      render(data);
    } catch (err) {
      const msg = err.name === "AbortError" ? "That took too long. Please try again, or paste a shorter text."
        : /Failed to fetch|NetworkError|Load failed/i.test(err.message) ? "Veritas could not reach its server. Check your connection and try again."
        : err.message;
      showError(msg);
    } finally {
      busy(false);
    }
  });

  const copyBtn = document.getElementById("copy");
  if (copyBtn) copyBtn.addEventListener("click", async () => {
    if (!lastResult) return;
    const d = lastResult;
    const lines = [`Veritas check: ${d.score}/100, ${d.verdict}`, "", d.explanation.summary, ""];
    if (d.flags.length) { lines.push("Red flags:"); d.flags.forEach((f, i) => lines.push(`${i + 1}. ${f.title}: \u201c${f.quote}\u201d`)); lines.push(""); }
    lines.push("What to do:"); d.explanation.next_steps.forEach((s) => lines.push(`- ${s}`));
    try { await navigator.clipboard.writeText(lines.join("\n")); copyBtn.textContent = "Copied"; }
    catch { copyBtn.textContent = "Copy failed"; }
    setTimeout(() => { copyBtn.textContent = "Copy result"; }, 1800);
  });

  els.again.addEventListener("click", () => {
    els.viewResult.hidden = true;
    els.viewInput.hidden = false;
    els.viewInput.classList.remove("fade-in"); void els.viewInput.offsetWidth; els.viewInput.classList.add("fade-in");
    els.text.value = "";
    els.file.value = "";
    els.fileName.textContent = "Choose a screenshot or PDF";
    window.scrollTo(0, 0);
    els.text.focus();
  });

  // ---------------------------------------------------------------- render
  const SEV = { high: "High", medium: "Medium", low: "Low" };

  function render(d) {
    lastResult = d;
    els.score.firstChild.nodeValue = String(d.score);
    els.scaleMark.style.left = `${d.score}%`;
    els.verdict.textContent = d.verdict;
    els.verdict.className = `verdict small-caps v-${d.verdict_key}`;
    els.summary.textContent = d.explanation.summary;
    els.steps.replaceChildren(...d.explanation.next_steps.map((s) => { const li = document.createElement("li"); li.textContent = s; return li; }));
    els.sourceNote.textContent = d.explanation.source.startsWith("ollama")
      ? `Explanation written by a local language model (${d.explanation.source.slice(7)}) from the flags below only.`
      : "Explanation assembled from the flags below.";

    // flags
    if (!d.flags.length) {
      const p = document.createElement("p");
      p.className = "empty";
      p.textContent = "None of the warning signs we look for appear in this offer. The score comes from how closely its wording resembles known scams.";
      els.flags.replaceChildren(p);
    } else {
      els.flags.replaceChildren(...d.flags.map((f, i) => flagItem(f, i + 1)));
    }
    els.offer.replaceChildren(annotate(d.text, d.flags));

    els.viewInput.hidden = true;
    els.viewResult.hidden = false;
    els.viewResult.classList.remove("fade-in"); void els.viewResult.offsetWidth; els.viewResult.classList.add("fade-in");
    window.scrollTo(0, 0);
    els.viewResult.focus({ preventScroll: true });
    document.title = `${d.score} / 100 \u2014 ${d.verdict} \u2014 Veritas`;
  }

  function flagItem(f, n) {
    const li = document.createElement("li");
    li.className = "flag";
    li.dataset.n = n;
    const body = document.createElement("div");
    const h = document.createElement("h3");
    h.textContent = f.title;
    const sev = document.createElement("span");
    sev.className = "sev";
    sev.textContent = SEV[f.severity];
    h.appendChild(sev);
    const q = document.createElement("blockquote");
    q.appendChild(emphasise(f.quote, f.match));
    const p = document.createElement("p");
    p.textContent = f.detail;
    const a = document.createElement("a");
    a.className = "jump";
    a.href = `#mark-${n}`;
    a.textContent = "Show in the offer";
    a.addEventListener("click", (e) => {
      e.preventDefault();
      const m = document.getElementById(`mark-${n}`);
      if (m) { m.scrollIntoView({ block: "center" }); activate(n, true); m.focus({ preventScroll: true }); }
    });
    p.append(" ", a);
    body.append(h, q, p);
    li.appendChild(body);
    li.addEventListener("mouseenter", () => activate(n, true));
    li.addEventListener("mouseleave", () => activate(n, false));
    li.addEventListener("focusin", () => activate(n, true));
    li.addEventListener("focusout", () => activate(n, false));
    return li;
  }

  function emphasise(quote, match) {
    const frag = document.createDocumentFragment();
    const i = match ? quote.toLowerCase().indexOf(match.toLowerCase()) : -1;
    if (i < 0) { frag.append(`\u201c${quote}\u201d`); return frag; }
    const b = document.createElement("b");
    b.textContent = quote.slice(i, i + match.length);
    frag.append(`\u201c${quote.slice(0, i)}`, b, `${quote.slice(i + match.length)}\u201d`);
    return frag;
  }

  function activate(n, on) {
    document.querySelectorAll(`[data-flags~="${n}"]`).forEach((m) => m.classList.toggle("is-active", on));
    document.querySelectorAll(`.flag[data-n="${n}"]`).forEach((m) => m.classList.toggle("is-active", on));
  }

  // Wrap flagged spans of the offer in <mark>, merging overlapping spans.
  function annotate(text, flags) {
    const frag = document.createDocumentFragment();
    const spans = flags.map((f, i) => ({ s: f.start, e: f.end, n: i + 1 }))
      .filter((x) => x.s >= 0 && x.e <= text.length && x.e > x.s)
      .sort((a, b) => a.s - b.s);
    const merged = [];
    for (const sp of spans) {
      const last = merged[merged.length - 1];
      if (last && sp.s < last.e) { last.e = Math.max(last.e, sp.e); last.ns.push(sp.n); }
      else merged.push({ s: sp.s, e: sp.e, ns: [sp.n] });
    }
    let pos = 0;
    for (const m of merged) {
      frag.append(text.slice(pos, m.s));
      const mark = document.createElement("mark");
      mark.id = `mark-${m.ns[0]}`;
      m.ns.slice(1).forEach((n) => { const a = document.createElement("span"); a.id = `mark-${n}`; mark.appendChild(a); });
      mark.dataset.flags = m.ns.join(" ");
      mark.tabIndex = -1;
      mark.append(text.slice(m.s, m.e));
      const sup = document.createElement("sup");
      sup.textContent = m.ns.join(", ");
      sup.setAttribute("aria-label", `flag ${m.ns.join(" and ")}`);
      mark.appendChild(sup);
      mark.addEventListener("mouseenter", () => m.ns.forEach((n) => activate(n, true)));
      mark.addEventListener("mouseleave", () => m.ns.forEach((n) => activate(n, false)));
      frag.appendChild(mark);
      pos = m.e;
    }
    frag.append(text.slice(pos));
    return frag;
  }
})();
