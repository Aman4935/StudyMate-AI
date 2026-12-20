"use strict";
const $ = (s) => document.querySelector(s);
const clean = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const glyph = {
  ask: "M5 18l-2 3V6a3 3 0 013-3h12a3 3 0 013 3v9a3 3 0 01-3 3H5z M12 6q0 4.5 4.5 4.5Q12 10.5 12 15q0-4.5-4.5-4.5Q12 10.5 12 6Z",
  book: "M12 6Q8 3 2 4v15q6-1 10 2 4-3 10-2V4q-6-1-10 2v15",
  quiz: "M5 4h3m8 0h3a1 1 0 011 1v15a2 2 0 01-2 2H6a2 2 0 01-2-2V5a1 1 0 011-1 M8 3q0-1 1-1h6q1 0 1 1v3H8z M8 13l3 3 5-6",
  cards: "M6 8h15v13H6zM2 17V4h15M10 12h7m-7 4h4",
  progress: "M4 20V11m7 9V4m7 16V8",
  plus: "M12 5v14M5 12h14",
  close: "M6 6l12 12M6 18L18 6",
  right: "M4 12h15m-6-6 6 6-6 6",
  up: "M12 20V4m-7 7 7-7 7 7",
  back: "M20 12H4m6-6-6 6 6 6",
  next: "M9 5l7 7-7 7",
  link: "M5 19 19 5M6 5h13v13",
  file: "M6 2h8l5 5v13a2 2 0 01-2 2H6a2 2 0 01-2-2V4q0-2 2-2zM14 2v6h5M8 12h7m-7 4h5",
  history: "M3 11a9 9 0 119 10q-5 0-7-4M3 5v6h6m3-4v5l4 2",
  settings: "M3 6h9m4 0h5M3 18h5m4 0h9 M16 6a2 2 0 11-4 0 2 2 0 114 0M12 18a2 2 0 11-4 0 2 2 0 114 0",
  menu: "M3 6h18M3 12h18M3 18h18",
  down: "M6 9l6 6 6-6",
  upload: "M3 15v5h18v-5M12 16V3m-5 5 5-5 5 5",
  download: "M3 16v5h18v-5M12 3v13m-5-5 5 5 5-5",
  trash: "M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7",
  check: "M4 12l5 5L20 6",
  copy: "M8 8h13v13H8zM3 16V3h13",
  spark: "M10 5q0 8 8 8-8 0-8 8 0-8-8-8 8 0 8-8zM19 2v6m-3-3h6",
  layers: "M2 7l10-5 10 5-10 5L2 7zm0 5 10 5 10-5M2 17l10 5 10-5",
  info: "M21 12a9 9 0 11-18 0 9 9 0 1118 0M12 11v5m0-9v.5",
  eye: "M2 12q10-16 20 0-10 16-20 0zM15 12a3 3 0 11-6 0 3 3 0 116 0",
  clock: "M21 12a9 9 0 11-18 0 9 9 0 1118 0M12 6v6l4 2",
};
const icon = (name, size = 19) =>
  `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="${glyph[name]}"/></svg>`;
const screens = { ask: "Ask your notes", book: "Study guide", quiz: "Practice", progress: "Progress" };
const S = {
  docs: [],
  ids: [],
  tab: "ask",
  settings: JSON.parse(localStorage.studySettings || "{}"),
  data: {},
  thread: [],
  limit: 8,
  guide: [],
  round: null,
  focus: null,
  busy: false,
};
const title = (id) => S.docs.find((d) => d.id === id)?.name || "Source";
const plural = (n, noun) => n + " " + noun + (n === 1 ? "" : "s");
const locationLabel = (name, n) => (/\.pdf$/i.test(name) ? "Page " : "Section ") + n;
const button = (a, label, symbol = "", css = "btn", extra = "") =>
  `<button class="${css}" data-act="${a}" ${extra}>${symbol ? icon(symbol) : ""}${label}</button>`;
const small = (a, label, symbol, extra = "") =>
  button(a, "", symbol, "iconbtn", `aria-label="${label}" title="${label}" ${extra}`);
let timer;
function toast(message) {
  clearTimeout(timer);
  $("#toast").textContent = message;
  $("#toast").hidden = false;
  timer = setTimeout(() => ($("#toast").hidden = true), 5200);
}
function dialog(title, html) {
  $("#modal").innerHTML =
    `<div class="modalhead"><h2 id="dialog-title">${title}</h2>${small("close", "Close", "close")}</div>${html}`;
  if (!$("#modal").open) $("#modal").showModal();
}
function closeDialog() {
  $("#modal").close();
}
async function request(path, data, method) {
  const config = { method: method || (data ? "POST" : "GET"), headers: { "X-StudyMate": "local" } };
  if (data instanceof FormData) config.body = data;
  else if (data) {
    config.body = JSON.stringify({ ids: S.ids, ...data });
    config.headers["Content-Type"] = "application/json";
  }
  const res = await fetch("/api/" + path, config);
  const result = await res.json().catch(() => ({}));
  if (!res.ok)
    throw Error(
      typeof result.detail === "string"
        ? result.detail
        : "Request failed. Check your input and try again.",
    );
  return result;
}
function sidebar() {
  $("#sidebar").innerHTML = `
    <div class="brand"><img src="/web/logo.svg" alt="" width="38">StudyMate${button("menu", "", "close", "iconbtn mobile", 'aria-label="Close menu"')}</div>
    <div class="caption">Workspace</div>
    <nav>${Object.entries(screens)
      .map(([k, v]) =>
        button("nav", v, k, "navitem " + (S.tab === k ? "active" : ""), `data-key="${k}"`),
      )
      .join("")}</nav>
    <div class="sourcetitle"><div class="caption">My sources</div>${small("add", "Add files", "plus")}</div>
    <div class="files">${S.docs
      .map(
        (d) => `<div class="file-row">
      <input type="checkbox" data-id="${d.id}" aria-label="Select ${clean(d.name)}" ${S.ids.includes(d.id) ? "checked" : ""}>
      <button class="file" data-act="read" data-id="${d.id}" title="Read ${clean(d.name)}"><b>${clean(d.name.replace(/\.(pdf|txt|md)$/i, ""))}</b>
      <span>${d.demo ? "Sample · " : ""}${plural(d.readable, /\.pdf$/i.test(d.name) ? "page" : "section")}</span></button>
      ${small("remove", "Remove source", "trash", `data-id="${d.id}"`)}
    </div>`,
      )
      .join("")}</div>
    ${button("add", "Add sources", "plus", "btn dashed")}
    <div class="sidefoot">${button("settings", "Settings", "settings", "navitem")}</div>`;
}
function topbar() {
  $("#topbar").innerHTML =
    `<div class="flex">${button("menu", "", "menu", "iconbtn mobile", 'aria-label="Open menu"')}<span class="crumb">Workspace</span><span class="crumb">${icon("next", 14)}</span><strong>${screens[S.tab]}</strong></div>
  <div class="flex">${button("settings", '<i class="live"></i>' + (S.settings.generate ? "Local AI" : "Local mode"), "", "mode")}
  ${button("history", "History", "history", "btn history")}</div>`;
}
function menu(open) {
  $("#sidebar").classList.toggle("show", open);
  $("#shade").hidden = !open;
}
async function sync() {
  localStorage.studyIds = JSON.stringify(S.ids);
  S.data = S.ids.length ? await request("workspace", {}) : { stats: {}, history: [], prompts: [] };
}
async function load(selection) {
  const { docs, ocr } = await request("sources");
  S.docs = docs;
  S.ocr = ocr;
  const ids = selection ?? JSON.parse(localStorage.studyIds || "null");
  S.ids = ids === null ? docs.map((d) => d.id) : ids.filter((id) => docs.some((d) => d.id === id));
  if (ids?.length && !S.ids.length && docs.length) S.ids = [docs[0].id];
  await newScope();
}
async function newScope() {
  S.thread = [];
  S.round = null;
  S.focus = null;
  sidebar();
  topbar();
  $("#content").innerHTML = '<p class="loading">Preparing your notes…</p>';
  await sync();
  await render();
}
async function navigate(tab) {
  menu(false);
  closeDialog();
  S.tab = tab;
  if (tab !== "quiz") {
    S.round = null;
    S.focus = null;
  }
  if (tab === "progress") await sync();
  await render();
  window.scrollTo({ top: 0 });
}
async function render() {
  sidebar();
  topbar();
  let html;
  if (!S.ids.length) {
    html = `<div class="empty"><img src="/web/book.svg" alt="" width="250"><h1>Choose your sources</h1><p>Select files in the sidebar or add new study material.</p><div class="flex">${S.docs.length ? button("selectAll", "Select all", "layers") : button("sample", "Use sample notes", "book")}${button("add", "Add sources", "plus", "primary")}</div></div>`;
  } else if (S.tab === "ask") html = askScreen();
  else if (S.tab === "book") html = await guideScreen();
  else if (S.tab === "quiz") html = practiceScreen();
  else html = progressScreen();
  $("#content").innerHTML = html;
}
function fileDialog() {
  menu(false);
  dialog(
    "Add sources",
    `
  <label class="drop" id="drop">${icon("upload", 32)}<b>Choose files or drop them here</b>
    <span>PDF, TXT or Markdown · Up to 20 MB each</span><input type="file" multiple accept=".pdf,.md,.txt" id="files"></label>
  <label class="check"><input id="ocr" type="checkbox" ${S.ocr ? "" : "disabled"}>Read scanned pages with English OCR</label>
  ${!S.ocr ? '<p class="hint">Install Tesseract and restart StudyMate to enable OCR.</p>' : ""}
  <div id="uploadlog" role="status"></div>
  <div class="row border"><a href="/api/sample">Download sample PDF</a>${button("sample", "Load sample", "book", "btn")}</div>`,
  );
  $("#files").onchange = (e) => run(() => uploadFiles([...e.target.files]));
  $("#drop").ondragover = (e) => {
    e.preventDefault();
    e.currentTarget.classList.add("over");
  };
  $("#drop").ondragleave = (e) => e.currentTarget.classList.remove("over");
  $("#drop").ondrop = (e) => {
    e.preventDefault();
    run(() => uploadFiles([...e.dataTransfer.files]));
  };
}
async function uploadFiles(files) {
  if (!files.length) return;
  const ocr = $("#ocr").checked,
    log = $("#uploadlog"),
    added = [],
    notes = [];
  $("#files").disabled = true;
  for (const f of files) {
    log.textContent = "Reading " + f.name + "…";
    try {
      if (f.size > 20 * 1024 * 1024) throw Error("Larger than 20 MB.");
      const form = new FormData();
      form.append("file", f);
      form.append("ocr", ocr);
      const result = await request("upload", form);
      added.push(result.id);
      if (result.duplicate) notes.push(f.name + " was already in your sources.");
      if (result.skipped)
        notes.push(f.name + " · " + plural(result.skipped, "unreadable page") + " skipped.");
    } catch (e) {
      notes.push(f.name + " · " + e.message);
    }
  }
  if (added.length) {
    const keep = S.ids.filter((id) => !S.docs.find((d) => d.id === id)?.demo);
    await load([...new Set([...keep, ...added])]);
  }
  if (notes.length) {
    dialog(
      "Import details",
      notes.map((x) => "<p>" + clean(x) + "</p>").join("") + button("close", "Done", "", "primary"),
    );
  } else {
    closeDialog();
    toast("Your notes are ready.");
  }
}
async function readPage(id, n, quote) {
  const page = await request("sources/" + id + "/" + (n || 1));
  const safe = clean(page.body);
  const body = quote ? safe.replace(clean(quote), (match) => "<mark>" + match + "</mark>") : safe;
  dialog(
    "Source reader",
    `<div class="row"><span class="hint">${clean(page.name)}</span><b class="tag">${locationLabel(page.name, page.page)}</b></div>
    <article class="reader"><h3>${clean(page.title)}</h3>${body}</article>
    <div class="row border">${button("read", "Previous", "back", "btn", `data-id="${id}" data-n="${page.previous}" ${page.previous ? "" : "disabled"}`)}
    ${button("read", "Next page", "right", "btn", `data-id="${id}" data-n="${page.next}" ${page.next ? "" : "disabled"}`)}</div>`,
  );
  $("mark")?.scrollIntoView({ block: "center" });
}
async function settings() {
  menu(false);
  const m = await request("models");
  const option = (
    key,
    label,
    model,
    ok,
  ) => `<label class="check"><input type="checkbox" id="${key}" ${S.settings[key] ? "checked" : ""} ${ok || S.settings[key] ? "" : "disabled"}>${label}</label>
    <p class="hint">${clean(model)} · ${ok ? "Ready" : "Unavailable"}</p>`;
  dialog(
    "Study settings",
    `<p>StudyMate uses local search and exact excerpts by default. To enable additional features, run Ollama with the models below.</p>
    ${option("semantic", "Semantic search", m.embed, m.can_embed)}
    ${option("generate", "AI explanations", m.chat, m.can_chat)}
    <p class="hint">AI explanations can contain mistakes. Check the highlighted source for each claim.</p>
    <div class="row border">${button("settings", "Refresh models", "history")}${button("saveSettings", "Save settings", "check", "primary")}</div>`,
  );
}
function history() {
  const rows = S.data.history || [];
  dialog(
    "Question history",
    rows.length
      ? `<p class="hint">Recent questions for the selected sources</p>` +
          rows
            .map((q, i) =>
              button(
                "reopen",
                clean(q.question) + icon("next"),
                "history",
                "listitem",
                `data-i="${i}"`,
              ),
            )
            .join("") +
          '<div class="border">' +
          button("clear", "Clear this history", "trash", "btn") +
          "</div>"
      : "<p>Questions for these sources will appear here.</p>",
  );
}
function askScreen() {
  const box = `<form id="askForm" class="askbox">
    <textarea id="question" aria-label="Question" maxlength="800" placeholder="Ask a question about your notes…" required></textarea>
    <div class="row">${button("scope", plural(S.ids.length, "source") + icon("down", 14), "layers", "sourcebtn", 'type="button"')}
      <button class="primary" type="submit">Ask ${icon("up", 17)}</button>
    </div></form>`;
  if (S.thread.length) {
    return `<div class="row"><h2>Questions &amp; answers</h2>${button("new", "New session", "plus")}</div>
      ${S.thread.map((q, i) => answerBlock(q, i)).join("")}<div class="dock">${box}</div>`;
  }
  const prompts = S.data.prompts
    .map((p, i) => button("prompt", clean(p) + icon("link", 18), "", "prompt", `data-i="${i}"`))
    .join("");
  return `<section class="hero">
    <img src="/web/book.svg" class="heroart" alt="">
    <div class="eyebrow">${icon("spark", 18)} Study assistant</div>
    <h1>Ask your <em>notes</em></h1>
    <p>Get answers with references to the exact pages.</p>
    ${box}
  </section>
  <div class="homegrid">
    <section><h2>Try asking</h2><div class="suggestions">${prompts || "<p>Ask about a term from your selected notes.</p>"}</div></section>
    <section><h2>Study tools</h2><div class="tools">
    ${tool("book", "Study guide", "Review the key ideas", "mint")}
    ${tool("quiz", "Practice quiz", "Check your understanding", "peach")}
    ${tool("flash", "Flashcards", "Recall important terms", "lilac")}</div></section>
  </div>`;
}
function tool(action, label, sub, color) {
  return `<button data-act="tool" data-key="${action}" class="tool">
    <span class="square ${color}">${icon(action === "flash" ? "cards" : action, 21)}</span>
    <span><b>${label}</b><small>${sub}</small></span>${icon("next", 17)}</button>`;
}
function cite(item, quote = "") {
  return `<button class="cite" data-act="read" data-id="${item.doc}" data-n="${item.page}" data-quote="${clean(quote)}"
    title="${clean(item.name)}">${icon("file", 14)}${S.ids.length > 1 ? clean(item.name) + " · " : ""}${locationLabel(item.name, item.page)}</button>`;
}
function answerBlock(entry, i) {
  const a = entry.response;
  return `<section class="answer">
    <h3>${clean(entry.question)}</h3>
    <div class="answerbody"><div class="row"><span class="eyebrow">${icon("spark", 16)} ${clean(a.mode)}</span>${small("copy", "Copy answer with citations", "copy", `data-i="${i}"`)}</div>
      ${a.warning ? '<p class="hint">' + clean(a.warning) + "</p>" : ""}
      ${
        a.claims.length
          ? a.claims
              .map((c) => `<p>${clean(c.text)} ${cite(a.evidence[c.ref - 1], c.quote)}</p>`)
              .join("")
          : "<p>I couldn’t find enough evidence. Try a specific term or select another source.</p>"
      }
      ${
        a.evidence.length
          ? `<details><summary>View matching passages (${a.evidence.length})</summary>
         ${a.evidence.map((s) => `<div>${cite(s)} <b>${clean(s.title)}</b><p>${clean(s.text)}</p></div>`).join("")}</details>`
          : ""
      }
    </div></section>`;
}
async function ask(question) {
  if (!question.trim()) return;
  $("#question").value = question;
  const btn = $("#askForm .primary");
  btn.disabled = true;
  btn.textContent = "Searching…";
  try {
    const result = await request("ask", { question, ...S.settings });
    S.thread.push(result);
    S.data.history.unshift(result);
    await render();
    $(".dock").scrollIntoView({ block: "end" });
    $("#question").focus({ preventScroll: true });
  } finally {
    btn.disabled = false;
    btn.textContent = "Ask";
  }
}
function pageHeading(label, desc) {
  return `<div class="pageheading"><h1>${label}</h1><p>${desc}</p></div>`;
}
async function guideScreen() {
  S.guide = await request("guide", { limit: S.limit });
  return (
    pageHeading("Study guide", "Key sentences from the selected sources, with page references.") +
    `<div class="row controls"><div class="segmented">${[5, 8, 16].map((n, i) => button("length", ["Brief", "Standard", "Detailed"][i], "", S.limit === n ? "on" : "", `data-n="${n}"`)).join("")}</div>
    ${button("export", "Export notes", "download", "btn", S.guide.length ? "" : "disabled")}</div>
    ${
      S.guide.length
        ? S.guide
            .map(
              (s, i) => `<article class="point">
    <div class="number">${String(i + 1).padStart(2, "0")}</div>
    <div><div class="row"><b>${clean(s.title || s.name)}</b>${cite(s, s.text)}</div><p>${clean(s.text)}</p></div></article>`,
            )
            .join("")
        : "<p>Add notes with longer sentences to create a study guide.</p>"
    }`
  );
}
function practiceScreen() {
  if (S.round) return questionScreen();
  const due = S.data.stats.due;
  return (
    pageHeading("Practice", "Pick a format. Missed concepts come back for another review.") +
    `<div class="panel">
    ${S.focus ? `<div class="row highlight">Focus on ${clean(S.focus[1])}${small("unfocus", "Remove focus", "close")}</div>` : ""}
    <div class="row"><h2>Session length</h2><div class="segmented">${[5, 10, 15].map((n) => button("count", n, "", n === (S.count || 5) ? "on" : "", `data-n="${n}"`)).join("")}</div></div>
    <p class="hint">Short documents may have fewer questions.</p>
    <div class="practicegrid">
      <button class="choice peach" data-act="begin" data-key="quiz">${icon("quiz", 32)}<h2>Practice quiz</h2><p>Complete a sentence from your notes and get instant feedback.</p><b>Start quiz ${icon("right", 17)}</b></button>
      <button class="choice lilac" data-act="begin" data-key="flash">${icon("cards", 32)}<h2>Flashcards</h2><p>Recall a term, reveal the answer and rate your memory.</p><b>Study cards ${icon("right", 17)}</b></button>
    </div>
    <div class="row border"><div><b>Scheduled review</b><p class="hint">${due ? plural(due, "card") + " due" : "You’re all caught up."}</p></div>${button("due", "Review due cards", "clock", "btn", due ? "" : "disabled")}</div></div>`
  );
}
async function begin(mode, due = false) {
  const questions = await request("practice", {
    mode,
    limit: S.count || 5,
    focus: due ? null : S.focus,
    due,
  });
  if (!questions.length) {
    toast("No questions available. Try a longer source or a different topic.");
    return;
  }
  S.tab = "quiz";
  S.round = { mode, questions, index: 0, records: [], started: Date.now() };
  await render();
  window.scrollTo({ top: 0 });
}
function questionScreen() {
  const r = S.round,
    q = r.questions[r.index],
    n = r.questions.length,
    flash = r.mode === "flash",
    ans = r.solution;
  if (!q) {
    const correct = r.records.filter((x) => x.correct).length;
    return `<div class="panel"><div class="eyebrow">Session complete</div><h1>${correct} / ${n}</h1>
      <p>${flash ? "Cards marked as remembered" : "Correct answers"} · Progress saved</p>
      ${r.records.map((x) => `<div class="row result"><b>${icon(x.correct ? "check" : "close", 17)} ${clean(x.answer)}</b>${cite(x, x.text)}</div>`).join("")}
      <div class="row border">${button("end", "Practise again", "history")}${button("nav", "See progress", "progress", "primary", 'data-key="progress"')}</div></div>`;
  }
  const graded = ans?.correct !== undefined;
  const options = q.options
    .map(
      (v, i) =>
        `<button class="option ${graded ? (ans.answer === v ? "correct" : r.given === v ? "wrong" : "") : ""}" data-act="choose" data-i="${i}" ${graded ? "disabled" : ""}><span>${"ABCD"[i]}</span>${clean(v)}</button>`,
    )
    .join("");
  return `<div class="panel"><div class="row"><div class="eyebrow">${flash ? "Flashcard" : "Question"} ${r.index + 1} of ${n}</div>${button("end", "End session", "", "btn")}</div>
    <progress value="${r.index + (graded ? 1 : 0)}" max="${n}"></progress>
    <h2 class="question">${clean(q.prompt)}</h2>
    ${flash ? "" : options || (!graded ? '<form id="typed"><input id="typedAnswer" maxlength="500" placeholder="Missing term" aria-label="Missing term" required><button class="primary">Check</button></form>' : "")}
    ${ans ? `<div class="feedback ${graded && !ans.correct ? "retry" : ""}"><b>${graded ? (ans.correct ? (flash ? "Remembered" : "Correct") : "Review again") : "Answer"} · ${clean(ans.answer)}</b><p>${clean(ans.text)} ${cite(ans, ans.text)}</p></div>` : ""}
    ${
      flash && !ans
        ? button("reveal", "Reveal answer", "eye", "primary")
        : flash && !graded
          ? `<div class="row">${button("again", "Study again", "history")}${button("knew", "Got it", "check", "primary")}</div>`
          : graded
            ? button("next", r.index + 1 === n ? "View results" : "Continue", "right", "primary")
            : ""
    }
  </div>`;
}
async function grade(answer = "", rating = null) {
  const r = S.round,
    q = r.questions[r.index];
  if (r.solution?.correct !== undefined) return;
  const seconds = Math.min(600, Math.max(0, (Date.now() - r.started) / 1000));
  r.solution = await request("grade", { token: q.token, answer, rating, seconds });
  r.given = answer;
  if (r.solution.correct !== undefined) r.records.push(r.solution);
  await render();
}
function progressScreen() {
  const a = S.data.stats;
  const days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() - 6 + i);
    return {
      label: d.toLocaleDateString("en", { weekday: "short" }),
      value: a.activity.filter((s) => new Date(s * 1000).toDateString() === d.toDateString()).length,
    };
  });
  const max = Math.max(...days.map((d) => d.value), 1);
  return (
    pageHeading("Progress", "Review your activity across the selected sources.") +
    `
    <section class="metrics">${[
      [a.quiz ? Math.round((100 * a.right) / a.quiz) + "%" : "—", "Quiz accuracy"],
      [a.quiz, "Quiz answers"],
      [a.cards, "Card reviews"],
      [a.due, "Due now"],
    ]
      .map(([n, t]) => `<div><strong>${n}</strong>${t}</div>`)
      .join("")}</section>
    <section class="panel"><h2>Last seven days</h2><p class="hint">Quiz answers and flashcard ratings</p>
    <div class="chart">${days.map((d) => `<div><b>${d.value}</b><i style="height:${Math.max(2, (86 * d.value) / max)}px"></i>${d.label}</div>`).join("")}</div></section>
    <section class="panel"><div class="row"><h2>Review priorities</h2>${button("nav", "Practice", "right", "primary", 'data-key="quiz"')}</div>
    <p class="hint">${a.model ? "Personal model active for practice selection." : "Practice uses your review schedule. The personal model needs 24 responses with at least four of each outcome."}</p>
    ${a.topics.length ? '<p class="hint">Weakest topics first. Scores include cards marked as remembered.</p>' : "<p>Complete a quiz or rate flashcards to see your topics here.</p>"}
    ${a.topics
      .map(
        (
          t,
          i,
        ) => `<div class="topic"><div><b>${clean(t.title)}</b><small>${clean(title(t.doc))}</small></div>
      <span>${t.right} / ${t.count}</span>
      <progress max="${t.count}" value="${t.right}"></progress>
      ${button("focus", "Review", "", "btn", `data-i="${i}"`)}</div>`,
      )
      .join("")}</section>`
  );
}
function exportGuide() {
  const md =
    "# Study guide\n\n" +
    S.guide
      .map(
        (s) =>
          `## ${s.title || s.name}\n\n${s.text}\n\nSource — ${s.name}, ${locationLabel(s.name, s.page)}`,
      )
      .join("\n\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([md], { type: "text/markdown" }));
  a.download = "Study-guide.md";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
async function action(b) {
  const { act, key, id, n, quote } = b.dataset,
    i = Number(b.dataset.i);
  switch (act) {
    case "nav":
      return navigate(key);
    case "menu":
      menu(!$("#sidebar").classList.contains("show"));
      break;
    case "add":
      fileDialog();
      break;
    case "sample": {
      const d = await request("sample", {});
      closeDialog();
      return load([d.id]);
    }
    case "read":
      menu(false);
      return readPage(id, n, quote);
    case "remove":
      dialog(
        "Remove source?",
        `<p>Remove <b>${clean(title(id))}</b>, its extracted text, linked questions and practice results from StudyMate?</p><div class="row border">${button("close", "Cancel")}${button("delete", "Remove", "trash", "danger", `data-id="${id}"`)}</div>`,
      );
      break;
    case "delete":
      await request("sources/" + id, null, "DELETE");
      closeDialog();
      return load(S.ids.filter((x) => x !== id));
    case "settings":
      return settings();
    case "saveSettings":
      S.settings = { semantic: $("#semantic").checked, generate: $("#generate").checked };
      localStorage.studySettings = JSON.stringify(S.settings);
      closeDialog();
      topbar();
      toast("Settings saved.");
      break;
    case "scope":
      dialog(
        "Choose sources",
        `<p>Changing sources starts a new question session.</p>` +
          S.docs
            .map(
              (d) =>
                `<label class="check"><input type="checkbox" name="pick" value="${d.id}" ${S.ids.includes(d.id) ? "checked" : ""}> ${clean(d.name)}</label>`,
            )
            .join("") +
          `<div class="row border">${button("add", "Add sources", "plus")}${button("apply", "Apply", "check", "primary")}</div>`,
      );
      break;
    case "apply": {
      const picks = [...document.querySelectorAll("input[name=pick]:checked")].map((x) => x.value);
      if (!picks.length) throw Error("Select at least one source.");
      S.ids = picks;
      closeDialog();
      return newScope();
    }
    case "selectAll":
      S.ids = S.docs.map((d) => d.id);
      return newScope();
    case "close":
      closeDialog();
      break;
    case "prompt":
      return ask(S.data.prompts[i]);
    case "tool":
      if (key === "book") return navigate("book");
      S.focus = null;
      return begin(key);
    case "new":
      S.thread = [];
      return render();
    case "history":
      history();
      break;
    case "clear":
      dialog(
        "Clear question history?",
        `<p>Remove all saved questions for this selection of sources?</p><div class="row">${button("close", "Cancel")}${button("confirmedClear", "Clear history", "trash", "danger")}</div>`,
      );
      break;
    case "confirmedClear":
      await request("clear", {});
      S.data.history = [];
      S.thread = [];
      closeDialog();
      return render();
    case "reopen":
      S.thread = [S.data.history[i]];
      return navigate("ask");
    case "copy": {
      const q = S.thread[i],
        r = q.response;
      const parts = r.claims.map((c) => {
        const s = r.evidence[c.ref - 1];
        return c.text + " (" + s.name + ", " + locationLabel(s.name, s.page) + ")";
      });
      await navigator.clipboard.writeText([q.question, ...parts].join("\n"));
      toast("Copied with references.");
      break;
    }
    case "length":
      S.limit = Number(n);
      return render();
    case "export":
      return exportGuide();
    case "count":
      S.count = Number(n);
      return render();
    case "focus": {
      const t = S.data.stats.topics[i];
      S.focus = [t.doc, t.title];
      S.round = null;
      return navigate("quiz");
    }
    case "unfocus":
      S.focus = null;
      return render();
    case "begin":
      return begin(key);
    case "due":
      return begin("flash", true);
    case "end":
      S.round = null;
      await sync();
      return render();
    case "choose":
      return grade(S.round.questions[S.round.index].options[i]);
    case "reveal":
      return grade();
    case "again":
      return grade("", false);
    case "knew":
      return grade("", true);
    case "next":
      S.round.index++;
      S.round.started = Date.now();
      S.round.solution = null;
      S.round.given = null;
      await render();
      window.scrollTo({ top: 0 });
      break;
  }
}
async function run(task) {
  if (S.busy) return;
  S.busy = true;
  const t = setTimeout(() => document.body.classList.add("busy"), 180);
  try {
    await task();
  } catch (e) {
    if ($("#modal").open) {
      $("#modal .error")?.remove();
      const error = document.createElement("p");
      error.className = "error";
      error.textContent = e.message;
      $("#modal").append(error);
    } else toast(e.message);
    console.error(e);
  } finally {
    clearTimeout(t);
    document.body.classList.remove("busy");
    S.busy = false;
  }
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]");
  if (b) {
    e.preventDefault();
    run(() => action(b));
  }
});
document.addEventListener("change", (e) => {
  if (!e.target.matches(".file-row input")) return;
  if (S.busy) {
    e.target.checked = !e.target.checked;
    return;
  }
  S.ids = [...document.querySelectorAll(".file-row input:checked")].map((x) => x.dataset.id);
  run(newScope);
});
document.addEventListener("submit", (e) => {
  e.preventDefault();
  if (e.target.id === "askForm") run(() => ask($("#question").value));
  if (e.target.id === "typed") run(() => grade($("#typedAnswer").value));
});
document.addEventListener("keydown", (e) => {
  if (e.target.id === "question" && e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("#askForm").requestSubmit();
  }
  if (e.key === "Escape") menu(false);
});
run(() => load());
