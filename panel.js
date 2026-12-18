"use strict";
const $ = (id) => document.getElementById(id);
const paths = {
  refresh: "M20 11a8 8 0 1 0-2 6M20 4v7h-7",
  chat: "M3 4h18v13H9l-6 4zM7 9h10M7 13h6",
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2",
  pin: "M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  down: "M6 9l6 6 6-6",
  search: "M16 16l5 5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0",
  mail: "M3 5h18v14H3z M3 6l9 7 9-7",
  user: "M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2",
  file: "M5 2h10l4 4v16H5zM14 2v5h5M9 12h6M9 16h6",
  spark: "M10 4Q10 13 2 13Q10 13 10 22Q10 13 18 13Q10 13 10 4ZM19 2v6M16 5h6",
  sliders: "M3 7h4m4 0h10M3 17h10m4 0h4M7 4h4v6H7zM13 14h4v6h-4z",
  send: "M2 10 22 2 14 22 10 14Z M10 14 22 2",
  play: "M7 4 20 12 7 20Z",
  save: "M4 12l5 5L20 6",
  expand: "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 4 3l-1 1v1M12 17v.1",
  moon: "M21 14A9 9 0 0 1 10 3a9 9 0 1 0 11 11Z",
};
function icon(e, k) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "icon");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.innerHTML =
    '<path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="' +
    paths[k] +
    '"/>';
  e.prepend(svg);
}
function el(p, t, v = "", cls = "") {
  const e = document.createElement(t);
  e.textContent = v;
  e.className = cls;
  p.append(e);
  return e;
}
function button(p, t, fn) {
  const b = el(p, "button", t);
  b.onclick = fn;
  return b;
}
function grid(p) {
  return el(p, "div", "", "grid");
}
function card(t, k) {
  const c = el($("form"), "article");
  icon(el(c, "h2", t), k);
  return c;
}
function details(p, title) {
  const d = el(p, "details");
  el(d, "summary", title);
  return d;
}
let lastEvent,
  firstStatus = true;
const stack = el(document.body, "div", "", "toasts");
stack.setAttribute("aria-live", "polite");
stack.setAttribute("aria-relevant", "additions");
if (stack.showPopover) stack.setAttribute("popover", "manual");
const pendingToasts = [];
function toast(text, kind = "info", owner = "") {
  pendingToasts.push({ text, kind, owner });
  showNext();
}
function showNext() {
  if (!pendingToasts.length || stack.children.length >= 3) return;
  const { text, kind, owner } = pendingToasts.shift();
  const card = el(stack, "div", "", "toast " + kind);
  const badge = el(card, "span", "", "toastIcon");
  if (kind === "error" || kind === "warning") badge.textContent = "!";
  else icon(badge, kind === "success" ? "save" : "clock");
  const body = el(card, "div");
  el(body, "b", text);
  if (owner)
    el(
      body,
      "small",
      data?.catalog?.[owner] ? profileName(data.catalog[owner]) : owner,
    );
  const close = button(card, "×", dismiss);
  close.setAttribute("aria-label", "Закрыть уведомление");
  let timer;
  function dismiss() {
    clearTimeout(timer);
    card.remove();
    showNext();
    if (!stack.children.length && stack.hidePopover) stack.hidePopover();
  }
  function resume() {
    clearTimeout(timer);
    timer = setTimeout(dismiss, kind === "error" ? 9000 : 4500);
  }
  card.onmouseenter = card.onfocusin = () => clearTimeout(timer);
  card.onmouseleave = card.onfocusout = resume;
  if (
    stack.showPopover &&
    !stack.matches(":popover-open") &&
    document.visibilityState !== "prerender"
  )
    stack.showPopover();
  resume();
}
function displayEvents(events) {
  const start = events.findIndex((e) => e.id === lastEvent);
  if (!firstStatus)
    for (const event of events.slice(start + 1))
      toast(event.text, event.kind, event.owner);
  firstStatus = false;
  if (events.length) lastEvent = events.at(-1).id;
}

function notify(text = "") {
  $("alert").hidden = !text;
  $("alert").textContent = text;
  if (text) toast(text, "error");
}
let data,
  profile = "",
  tab = 0,
  busy = false,
  running = false,
  offline = false,
  handledResumes,
  question,
  afterConfirm;
const token = document.querySelector("[name=panel-token]").content;
async function api(path, body = {}) {
  const res = await fetch("/" + path, {
    method: "POST",
    headers: { "X-Panel": token, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const val = await res.json();
  if (!res.ok) throw Error(val.error || "Ошибка сервера");
  return val;
}
function modal(title, text, action = "", fn) {
  closeList();
  $("modalTitle").textContent = title;
  $("description").textContent = text;
  $("accept").disabled = false;
  $("accept").hidden = !action;
  $("accept").textContent = action;
  $("cancel").textContent = action ? "Отмена" : "Понятно";
  afterConfirm = fn;
  $("modal").showModal();
}
$("cancel").onclick = () => $("modal").close();
$("accept").onclick = () => {
  $("modal").close();
  afterConfirm();
};
const desktop = document.documentElement.dataset.desktop === "1";
let dirtyUpdate = Promise.resolve();
function setDirty(dirty) {
  if (window.hasChanges === dirty) return;
  window.hasChanges = dirty;
  if (desktop) {
    dirtyUpdate = dirtyUpdate
      .then(() => api("dirty", { dirty }))
      .catch(() =>
        notify(
          "Не удалось обновить состояние правок. Сохраните изменения перед выходом.",
        ),
      );
  }
}
function mark() {
  setDirty(true);
  $("note").textContent = "Есть изменения";
  summary();
}
function bind(i, obj, k, type) {
  i.autocomplete = "off";
  if (type === "checkbox") i.checked = String(obj[k]) === "true";
  else i.value = obj[k] ?? "";
  i.oninput = () => {
    obj[k] =
      type === "checkbox"
        ? obj === data.settings
          ? String(i.checked)
          : i.checked
        : type === "number" && obj !== data.settings && i.value !== ""
          ? Number(i.value)
          : i.value;
    mark();
  };
  return i;
}
function field(p, obj, k, t, type = "text", hint = "") {
  const l = el(p, "label");
  const text = el(l, "span", t);
  const i = el(l, type === "area" ? "textarea" : "input");
  if (type !== "area") i.type = type;
  if (type === "checkbox") {
    l.className = "switch";
    if (hint) el(text, "small", hint);
  } else i.placeholder = hint;
  return bind(i, obj, k, type);
}
let closeList = () => {};
function choice(parent, key, title, choices, placeholder) {
  const s = data.settings,
    items = [...choices, ["custom", "Указать вручную…"]];
  const group = el(parent, "div", "", "choice");
  const label = el(group, "span", title);
  label.id = key + "-label";
  const trigger = button(group, "", () => (list.hidden ? open() : close()));
  trigger.className = "picker";
  trigger.setAttribute("role", "combobox");
  trigger.setAttribute("aria-expanded", "false");
  trigger.setAttribute("aria-labelledby", label.id);
  trigger.setAttribute("aria-controls", key + "-list");
  icon(
    trigger,
    key.startsWith("CHAT_")
      ? "clock"
      : key === "SEARCH_AREA"
        ? "pin"
        : "search",
  );
  const value = el(trigger, "span");
  icon(el(trigger, "span", "", "chevron"), "down");
  const list = el(group, "div", "", "options");
  list.id = key + "-list";
  list.hidden = true;
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-labelledby", label.id);
  const custom = bind(el(group, "input"), s, key, "text");
  custom.placeholder = placeholder;
  custom.setAttribute("aria-label", placeholder);
  let selected = choices.findIndex(([v]) => v === s[key]);
  if (selected < 0) selected = items.length - 1;
  let cursor = selected,
    prefix = "",
    last = 0;
  const rows = items.map(([v, t], i) => {
    const row = el(list, "div", t, "option");
    row.id = key + "-" + i;
    row.setAttribute("role", "option");
    if (v === "custom") row.classList.add("manual");
    icon(el(row, "span", "", "check"), "save");
    row.onpointermove = () => highlight(i, false);
    row.onmousedown = (e) => e.preventDefault();
    row.onclick = () => choose(i);
    return row;
  });
  function render() {
    value.textContent = items[selected][1];
    custom.hidden = items[selected][0] !== "custom";
    rows.forEach((r, i) =>
      r.setAttribute("aria-selected", String(i === selected)),
    );
  }
  function highlight(i, scroll = true) {
    cursor = (i + items.length) % items.length;
    rows.forEach((row, j) => row.classList.toggle("pointed", cursor === j));
    trigger.setAttribute("aria-activedescendant", rows[cursor].id);
    if (scroll) rows[cursor].scrollIntoView({ block: "nearest" });
  }
  function place() {
    const rect = trigger.getBoundingClientRect();
    const above =
      innerHeight - rect.bottom < 290 && rect.top > innerHeight - rect.bottom;
    const width = Math.min(innerWidth - 24, Math.max(rect.width, 207));
    Object.assign(list.style, {
      width: width + "px",
      left: Math.min(rect.left, innerWidth - width - 12) + "px",
      top: above ? "auto" : rect.bottom + 6 + "px",
      bottom: above ? innerHeight - rect.top + 6 + "px" : "auto",
      maxHeight:
        Math.max(
          80,
          Math.min(340, (above ? rect.top : innerHeight - rect.bottom) - 18),
        ) + "px",
    });
  }
  function outside(e) {
    if (!group.contains(e.target)) close();
  }
  function close() {
    list.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
    trigger.removeAttribute("aria-activedescendant");
    document.removeEventListener("pointerdown", outside);
    document.removeEventListener("focusin", outside);
    window.removeEventListener("resize", place);
    window.removeEventListener("scroll", place);
    closeList = () => {};
  }
  function open() {
    closeList();
    closeList = close;
    trigger.focus({ preventScroll: true });
    list.hidden = false;
    trigger.setAttribute("aria-expanded", "true");
    place();
    highlight(selected);
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place);
  }
  function choose(i) {
    selected = i;
    close();
    render();
    if (custom.hidden) {
      custom.value = items[i][0];
      custom.oninput();
      trigger.focus();
    } else {
      custom.focus();
      custom.select();
    }
  }
  trigger.onkeydown = (e) => {
    if (e.key === "Tab") {
      close();
      return;
    }
    if (e.key === "Escape") {
      close();
      e.preventDefault();
      return;
    }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      list.hidden ? open() : choose(cursor);
      return;
    }
    if (
      !["ArrowUp", "ArrowDown", "Home", "End"].includes(e.key) &&
      e.key.length !== 1
    )
      return;
    e.preventDefault();
    if (list.hidden) open();
    if (e.key === "Home") highlight(0);
    else if (e.key === "End") highlight(items.length - 1);
    else if (e.key.startsWith("Arrow"))
      highlight(cursor + (e.key === "ArrowUp" ? -1 : 1));
    else {
      prefix = (Date.now() - last < 750 ? prefix : "") + e.key.toLowerCase();
      last = Date.now();
      const i = items.findIndex(([, t]) => t.toLowerCase().startsWith(prefix));
      if (i >= 0) highlight(i);
    }
  };
  render();
}
function counter(parent, s, k, title) {
  const wrap = el(parent, "div", "", "counter");
  const label = el(wrap, "label", title);
  label.htmlFor = k;
  const box = el(wrap, "div", "", "stepper");
  const input = el(box, "input");
  input.id = k;
  input.type = "number";
  input.min = k === "APPLY_INTERVAL" ? 0 : 1;
  input.max = ["PER_PAGE", "CHAT_LIMIT"].includes(k) ? 100 : 999999;
  bind(input, s, k, "number");
  for (const [delta, desc] of [
    [-1, "Уменьшить"],
    [1, "Увеличить"],
  ]) {
    const b = button(box, delta < 0 ? "−" : "+", () => {
      input.stepUp(delta);
      input.oninput();
    });
    b.setAttribute("aria-label", desc + " · " + title);
  }
}
const tabs = [
  ["Поиск", "search"],
  ["Письмо", "mail"],
  ["Контекст", "file"],
  ["ИИ и ключи", "spark"],
  ["Аккаунт", "user"],
  ["Чаты", "chat"],
  ["Резюме", "file"],
];
const regions = [
  ["", "Все регионы"],
  ["113", "Россия"],
  ["16", "Беларусь"],
  ["1002", "Минск"],
  ["1", "Москва"],
  ["2", "Санкт-Петербург"],
];
const RESUMES = 6;
function profileName(settings, name = settings.hhName) {
  const label = settings.PROFILE_LABEL?.trim();
  return (
    ((!label || label === "Мой профиль" || label === settings.ACCOUNT) &&
      name) ||
    label ||
    settings.ACCOUNT
  );
}
function currentName() {
  return profileName(data.settings, data.applicant?.name);
}
function profileField(host) {
  const s = data.settings;
  const input = field(host, s, "PROFILE_LABEL", "Название профиля");
  const name = data.applicant?.name;
  if (!name) return;
  if (currentName() === name && s.PROFILE_LABEL !== name) input.value = name;
  const hint = el(host, "div", "", "nickname");
  el(hint, "small", "Имя на площадке · " + name);
  const reset = button(hint, "Использовать имя", () => {
    s.PROFILE_LABEL = "Мой профиль";
    input.value = name;
    reset.hidden = true;
    mark();
  });
  reset.className = "link";
  reset.hidden = currentName() === name;
  input.addEventListener("input", () => {
    reset.hidden = currentName() === name;
  });
}
function rememberResumes() {
  const items = data.applicant?.items || [];
  resumeNames = new Map(
    items.filter((x) => x.status === "published").map((x) => [x.id, x.title]),
  );
  selectedTitle = resumeNames.get(data.settings.RESUME_ID) || "";
}
function chooseForSearch(resume) {
  const s = data.settings;
  editingId = data.contexts[resume.id] ? resume.id : "";
  s.RESUME_ID = resume.id;
  selectedTitle = resume.title;
  if (!s.SEARCH_QUERY.trim())
    s.SEARCH_QUERY = resume.title.replace(/[\r\n]+/g, " ");
  if (tab === -1) quickStep(1);
  else go(0);
  mark();
}
let syncError = "";
async function syncAccount() {
  if (!data || busy || running || offline) return;
  const owner = profile;
  busy = true;
  syncError = "";
  summary();
  try {
    await api("sync-account", { name: owner });
    await poll();
  } catch (e) {
    if (profile === owner) notify(e.message);
  } finally {
    busy = false;
    summary();
  }
}
function resumeTab() {
  const s = data.settings,
    a = data.applicant || {},
    items = a.items;
  const p = card("Мои резюме", "file");
  const head = el(p, "div", "", "resumeHeader");
  const info = el(head, "div");
  el(info, "b", a.name || currentName());
  const format = (value) =>
    new Date(value).toLocaleString("ru-RU", {
      day: "numeric",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  el(
    info,
    "small",
    a.updated ? "Обновлено " + format(a.updated) : "Список ещё не загружен",
  );
  const refresh = button(head, data.token ? "Обновить" : "Войти", () =>
    data.token ? syncAccount() : loginDialog(false),
  );
  refresh.id = "syncResumes";
  icon(refresh, data.token ? "refresh" : "user");
  const progress = el(p, "small", "Обновляем имя и список резюме…");
  progress.id = "resumeProgress";
  progress.hidden = true;
  progress.setAttribute("role", "status");
  if (syncError) el(p, "p", syncError, "info");
  if (!items) {
    el(
      p,
      "p",
      data.token
        ? "Загрузите резюме из аккаунта. Изменения в настройках сохранять не нужно."
        : "Войдите в аккаунт соискателя, чтобы загрузить резюме.",
    );
    return;
  }
  const published = items.filter((x) => x.status === "published");
  if (s.RESUME_ID && !published.some((x) => x.id === s.RESUME_ID))
    el(
      p,
      "p",
      "Выбранное для поиска резюме не найдено среди опубликованных. Выберите другое перед запуском.",
      "info",
    );
  if (!items.length) {
    el(
      p,
      "p",
      "В этом аккаунте пока нет резюме. Создайте резюме на площадке и обновите список.",
    );
    return;
  }
  const counts = el(p, "div", "", "resumeCounts");
  el(counts, "span", "Всего " + items.length);
  el(counts, "span", "Опубликовано " + published.length);
  el(
    counts,
    "span",
    s.RESUME_ID
      ? "Для откликов · " + (resumeNames.get(s.RESUME_ID) || "не найдено")
      : "Для откликов · все опубликованные",
  );
  const input = el(p, "input");
  input.type = "search";
  input.placeholder = "Найти по названию или городу";
  input.setAttribute("aria-label", input.placeholder);
  input.hidden = items.length < 4;
  const list = el(p, "div", "", "resumeCards");
  function render() {
    list.replaceChildren();
    const q = input.value.trim().toLocaleLowerCase();
    for (const x of items) {
      if (!(x.title + " " + x.area).toLocaleLowerCase().includes(q)) continue;
      const live = x.status === "published",
        active = s.RESUME_ID === x.id;
      const row = el(
        list,
        "section",
        "",
        "resumeCard" + (live && active ? " selected" : ""),
      );
      const top = el(row, "div", "", "resumeHeader");
      el(top, "b", x.title);
      el(
        top,
        "span",
        live ? "Опубликовано" : x.statusName || "Не опубликовано",
        live ? "published" : "unpublished",
      );
      el(
        row,
        "small",
        [
          x.area,
          x.updated && !Number.isNaN(Date.parse(x.updated))
            ? "Обновлено " + format(x.updated)
            : "",
          "…" + x.id.slice(-6),
        ]
          .filter(Boolean)
          .join(" · "),
      );
      if (!live) {
        el(row, "small", "Для откликов требуется публикация на площадке.");
        continue;
      }
      const actions = el(row, "div", "", "row");
      const choose = button(
        actions,
        active ? "Выбрано · к поиску" : "Выбрать для откликов",
        () => (active ? go(0) : chooseForSearch(x)),
      );
      if (active) icon(choose, "save");
      const mode = data.contexts[x.id]?.mode || "inherit";
      button(
        actions,
        "Контекст · " + contextModes.find(([, value]) => value === mode)[0],
        () => {
          editingId = x.id;
          go(2);
        },
      );
    }
    if (!list.children.length)
      el(list, "p", "Ничего не найдено. Попробуйте другое название.");
  }
  input.oninput = render;
  render();
}

function go(j) {
  tab = j;
  draw();
  if (j === RESUMES && data.token && !data.applicant?.items && !syncError)
    syncAccount();
  window.scrollTo(0, 0);
}
function sidebar() {
  const list = $("profiles");
  list.replaceChildren();
  $("count").textContent = data.profiles.length;
  for (const n of data.profiles) {
    const m = data.catalog[n],
      b = button(list, "", () => change(n));
    const display = profileName(m);
    b.title = display + " · " + m.ACCOUNT;
    const initials = display
      .split(/\s+/)
      .slice(0, 2)
      .map((x) => x[0])
      .join("")
      .toUpperCase();
    el(b, "span", initials || "•", "avatar");
    const label = el(b, "span", "", "profileName");
    el(label, "b", display);
    el(label, "small", m.hhName && display !== m.hhName ? m.hhName : m.ACCOUNT);
    if (n === profile) b.className = "active";
  }
}
let step = 0,
  handledSetup,
  selectedTitle = "",
  savedEndpoint = "",
  draftRun;
function quickStep(i) {
  step = i;
  go(-1);
}
function segments(p, items, current, choose) {
  const row = el(p, "div", "", "segments");
  for (const [label, v] of items) {
    const b = button(row, label, () => choose(v));
    b.setAttribute("aria-pressed", String(v === current));
  }
  return row;
}
function sitePicker(p, g) {
  const sites = [
    ["hh.ru", "https://hh.ru"],
    ["rabota.by", "https://rabota.by"],
    ["hh.kz", "https://hh.kz"],
    ["Другой", ""],
  ];
  const url = (g.base_url || "https://hh.ru").replace(/\/+$/, "");
  const row = segments(
    p,
    sites,
    sites.some(([, v]) => v === url) ? url : "",
    (v) => {
      for (const [i, b] of Array.from(row.children).entries())
        b.setAttribute("aria-pressed", String(sites[i][1] === v));
      input.parentElement.hidden = !!v;
      if (v) {
        input.value = v;
        input.oninput();
      } else {
        input.focus();
        input.select();
      }
    },
  );
  const input = field(p, g, "base_url", "Адрес сайта", "url", "https://hh.ru");
  input.parentElement.hidden = sites.some(([, v]) => v === url);
}
function normalized(url) {
  return (url || "")
    .trim()
    .replace(/\/+$/, "")
    .replace(/\/(chat\/completions|models)$/, "")
    .replace(/\/+$/, "");
}
function providerFields(p) {
  const a = (data.config.openai.default ??= {});
  const entries = [...Object.entries(data.providers), ["Другой", ""]];
  const row = segments(p, entries, normalized(a.base_url), (v) => {
    if (!v) {
      url.focus();
      url.select();
      return;
    }
    if (normalized(url.value) !== v) {
      model.value = "";
      model.oninput();
      url.value = v;
      url.dispatchEvent(new Event("input"));
    }
    if (v === data.providers.Ollama) models.focus();
    else key.focus();
  });
  const url = field(p, a, "base_url", "Адрес API", "url", "https://…/v1");
  const key = field(p, data.changes, "default", "API-ключ", "password");
  const info = el(p, "small");
  const model = field(
    p,
    a,
    "model",
    "Модель",
    "text",
    "Загрузите список или введите ID",
  );
  const controls = el(p, "div", "", "row");
  const models = button(controls, "Загрузить модели", async () => {
    const name = profile,
      base = normalized(url.value),
      entered = data.changes.default;
    const unchanged = () =>
      name === profile &&
      url.isConnected &&
      base === normalized(url.value) &&
      entered === data.changes.default;
    models.disabled = true;
    feedback.textContent = "Запрашиваем список…";
    try {
      const { ticket } = await api("models", {
        name,
        url: base,
        key: entered,
        revision: data.revision,
      });
      for (let i = 0; i < 55; i++) {
        await new Promise((resolve) => setTimeout(resolve, 300));
        if (!unchanged()) return;
        const result = await api("models-result", { ticket });
        if (result.wait) continue;
        if (!unchanged()) return;
        if (result.error) throw Error(result.error);
        if ($("modal").open)
          throw Error("Закройте диалог и повторите загрузку моделей.");
        feedback.textContent = "Получено моделей: " + result.models.length;
        modal(
          "Выберите модель",
          "Для писем и чатов нужна модель с поддержкой Chat Completions.",
        );
        const filter = el($("description"), "input");
        filter.placeholder = "Поиск по названию";
        filter.type = "search";
        const list = el($("description"), "div", "", "modelList");
        function render() {
          list.replaceChildren();
          const matches = result.models.filter((v) =>
            v.toLowerCase().includes(filter.value.toLowerCase()),
          );
          for (const id of matches.slice(0, 100)) {
            const b = button(list, id, () => {
              model.value = id;
              model.oninput();
              $("modal").close();
              model.focus();
            });
            if (id === model.value) b.className = "chosen";
          }
          if (!matches.length) el(list, "p", "Ничего не найдено");
          if (matches.length > 100)
            el(list, "small", "Показаны первые 100. Уточните запрос.");
        }
        filter.oninput = render;
        render();
        filter.focus();
        return;
      }
      throw Error("Нет ответа. Введите ID модели вручную.");
    } catch (e) {
      if (unchanged()) feedback.textContent = e.message;
    } finally {
      models.disabled = false;
    }
  });
  const remove = button(controls, "Удалить ключ", () =>
    modal(
      "Удалить общий ключ?",
      "Изменение применяется при сохранении.",
      "Удалить",
      () => {
        data.changes.default = null;
        key.value = "";
        refresh();
        mark();
      },
    ),
  );
  const feedback = el(p, "small", "", "feedback");
  feedback.setAttribute("role", "status");
  let prior = normalized(a.base_url);
  function refresh() {
    const target = normalized(url.value);
    const stored = data.keys.default && data.changes.default !== null;
    const changed = target !== savedEndpoint;
    key.placeholder =
      stored && !changed
        ? "Ключ уже сохранён"
        : target === data.providers.Ollama
          ? "Обычно не нужен"
          : "Вставьте только ключ";
    remove.hidden = !stored;
    info.textContent =
      stored && changed && !key.value
        ? "Другой адрес. Введите новый ключ или удалите прежний."
        : data.changes.default === null
          ? "Ключ будет удалён при сохранении."
          : "«Загрузить модели» отправит запрос только на указанный адрес API. Контекст не передаётся.";
    feedback.textContent = "";
    for (const [i, b] of Array.from(row.children).entries()) {
      const value = entries[i][1];
      b.setAttribute(
        "aria-pressed",
        String(
          value
            ? target === value
            : !entries.some(([, v]) => v && v === target),
        ),
      );
    }
  }
  url.addEventListener("input", () => {
    const target = normalized(url.value);
    if (target !== prior && key.value) {
      key.value = "";
      key.oninput();
    }
    prior = target;
    refresh();
  });
  url.onblur = () => {
    if (url.value !== normalized(url.value)) {
      url.value = normalized(url.value);
      url.oninput();
    }
  };
  key.addEventListener("input", refresh);
  refresh();
}
let editingId = "",
  resumeNames = new Map(),
  draftTarget = null;
const contextModes = [
  ["Общий", "inherit"],
  ["Общий + свой", "append"],
  ["Только свой", "replace"],
  ["Без контекста", "off"],
];
function contextName(id) {
  return (
    (resumeNames.get(id) || data.contexts[id]?.title || "Резюме") +
    " · …" +
    id.slice(-6)
  );
}
function effective(id) {
  const item = data.contexts[id],
    common = data.context.trim();
  if (!item || item.mode === "inherit") return common;
  if (item.mode === "off") return "";
  const note = item.text.trim();
  return item.mode === "append" && common
    ? common + (note ? "\n\nДополнение для этого резюме:\n" + note : "")
    : note;
}
function contextEditor(p) {
  const host = el(p, "div", "", "contextBox");
  function render() {
    host.replaceChildren();
    const current = data.settings.RESUME_ID;
    const ids = [
      ...new Set(
        [current, ...Object.keys(data.contexts), ...resumeNames.keys()].filter(
          Boolean,
        ),
      ),
    ];
    if (!ids.includes(editingId)) editingId = "";
    const id = editingId;
    const pick = el(host, "div", "", "scopeList");
    function option(key, title, desc) {
      const b = button(pick, "", () => {
        editingId = key;
        render();
      });
      b.setAttribute("aria-pressed", String(key === id));
      el(b, "b", title);
      el(b, "small", desc);
    }
    option("", "Кандидат", "Общий текст");
    for (const key of ids) {
      const desc = contextModes.find(
        ([, value]) => value === (data.contexts[key]?.mode || "inherit"),
      )[0];
      option(
        key,
        contextName(key),
        (key === current ? "Для поиска · " : "") + desc,
      );
    }
    const loadBtn = button(host, "Загрузить список резюме", () =>
      save("context-list"),
    );
    loadBtn.id = "context-list";
    loadBtn.disabled = busy || running || offline;
    el(
      host,
      "small",
      "Выбор здесь не меняет резюме для откликов. Загрузка с сайта сохраняет текущие настройки.",
    );
    const item = data.contexts[id];
    const mode = item?.mode || "inherit";
    if (id) {
      el(host, "h3", contextName(id));
      segments(host, contextModes, mode, (v) => {
        if (mode === v) return;
        data.contexts[id] = {
          title: resumeNames.get(id) || item?.title || "",
          mode: v,
          text: item?.text || "",
        };
        render();
        mark();
      });
      el(
        host,
        "small",
        {
          inherit:
            "Используется общий текст кандидата. Собственные заметки сохранены отдельно.",
          append:
            "Заметки идут после общего текста. Уточните опыт и требования для этой роли.",
          replace: "Вместо общего текста используются только эти заметки.",
          off: "Общий текст и заметки исключены. Инструкции, данные резюме и переписка могут оставаться в запросах ИИ.",
        }[mode],
      );
      if (item)
        button(host, "Сбросить настройки резюме", () =>
          modal(
            "Вернуть общий контекст?",
            "Заметки этого резюме будут удалены после сохранения. Остальные резюме не изменятся.",
            "Сбросить",
            () => {
              delete data.contexts[id];
              render();
              mark();
            },
          ),
        ).className = "link";
    }
    if (!id || mode === "append" || mode === "replace") {
      buildEditor(host, id);
    }
    if (id) {
      const preview = details(host, "Какой контекст получит ИИ");
      const text = el(preview, "div", "", "contextPreview");
      const update = () =>
        (text.textContent =
          effective(id) || "Дополнительный контекст не передаётся.");
      update();
      host.querySelector("textarea")?.addEventListener("input", update);
    }
  }
  render();
}
function buildEditor(p, id) {
  const obj = id ? data.contexts[id] : data,
    prop = id ? "text" : "context";

  const row = el(p, "div", "", "row");
  const importBtn = button(row, "Заполнить из резюме", () =>
    save("resume-context"),
  );
  importBtn.id = "resume-context";
  if (!id && data.settings.RESUME_ID)
    importBtn.textContent =
      "В общий текст из " + contextName(data.settings.RESUME_ID);
  if (!id && !data.settings.RESUME_ID) importBtn.hidden = true;
  button(row, "Открыть файл", () => file.click());
  const sources = Object.keys(data.contexts).filter(
    (key) => key !== id && data.contexts[key].text.trim(),
  );
  if (id && data.context.trim()) sources.unshift("");
  if (sources.length)
    button(row, "Скопировать из…", () => {
      modal(
        "Откуда взять текст?",
        "Копируются только заметки. Исходный текст останется без изменений.",
      );
      for (const key of sources)
        button(
          $("description"),
          key ? contextName(key) : "Общий текст кандидата",
          () => {
            $("modal").close();
            offerDraft(key ? data.contexts[key].text : data.context, id);
          },
        ).className = "resume-option";
    });
  const file = el(p, "input");
  file.type = "file";
  file.hidden = true;
  file.accept = ".txt,.md,text/plain,text/markdown";
  file.onchange = async () => {
    const selected = file.files[0];
    file.value = "";
    if (!selected) return;
    if (selected.size > 150000)
      return notify("Выберите TXT или Markdown размером до 150 КБ.");
    try {
      const text = await selected.text();
      if (!file.isConnected) return;
      if (!text.trim() || text.includes("\0"))
        return notify("Выберите непустой текстовый файл UTF-8.");
      offerDraft(text, id);
    } catch {
      notify("Не удалось прочитать файл. Вставьте текст вручную.");
    }
  };
  const bio = field(
    p,
    obj,
    prop,
    id ? "Заметки для этого резюме" : "Общий контекст кандидата",
    "area",
    "Моя специализация, опыт и навыки. Какой формат работы ищу, что важно уточнять у работодателя.",
  );
  bio.id = "bio";
  el(
    p,
    "small",
    "Передайте только нужные факты. При работе с ИИ этот текст будет отправляться провайдеру.",
  );
}
function offerDraft(text, id) {
  const obj = id ? data.contexts[id] : data,
    prop = id ? "text" : "context";
  if (!obj) return;

  modal(
    id ? "Контекст · " + contextName(id) : "Общий контекст кандидата",
    "Отредактируйте черновик и удалите лишнее. Существующий текст изменится только после подтверждения.",
    obj[prop].trim() ? "Заменить текст" : "Использовать",
    () => apply(false),
  );
  const editor = el($("description"), "textarea");
  editor.value = text;
  editor.className = "draftEditor";
  function apply(append) {
    editingId = id;
    obj[prop] = (append ? obj[prop].trim() + "\n\n" : "") + editor.value.trim();
    $("modal").close();
    if (tab !== 2 && tab !== -1) tab = 2;
    if (tab === -1) step = 2;
    draw();
    mark();
  }
  if (obj[prop].trim())
    button($("description"), "Добавить к текущему", () => apply(true));
}
function accessHint() {
  if (data.token && data.cookiesSaved && !data.browserLogin)
    return "При входе cookies сохранены на этом компьютере. Срок действия не проверен.";
  if (data.browserLogin && data.token)
    return "Сохранён вход через браузер · только API. Для отправки и чатов войдите по коду.";
  return (
    (data.token ? "Данные входа сохранены. " : "Вход не сохранён. ") +
    (data.cookieFile
      ? "Файл cookies найден. Срок действия не проверен."
      : "Локальный файл cookies не найден.")
  );
}
function loginDialog(wizard) {
  const methods = [
    ["code", "По коду", "Телефон или почта", "mail"],
    ["browser", "В браузере", "OAuth для своего приложения HH", "expand"],
    ["har", "Из HAR-файла", "Импорт cookies из браузера", "file"],
    [
      "saved",
      "Сохранённый вход",
      "Проверить аккаунт на этом компьютере",
      "user",
    ],
  ];
  let selected = data.token && !data.browserLogin ? "saved" : "code";
  let client, harFile;
  modal("Войти в аккаунт", "", "Продолжить", () => {
    if (selected === "browser") {
      data.config.general.browser_client_id = client.value.trim();
      mark();
      save("browser-login");
    } else if (selected === "har") {
      if (!harFile) return;
      harFile
        .text()
        .then((har) => api("import-har", { name: profile, har }))
        .then((res) => {
          Object.assign(data, res);
          draw();
          notify();
          toast(
            "Импортировано cookies: " +
              res.cookiesCount +
              (res.tokenFound ? " (и OAuth-токен)" : ""),
            "success",
          );
          if (wizard && res.token) save("saved-login");
        })
        .catch((e) => notify(e.message));
    } else if (selected === "saved") save(wizard ? "saved-login" : "whoami");
    else save(wizard ? "setup-login" : "authorize");
  });
  const box = el($("description"), "div", "", "loginBox");
  el(
    box,
    "small",
    currentName() + " · " + (data.config.general.base_url || "https://hh.ru"),
  );
  const options = el(box, "div", "", "loginMethods");
  const description = el(box, "div", "", "loginHelp");
  for (const [key, title, help, glyph] of methods) {
    const b = button(options, "", () => {
      selected = key;
      render();
    });
    icon(b, glyph);
    const copy = el(b, "span");
    el(copy, "b", title);
    el(copy, "small", help);
    icon(el(b, "span", "", "check"), "save");
  }
  let id = data.config.general.browser_client_id || "";
  function render() {
    const accept = $("accept");
    accept.disabled = false;
    for (const [i, b] of [...options.children].entries())
      b.setAttribute("aria-pressed", String(methods[i][0] === selected));
    description.replaceChildren();
    const steps = el(description, "ol");
    const line = (t) => el(steps, "li", t);
    if (selected === "code") {
      line("Введите телефон или почту, например name@example.com.");
      line("Введите одноразовый код от площадки в следующем окне.");
      line(
        wizard
          ? "Выберите опубликованное резюме после входа."
          : "После входа нажмите «Проверить вход» или «Резюме».",
      );
      el(
        description,
        "small",
        "Приложение сохраняет полученные данные входа и cookies локально в аккаунте. Для другого человека создайте новый профиль.",
      );
      accept.textContent = "Войти по коду";
    } else if (selected === "har") {
      line("Войдите в аккаунт на hh.ru или rabota.by в браузере.");
      line(
        "В DevTools → Network сохраните HAR с конфиденциальными данными (Export HAR with sensitive data).",
      );
      line(
        "Выберите файл ниже. Для API дополнительно войдите «В браузере» или «По коду».",
      );
      const label = el(description, "label", "HAR-файл (.har)");
      const input = el(label, "input");
      input.type = "file";
      // macOS WKWebView grays out .har when accept is set (no standard UTI).
      input.onchange = () => {
        harFile = input.files && input.files[0];
        accept.disabled = !harFile;
      };
      accept.disabled = !harFile;
      accept.textContent = "Импортировать HAR";
    } else if (selected === "saved") {
      line(accessHint());
      line(
        "Проверим доступ к API соискателя. Если срок действия истёк, выберите «По коду».",
      );
      el(
        description,
        "small",
        "Пример — вы перезапустили приложение на том же компьютере. Проверка API не подтверждает работу чатов. На новом компьютере войдите заново.",
      );
      accept.disabled = !data.token;
      accept.textContent = wizard
        ? "Проверить и выбрать резюме"
        : "Проверить вход";
    } else {
      line("В своём приложении на dev.hh.ru зарегистрируйте адрес возврата");
      el(steps.lastChild, "code", "http://127.0.0.1:47631/hh/callback");
      line(
        "Укажите Client ID. Затем введите Client Secret в отдельном окне. Он не сохраняется.",
      );
      line(
        "В браузере выберите аккаунт соискателя, разрешите доступ и вернитесь сюда в течение 5 минут.",
      );
      el(
        description,
        "p",
        "Вход заменит текущий доступ к API. Cookies браузера не переносятся. Для отправки и чатов нужен вход по коду.",
      );
      const label = el(description, "label", "Client ID приложения HH");
      client = el(label, "input");
      client.autocomplete = "off";
      client.placeholder = "Идентификатор из dev.hh.ru";
      client.value = id;
      client.oninput = () => {
        id = client.value;
        accept.disabled = !id.trim() || /\s/.test(id.trim());
      };
      client.oninput();
      accept.textContent = "Продолжить вход";
    }
  }
  render();
}

function setup() {
  const s = data.settings,
    g = data.config.general;
  const steps = ["Аккаунт", "Поиск", "Письмо и ИИ"];
  const panel = el($("form"), "article", "", "setup");
  el(panel, "small", "БЫСТРЫЙ СТАРТ   /   " + (step + 1) + " ИЗ 3", "eyebrow");
  const nav = el(panel, "div", "", "steps");
  steps.forEach((label, i) => {
    const b = button(nav, label, () => quickStep(i));
    const badge = el(b, "span", String(i + 1));
    b.prepend(badge);
    b.classList.toggle("current", step === i);
    if (
      i < step &&
      (i === 0 ? data.token : s.RESUME_ID && s.SEARCH_QUERY.trim())
    )
      icon(badge, "save");
  });
  if (step === 0) {
    el(panel, "h2", "Где вы ищете работу?");
    el(
      panel,
      "p",
      "Выберите сайт. После входа загрузим опубликованные резюме.",
    );
    sitePicker(panel, g);
    profileField(panel);
    if (data.token || data.cookieFile) el(panel, "p", accessHint());
    const row = el(panel, "div", "", "row");
    const login = button(row, data.token ? "Способы входа" : "Войти", () =>
      loginDialog(true),
    );
    login.id = "setup-login";
    if (!data.token) login.className = "primary";
    else
      button(row, "Загрузить резюме", () => save("list-resumes")).id =
        "list-resumes";
    button(panel, "Настроить без входа →", () => quickStep(1)).className =
      "link";
  } else if (step === 1) {
    el(panel, "h2", "Какие вакансии искать?");
    el(
      panel,
      "p",
      selectedTitle ||
        (s.RESUME_ID
          ? "Выбрано резюме …" + s.RESUME_ID.slice(-6)
          : "Для первого запуска рекомендуем выбрать одно резюме."),
    );
    button(panel, "Выбрать резюме", () => save("list-resumes")).id =
      "list-resumes";
    field(
      panel,
      s,
      "SEARCH_QUERY",
      "Запрос",
      "text",
      "Например, Frontend разработчик",
    );
    const a = grid(panel);
    choice(a, "SEARCH_AREA", "Регион", regions, "ID через пробел");
    counter(a, s, "MAX_RESPONSES", "Лимит на резюме");
  } else {
    el(panel, "h2", "Как готовить письма?");
    segments(
      panel,
      [
        ["Свой текст", "false"],
        ["С помощью ИИ", "true"],
      ],
      s.USE_AI,
      (v) => {
        if (v === s.USE_AI) return;
        s.USE_AI = v;
        draw();
        mark();
      },
    );
    if (s.USE_AI === "true") {
      el(
        panel,
        "p",
        "Один ключ и модель для всех задач. Индивидуальные настройки на вкладке «ИИ и ключи» имеют приоритет.",
      );
      providerFields(panel);
      if (
        g.static_cover_letter ||
        g.captcha_only_ai ||
        data.config.openai.cover_letter?.enabled === false
      )
        el(
          panel,
          "p",
          "Генерация писем отключена в настройках аккаунта. Проверьте «Письмо» и «ИИ и ключи».",
          "info",
        );
      el(panel, "h3", "О кандидате");
      contextEditor(panel);
    } else {
      el(panel, "p", "Ключи и модель не нужны. ИИ отключён для всего профиля.");
      field(
        panel,
        data,
        "letter",
        "Текст письма",
        "area",
        "Здравствуйте! Меня заинтересовала вакансия…",
      );
    }
    field(
      panel,
      s,
      "FORCE_COVER_LETTER",
      "Всегда прикладывать письмо",
      "checkbox",
    );
  }
  if (step) {
    const row = el(panel, "div", "", "row");
    button(row, "Назад", () => quickStep(step - 1));
    if (step === 1)
      button(row, "Продолжить", () => quickStep(2)).className = "primary";
    else
      button(row, "Сохранить и открыть поиск", async () => {
        if (await load(profile, "")) go(0);
      }).id = "finishSetup";
  }
}

function chatSettings(s) {
  const p = card("Автоответы в чатах", "chat");
  field(
    p,
    s,
    "REPLY_CHATS_AFTER_APPLY",
    "Запускать после рассылки",
    "checkbox",
    "Только после успешной рассылки с отправленными откликами.",
  );
  field(
    p,
    s,
    "DRY_RUN",
    "Разрешить только проверку",
    "checkbox",
    "Блокирует отправку откликов и сообщений. При сохранении выключит расписание.",
  );
  const a = grid(p);
  choice(
    a,
    "CHAT_INTERVAL",
    "Проверять каждые",
    [
      ["5", "5 минут"],
      ["15", "15 минут"],
      ["30", "30 минут"],
      ["60", "1 час"],
      ["180", "3 часа"],
      ["360", "6 часов"],
      ["720", "12 часов"],
      ["1440", "24 часа"],
    ],
    "Минуты от 1 до 1440",
  );
  counter(a, s, "CHAT_LIMIT", "Ответов за проверку");
  choice(
    a,
    "CHAT_HOURS",
    "Срок работы",
    [
      ["0", "До остановки"],
      ["1", "1 час"],
      ["3", "3 часа"],
      ["8", "8 часов"],
      ["24", "Сутки"],
      ["72", "3 дня"],
      ["168", "Неделя"],
    ],
    "Часы от 1 до 720",
  );
  el(
    p,
    "p",
    "Расписание работает, пока приложение открыто. После перезапуска включите его заново. Смена настроек приостанавливает активное расписание.",
  );
  const windowCard = card("Время проверок", "clock");
  field(
    windowCard,
    s,
    "CHAT_IMMEDIATE",
    "Первую проверку сделать сразу",
    "checkbox",
    "Иначе бот подождёт один интервал. Вне рабочих часов дождётся начала окна.",
  );
  field(
    windowCard,
    s,
    "CHAT_WEEKDAYS",
    "Только с понедельника по пятницу",
    "checkbox",
  );
  const hours = grid(windowCard);
  field(hours, s, "CHAT_FROM", "Начало", "time");
  field(hours, s, "CHAT_TO", "Конец", "time");
  el(
    windowCard,
    "p",
    "По времени компьютера. Одинаковое время — круглосуточно. Можно задать ночное окно, например 22:00–08:00.",
  );
  const rules = card("Какие сообщения обрабатывать", "sliders");
  field(
    rules,
    s,
    "CHAT_BOTS_ONLY",
    "Только боты работодателей",
    "checkbox",
    "Сообщения от людей останутся без автоматического ответа.",
  );
  field(
    rules,
    s,
    "CHAT_BACKLOG",
    "Включить старые непрочитанные",
    "checkbox",
    "По умолчанию расписание учитывает входящие с начала рассылки или включения таймера. Старше 30 дней не рассматриваются.",
  );
  el(
    rules,
    "p",
    "Бот не напоминает о себе, не выходит из чатов и пропускает сообщения, на которые вы уже ответили.",
  );
  const actions = card("Ручное управление", "play");
  el(actions, "div", "", "info").id = "chatInfo";
  const row = el(actions, "div", "", "row");
  button(row, "Показать черновики", () => save("chat-preview")).id =
    "chat-preview";
  button(row, "Ответить один раз", () => save("chat")).id = "chat";
  el(
    actions,
    "p",
    "Разовая проверка охватывает все непрочитанные за последние 30 дней по выбранному резюме, независимо от часов и даты запуска таймера. Черновики видны в журнале. ИИ может расходовать токены.",
  );
}
function chatConfirmation(s) {
  return [
    "Каждые " +
      s.CHAT_INTERVAL +
      " мин · до " +
      s.CHAT_LIMIT +
      " ответов за проверку.",
    s.CHAT_IMMEDIATE === "true"
      ? "Первая проверка сразу в рабочее время."
      : "Первая проверка через один интервал в рабочее время.",
    (s.CHAT_FROM === s.CHAT_TO
      ? "Круглосуточно"
      : s.CHAT_FROM + "–" + s.CHAT_TO) +
      (s.CHAT_WEEKDAYS === "true" ? " · будни" : " · ежедневно") +
      (+s.CHAT_HOURS ? " · на " + s.CHAT_HOURS + " ч" : " · до остановки"),
    s.CHAT_BACKLOG === "true"
      ? "Включая непрочитанные за 30 дней."
      : "Только новые входящие с начала запуска.",
    chatScope(s),
  ].join("\n");
}
function chatScope(s) {
  return (
    (s.CHAT_BOTS_ONLY === "true" ? "Только боты" : "Люди и боты") +
    " · " +
    (s.USE_AI === "true" ? "ответы с ИИ" : "быстрые ответы HH, если доступны")
  );
}
let activePlans = [];
function renderPlans(r) {
  activePlans = r.plans;
  const box = $("timers");
  const state = JSON.stringify([r.plans, r.running, r.owner, r.mode]);
  if (box.dataset.state === state) return;
  box.dataset.state = state;
  box.replaceChildren();
  const stamp = (t) =>
    new Date(t * 1000).toLocaleString("ru-RU", {
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  for (const plan of r.plans) {
    const card = el(box, "article", "", "timer");
    const active = r.running && r.owner === plan.name && r.mode === "scheduled";
    icon(el(card, "h3", "Чаты · " + plan.name), "clock");
    el(
      card,
      "p",
      plan.paused
        ? "На паузе"
        : active
          ? "Проверяю чаты…"
          : plan.due <= Date.now() / 1000
            ? "В очереди"
            : "Следующая · " + stamp(plan.due),
    );
    el(
      card,
      "small",
      "Интервал " +
        plan.interval +
        " мин · проверок " +
        plan.checks +
        " · ответов " +
        plan.replies,
    );
    if (plan.last) el(card, "small", "Последняя · " + stamp(plan.last));
    if (plan.expires) el(card, "small", "До " + stamp(plan.expires));
    if (plan.note) el(card, "p", plan.note, "timer-note");
    const row = el(card, "div", "", "row");
    async function control(action) {
      try {
        await api("timer", { name: plan.name, action });
        await poll();
      } catch (e) {
        notify(e.message);
      }
    }
    if (!active && !plan.paused) button(row, "Сейчас", () => control("now"));
    button(row, plan.paused ? "Продолжить" : "Пауза", () =>
      control(plan.paused ? "resume" : "pause"),
    );
    button(row, "Выключить", () => control("stop"));
  }
}

function summary() {
  const s = data.settings,
    g = data.config.general;
  $("title").textContent = currentName() || profile;
  $("limit").textContent = s.MAX_RESPONSES || "—";
  const unit = {
    one: "отклик",
    few: "отклика",
    many: "откликов",
    other: "отклика",
  };
  el(
    $("limit"),
    "span",
    " " + unit[new Intl.PluralRules("ru").select(+s.MAX_RESPONSES)],
  );
  const box = $("summary");
  box.replaceChildren();
  const ai = s.USE_AI === "true",
    auto =
      ai &&
      !g.static_cover_letter &&
      !g.captcha_only_ai &&
      data.config.openai.cover_letter?.enabled !== false;
  for (const [t, v] of [
    ["Аккаунт", s.ACCOUNT],
    [
      "Регион",
      regions.find(([v]) => s.SEARCH_AREA === v)?.[1] || s.SEARCH_AREA,
    ],
    [
      "Резюме",
      s.RESUME_ID
        ? resumeNames.get(s.RESUME_ID) || "Выбрано одно"
        : "Все опубликованные",
    ],
    [
      "Письмо",
      auto ? "Генерация ИИ" : data.letter.trim() ? "Из профиля" : "По шаблону",
    ],
    [
      "Автоответы",
      activePlans.some((p) => p.name === profile)
        ? "См. расписание"
        : s.REPLY_CHATS_AFTER_APPLY === "true"
          ? "После · " + s.CHAT_INTERVAL + " мин"
          : "Выключены",
    ],
  ]) {
    el(el(box, "div", t), "b", v);
  }
  const warn = $("warnings");
  warn.replaceChildren();
  if (!data.token) button(warn, "Войти в аккаунт →", () => go(4));
  if (
    ai &&
    normalized(data.config.openai.default?.base_url) !==
      data.providers.Ollama &&
    !Object.keys(data.keys).some(
      (k) => data.changes[k] || (data.keys[k] && data.changes[k] !== null),
    )
  )
    button(warn, "Проверить ключи ИИ →", () => go(3));
  if (
    ai &&
    !effective(s.RESUME_ID) &&
    data.contexts[s.RESUME_ID]?.mode !== "off"
  )
    button(warn, "Добавить контекст →", () => {
      editingId = data.contexts[s.RESUME_ID] ? s.RESUME_ID : "";
      go(2);
    });
  const test = s.DRY_RUN === "true";
  $("hint").textContent = running
    ? "Можно изучать другие профили во время работы."
    : test
      ? "Разрешена только проверка."
      : "При запуске настройки сохранятся. Проверка может расходовать токены ИИ.";
  const chats = tab === 5;
  $("limitCaption").textContent = chats ? "Лимит ответов" : "Лимит на резюме";
  const quick = tab === -1;
  $("quick").classList.toggle("active", quick);
  $("send").hidden = running || test || chats || quick || tab === RESUMES;
  $("arm").hidden = !chats || running || test;
  $("arm").textContent = activePlans.some((p) => p.name === profile)
    ? "Перезапустить расписание"
    : "Включить расписание";
  $("drafts").hidden = !chats || running;
  $("timerSettings").hidden = chats || quick;
  if (quick)
    $("hint").textContent = running
      ? "Дождитесь окончания операции."
      : "Проверка сохранит настройки. Отклики отправлены не будут.";
  if ($("resume-context"))
    $("resume-context").title =
      editingId || s.RESUME_ID
        ? "Загрузить данные выбранного резюме"
        : "Сначала выберите резюме";
  if (data.browserLogin)
    button(warn, "Для отправки войдите по коду →", () =>
      loginDialog(false),
    ).disabled = running || busy || offline;
  if (!data.token && quick && step === 0) warn.replaceChildren();
  if (chats) {
    $("limit").textContent = s.CHAT_LIMIT;
    el($("limit"), "span", " за проверку");
    $("chatInfo").textContent = s.RESUME_ID
      ? "Резюме …" + s.RESUME_ID.slice(-6) + " · " + chatScope(s)
      : "Выберите одно резюме на вкладке «Поиск».";
    $("chat").hidden = test;
    $("hint").textContent = running
      ? "Проверки не запускаются параллельно."
      : test
        ? "Для автоответов снимите ограничение «Разрешить только проверку»."
        : "Включение запустит таймер без рассылки. Изменения сохранятся.";
  }
  $("preview").hidden =
    running || chats || tab === RESUMES || (quick && step < 2);
  $("stop").hidden = !running;
  $("reset").hidden = !window.hasChanges;
  for (const id of [
    "save",
    "send",
    "preview",
    "authorize",
    "whoami",
    "list-resumes",
    "choose",
    "resume-context",
    "context-list",
    "setup-login",
    "finishSetup",
    "arm",
    "drafts",
    "chat",
    "chat-preview",
  ])
    if ($(id))
      $(id).disabled =
        running || busy || offline || (id === "save" && !window.hasChanges);
  if (data.browserLogin)
    for (const id of ["send", "arm", "chat", "chat-preview", "drafts"])
      if ($(id)) $(id).disabled = true;
  if ($("syncResumes")) {
    $("syncResumes").disabled = busy || running || offline;
    $("syncResumes").setAttribute("aria-busy", String(busy || running));
  }
  $("form").inert = busy;
  if ($("aiFilter")) $("aiFilter").disabled = !ai || g.captcha_only_ai === true;
}
function draw() {
  closeList();
  const root = $("form"),
    n = document.querySelector("nav"),
    s = data.settings,
    g = data.config.general;
  root.replaceChildren();
  n.replaceChildren();
  [0, RESUMES, 1, 2, 3, 4, 5].forEach((j) => {
    const [t, k] = tabs[j];
    const b = button(n, t, () => go(j));
    icon(b, k);
    if (tab === j) b.className = "active";
  });
  if (tab && tab !== 5 && tab !== RESUMES) {
    const shared = data.profiles.filter(
      (k) => k !== profile && data.catalog[k].ACCOUNT === s.ACCOUNT,
    );
    if (tab !== -1 || shared.length)
      el(
        root,
        "div",
        "Аккаунт " +
          s.ACCOUNT +
          (shared.length
            ? " · Параметры аккаунта также изменятся для " +
              shared.map((k) => data.catalog[k].PROFILE_LABEL).join(", ")
            : ""),
        "info",
      );
  }
  if (tab === RESUMES) resumeTab();
  else if (tab === -1) {
    setup();
  } else if (tab === 0) {
    const search = card("Поиск вакансий", "search");
    field(
      search,
      s,
      "SEARCH_QUERY",
      "Запрос",
      "text",
      "Должность или ключевые слова",
    );
    const filters = grid(search);
    choice(filters, "SEARCH_AREA", "Регион", regions, "ID через пробел");
    choice(
      filters,
      "SEARCH_FIELD",
      "Где искать",
      [
        ["", "Везде"],
        ["name", "В названии"],
        ["description", "В описании"],
        ["company_name", "В названии компании"],
      ],
      "Поля через пробел",
    );
    el(search, "label", "Резюме для откликов");
    const row = el(search, "div", "", "row"),
      id = bind(el(row, "input"), s, "RESUME_ID", "text");
    id.placeholder = "Все опубликованные";
    id.setAttribute("aria-label", "ID резюме");
    const pick = button(row, "Выбрать", () => save("list-resumes"));
    pick.id = "choose";
    icon(pick, "file");
    const link = button(search, "", () => {
      editingId = s.RESUME_ID;
      go(2);
    });
    link.className = "link";
    function describe() {
      link.textContent = s.RESUME_ID
        ? contextName(s.RESUME_ID) +
          " · Контекст: " +
          contextModes.find(
            ([, v]) => v === (data.contexts[s.RESUME_ID]?.mode || "inherit"),
          )[0] +
          " →"
        : "Настроить контекст для каждого резюме →";
    }
    describe();
    id.addEventListener("input", () => {
      selectedTitle = "";
      describe();
    });
    const limits = card("Лимиты и темп", "sliders"),
      a = grid(limits);
    for (const [k, t] of Object.entries({
      MAX_RESPONSES: "Откликов на резюме",
      APPLY_INTERVAL: "Пауза, сек",
      PER_PAGE: "Вакансий на странице",
      TOTAL_PAGES: "Страниц поиска",
    })) {
      counter(a, s, k, t);
    }
    const opts = card("Правила отправки", "send");
    field(opts, s, "SKIP_TESTS", "Пропускать вакансии с тестами", "checkbox");
    field(
      opts,
      s,
      "USE_AI",
      "Использовать ИИ",
      "checkbox",
      "Модель и ключи на вкладке «ИИ и ключи»",
    );
    field(
      opts,
      s,
      "AI_FILTER",
      "Отбирать вакансии с ИИ",
      "checkbox",
      "Отклонённые вакансии попадут в чёрный список",
    ).id = "aiFilter";
    field(
      opts,
      s,
      "REPLY_CHATS_AFTER_APPLY",
      "Отвечать в чатах после рассылки",
      "checkbox",
      "Интервал и часы работы задаются на вкладке «Чаты».",
    );
    field(opts, s, "DRY_RUN", "Разрешить только проверку", "checkbox");
  } else if (tab === 5) {
    chatSettings(s);
  } else if (tab === 1) {
    const p = card("Письмо профиля", "mail");
    field(p, s, "FORCE_COVER_LETTER", "Всегда прикладывать письмо", "checkbox");
    field(
      p,
      data,
      "letter",
      "Готовый текст",
      "area",
      "Если оставить пустым, используется шаблон аккаунта",
    );
    field(p, s, "MESSAGE_PROMPT", "Инструкция для генерации · одна строка");
    const a = card("Письма аккаунта", "user");
    field(
      a,
      g,
      "static_cover_letter",
      "Использовать готовый текст вместо генерации",
      "checkbox",
    );
    field(a, g, "cover_letter", "Шаблон аккаунта", "area");
    field(a, g, "cover_letter_prompt", "Промпт генерации", "area");
  } else if (tab === 2) {
    const p = card("Контекст кандидата", "file");
    el(
      p,
      "p",
      "Один аккаунт может иметь несколько резюме. Для каждого можно уточнить или полностью заменить общий текст.",
    );
    contextEditor(p);
    field(
      p,
      s,
      "BASE_SYSTEM_PROMPT",
      "Инструкция профиля для писем и тестов · одна строка",
    );
    const d = details(p, "Инструкции аккаунта для отдельных задач");
    for (const [k, t] of Object.entries({
      test_choice_prompt: "Выбор в тесте",
      test_text_prompt: "Текст теста",
      reply_chat_user_prompt: "Сообщения",
      reply_chat_options_prompt: "Варианты ответа",
      reply_chat_farewell_message: "Прощание",
      ai_filter_prompt: "Фильтр вакансий",
    }))
      field(d, g, k, t, "area");
  } else if (tab === 3) {
    const p = card("Настройки ИИ", "spark");
    field(
      p,
      g,
      "captcha_only_ai",
      "При отклике использовать ИИ только для капчи",
      "checkbox",
    );
    el(
      p,
      "p",
      "Задачи наследуют общие параметры. Пустое поле ключа сохраняет прежний ключ.",
    );
    for (const [k, t] of Object.entries({
      default: "По умолчанию",
      cover_letter: "Письма",
      test_solver: "Тесты",
      vacancy_filter: "Фильтр вакансий",
      reply_chat: "Чаты",
      reply_chat_options: "Варианты ответа",
      captcha: "Капча",
    })) {
      const a = (data.config.openai[k] ??= {}),
        d = details(p, t);
      d.open = k === "default";
      const status = el(d.firstChild, "small");
      if (k === "default") {
        providerFields(d);
      } else {
        const key = field(
          d,
          data.changes,
          k,
          "API-ключ",
          "password",
          data.keys[k] ? "••••••••" : "Введите ключ",
        );
        const refresh = () =>
          (status.textContent =
            data.changes[k] === null
              ? "Будет удалён"
              : data.changes[k]
                ? "Новый ключ"
                : data.keys[k]
                  ? "Ключ задан"
                  : "");
        refresh();
        key.addEventListener("input", refresh);
        if (data.keys[k])
          button(d, "Удалить ключ", () =>
            modal(
              "Удалить ключ?",
              "Изменение вступит в силу после сохранения.",
              "Удалить",
              () => {
                data.changes[k] = null;
                key.value = "";
                mark();
                refresh();
              },
            ),
          );
        field(d, a, "base_url", "Адрес API");
        field(d, a, "model", "Модель");
      }
      const advanced = details(d, "Параметры генерации");
      field(advanced, a, "system_prompt", "Системный промпт", "area");
      const group = grid(advanced);
      for (const [f, label] of Object.entries({
        temperature: "Температура",
        max_completion_tokens: "Лимит токенов",
        delay: "Задержка, сек",
        timeout: "Тайм-аут, сек",
      }))
        field(group, a, f, label, "number").step = "any";
      if ("enabled" in a) field(d, a, "enabled", "Включено", "checkbox");
    }
  } else {
    const p = card("Аккаунт · " + s.ACCOUNT, "user");
    el(p, "p", accessHint());
    const row = el(p, "div", "", "row");
    for (const [mode, t] of Object.entries({
      authorize: "Войти",
      whoami: "Проверить вход",
    }))
      button(row, t, () =>
        mode === "authorize" ? loginDialog(false) : save(mode),
      ).id = mode;
    button(row, "Мои резюме", () => go(RESUMES));
    profileField(p);
    sitePicker(p, g);
    field(p, g, "github_profile_url", "Профиль GitHub");
    field(p, g, "telegram_personal_account", "Telegram для ответов в чатах");
  }
  summary();
}
function change(n) {
  $("rail").classList.remove("open");
  if (n === profile) return;
  if (window.hasChanges)
    modal(
      "Сменить профиль?",
      "Изменения в текущем профиле не сохранятся.",
      "Перейти без сохранения",
      () => load(n),
    );
  else load(n);
}
async function load(selected = "", mode = null) {
  if (busy) return;
  busy = true;
  notify();
  if (data) summary();
  try {
    const next = await api(
      mode === null ? "load" : "save",
      mode === null
        ? { name: selected }
        : {
            ...data,
            name: profile,
            mode,
            keys: data.changes,
            importId: editingId || data.settings.RESUME_ID,
            confirmed: ["send", "chat", "arm"].includes(mode),
          },
    );
    if (profile !== next.selected && mode === null) {
      syncError = "";
      selectedTitle = "";
      resumeNames.clear();
      editingId = "";
      tab = !next.token || !next.settings.SEARCH_QUERY ? -1 : 0;
      step = next.token ? 1 : 0;
    }
    if (mode === null && selected === profile) editingId = "";
    savedEndpoint = normalized(next.config.openai.default?.base_url);
    data = next;
    rememberResumes();
    data.changes = {};
    if (!profile && next.dark !== null) theme(next.dark);
    profile = selected || next.selected;
    if (mode === null && selected) remember();
    setDirty(false);
    $("slug").textContent = profile;
    $("note").textContent = mode === null ? "" : "Сохранено";
    sidebar();
    draw();
    if (next.launchError) {
      $("alert").hidden = false;
      $("alert").textContent = next.launchError;
    } else if (mode) await poll();
    return !next.launchError;
  } catch (e) {
    notify(e.message);
  } finally {
    busy = false;
    if (data) summary();
  }
}
function save(mode = "") {
  if (busy || running || !data || offline) return;
  const s = data.settings;
  if (mode === "resume-context") draftTarget = editingId;
  if (mode === "resume-context" && !editingId && !s.RESUME_ID) {
    notify("Сначала выберите резюме в поиске.");
    return;
  }
  if (["arm", "chat"].includes(mode)) {
    if (s.DRY_RUN === "true") return;
    if (!s.RESUME_ID) {
      notify("Выберите резюме на вкладке «Поиск».");
      return;
    }
    const timer = mode === "arm";
    modal(
      timer ? "Включить автоответы?" : "Отправить ответы сейчас?",
      currentName() +
        " · " +
        s.ACCOUNT +
        "\nРезюме " +
        s.RESUME_ID +
        "\n\n" +
        (timer
          ? chatConfirmation(s)
          : chatScope(s) +
            "\nДо " +
            s.CHAT_LIMIT +
            " ответов на непрочитанные за 30 дней. Таймер не запускается."),
      timer ? "Включить" : "Ответить",
      () => load(profile, mode),
    );
    return;
  }
  if (mode === "send") {
    if (s.DRY_RUN === "true") return;
    modal(
      "Отправить отклики?",
      [
        currentName() + " · " + s.ACCOUNT,
        s.SEARCH_QUERY,
        s.RESUME_ID ? "Резюме " + s.RESUME_ID : "Все опубликованные резюме",
        "До " + s.MAX_RESPONSES + " откликов на каждое резюме.",
        s.REPLY_CHATS_AFTER_APPLY === "true"
          ? "Если отправлен хотя бы один отклик, после рассылки включатся автоответы.\n" +
            chatConfirmation(s)
          : "",
        s.USE_AI === "true" && s.AI_FILTER === "true"
          ? "ИИ может добавить вакансии в чёрный список."
          : "",
      ]
        .filter(Boolean)
        .join("\n\n"),
      "Отправить",
      () => load(profile, mode),
    );
  } else load(profile, mode);
}
let polling = false;
async function poll() {
  if (polling) return;
  polling = true;
  try {
    const r = await api("status");
    if (offline) toast("Связь восстановлена", "success");
    offline = false;
    displayEvents(r.events);
    running = r.running;
    if ($("resumeProgress"))
      $("resumeProgress").hidden = !(
        running &&
        r.owner === profile &&
        [
          "whoami",
          "authorize",
          "setup-login",
          "saved-login",
          "browser-login",
          "list-resumes",
        ].includes(r.mode)
      );
    renderPlans(r);
    $("status").classList.toggle("live", running);
    $("status").textContent =
      r.label +
      (r.run
        ? " · " +
          Math.floor(r.seconds / 60) +
          ":" +
          String(r.seconds % 60).padStart(2, "0")
        : "");
    if (r.applied) $("status").textContent += " · откликов " + r.applied;
    if (r.replies) $("status").textContent += " · ответов " + r.replies;
    for (const id of ["log", "fullLog"]) {
      const log = $(id),
        v = r.lines.join("\n");
      if (log.textContent !== v) {
        const follow = log.scrollHeight - log.scrollTop - log.clientHeight < 30;
        log.textContent = v;
        if (follow) log.scrollTop = log.scrollHeight;
      }
    }
    if (r.prompt && question !== r.prompt.id) {
      question = r.prompt.id;
      $("question").textContent = r.prompt.text;
      const image = $("promptImage");
      if (r.prompt.image) {
        image.src = r.prompt.image;
        image.hidden = false;
      } else {
        image.removeAttribute("src");
        image.hidden = true;
      }
      $("response").value = "";
      const otp = /код/i.test(r.prompt.text);
      const secret = /client secret/i.test(r.prompt.text);
      $("response").type = otp || secret ? "password" : "text";
      $("response").autocomplete = otp ? "one-time-code" : "off";
      $("response").placeholder = secret
        ? "Client Secret"
        : otp
          ? "Код подтверждения"
          : r.prompt.image
            ? "Текст с картинки"
            : /телефон/i.test(r.prompt.text)
              ? "email или +375…"
              : "";
      $("prompt").showModal();
      $("response").focus();
    } else if (!r.prompt) {
      $("prompt").close();
      $("promptImage").removeAttribute("src");
      $("promptImage").hidden = true;
      $("response").value = "";
    }
    if (
      !running &&
      data &&
      r.owner === profile &&
      r.run !== handledSetup &&
      (r.authStatus || r.applicant)
    ) {
      handledSetup = r.run;
      if (r.authStatus) Object.assign(data, r.authStatus);
      syncError = r.success
        ? ""
        : r.loggedIn
          ? "Вход подтверждён, но обновить резюме не удалось. Попробуйте ещё раз."
          : "Не удалось обновить аккаунт. Проверьте подключение и вход.";
      if (r.applicant) {
        data.applicant = r.applicant;
        for (const entry of Object.values(data.catalog))
          if (entry.ACCOUNT === data.settings.ACCOUNT)
            entry.hhName = r.applicant.name || "";
        rememberResumes();
        sidebar();
      }
      if (
        tab === 4 &&
        r.success &&
        r.applicant?.items &&
        !window.hasChanges &&
        ["authorize", "browser-login", "whoami"].includes(r.mode)
      )
        go(RESUMES);
      else if (tab === 4 || tab === RESUMES || (tab === -1 && step === 0))
        draw();
    }
    if (
      !running &&
      data &&
      r.owner === profile &&
      draftTarget !== null &&
      r.contextDraft &&
      r.success &&
      r.draftResume === (draftTarget || data.settings.RESUME_ID) &&
      draftRun !== r.run &&
      !$("modal").open
    ) {
      draftRun = r.run;
      offerDraft(r.contextDraft, draftTarget);
      draftTarget = null;
    }
    if (
      !running &&
      data &&
      r.owner === profile &&
      !$("modal").open &&
      r.resumes &&
      (["list-resumes", "context-list"].includes(r.mode) ||
        (tab === -1 &&
          ["browser-login", "setup-login", "saved-login"].includes(r.mode))) &&
      r.run !== handledResumes
    ) {
      handledResumes = r.run;
      if (profile === r.owner && r.success) {
        resumeNames = new Map(r.resumes.map((x) => [x.id, x.title]));
        if (r.mode === "context-list") draw();
        modal(
          r.mode === "context-list"
            ? "Для какого резюме настроить контекст?"
            : "Выберите резюме",
          r.resumes.length
            ? "Для профиля " + currentName()
            : "Нет опубликованных резюме",
        );
        for (const resume of r.resumes) {
          const b = button(
            $("description"),
            resume.title + " · …" + resume.id.slice(-6),
            () => {
              if (r.mode === "context-list") {
                editingId = resume.id;
                $("modal").close();
                if (tab !== -1) tab = 2;
                else step = 2;
                draw();
                return;
              }
              $("modal").close();
              chooseForSearch(resume);
            },
          );
          b.className = "resume-option";
          icon(b, "file");
          if (resume.id === data.settings.RESUME_ID) {
            b.classList.add("chosen");
            icon(el(b, "span"), "save");
          }
        }
      }
    }
  } catch {
    if (!offline) toast("Связь с приложением прервана", "error");
    offline = true;
    $("status").textContent = "Связь прервана. Перезапустите приложение.";
  } finally {
    polling = false;
    if (data) summary();
  }
}
$("answer").onsubmit = async (e) => {
  e.preventDefault();
  try {
    await api("answer", { id: question, value: $("response").value });
    $("response").value = "";
    $("prompt").close();
    poll();
  } catch (e) {
    $("question").textContent = e.message;
  }
};
$("prompt").oncancel = (e) => e.preventDefault();
$("stop").onclick = $("abort").onclick = async () => {
  try {
    await api("stop");
    poll();
  } catch (e) {
    notify(e.message);
  }
};
$("menu").onclick = () => {
  if (matchMedia("(max-width:1020px)").matches)
    $("rail").classList.toggle("open");
  else document.querySelector("#profiles .active")?.focus();
};
document.addEventListener("pointerdown", (e) => {
  if (!$("rail").contains(e.target) && e.target !== $("menu"))
    $("rail").classList.remove("open");
});
$("arm").onclick = () => save("arm");
$("drafts").onclick = () => save("chat-preview");
$("timerSettings").onclick = () => go(5);
$("save").onclick = () => save();
$("preview").onclick = () => save("preview");
$("send").onclick = () => save("send");
$("reset").onclick = () =>
  modal(
    "Отменить изменения?",
    "Вернутся последние сохранённые настройки.",
    "Вернуть",
    () => load(profile),
  );
$("quick").onclick = () => {
  if (!data) return;
  $("rail").classList.remove("open");
  quickStep(data.token ? 1 : 0);
};
icon($("quick"), "spark");
$("help").onclick = () =>
  modal(
    "Первый запуск",
    "1. Откройте «Аккаунт» → «Войти». Для рассылки выберите «По коду».\n\n2. В «Поиске» выберите опубликованное резюме и укажите запрос. Если ID пустой, лимит применяется к каждому резюме.\n\n3. Проверьте письмо, контекст и ключи. Для работы без ИИ выключите его в правилах отправки.\n\n4. Начните с проверки без отправки. Журнал покажет результат.\n\n⌘ / Ctrl + S сохраняет изменения.",
  );
$("expand").onclick = () => $("history").showModal();
$("closeLog").onclick = () => $("history").close();
function theme(dark) {
  document.documentElement.classList.toggle("dark", dark);
  $("theme").textContent = dark ? "Светлая тема" : "Тёмная тема";
  icon($("theme"), "moon");
}
theme(matchMedia("(prefers-color-scheme: dark)").matches);
function remember() {
  if (profile)
    api("preferences", {
      profile,
      dark: document.documentElement.classList.contains("dark"),
    }).catch((e) => notify(e.message));
}
$("theme").onclick = () => {
  theme(!document.documentElement.classList.contains("dark"));
  remember();
};
for (const [id, k] of Object.entries({
  help: "help",
  expand: "expand",
  save: "save",
  preview: "play",
  send: "send",
}))
  icon($(id), k);
$("newProfile").onclick = () => {
  if (window.hasChanges) {
    notify("Сохраните или отмените правки перед созданием профиля.");
    $("rail").classList.remove("open");
    return;
  }
  modal(
    "Новый профиль",
    "У каждого нового профиля свой аккаунт, ключи и контекст.",
    "Создать",
    async () => {
      const name = code.value.trim() || "profile-" + Date.now().toString(36),
        label = title.value.trim();
      try {
        await api("create", { name, label });
        tab = 0;
        change(name);
      } catch (e) {
        notify(e.message);
        $("rail").classList.remove("open");
      }
    },
  );
  const title = el(el($("description"), "label", "Название"), "input");
  title.placeholder = "Разработчик";
  const code = el(
    el($("description"), "label", "ID аккаунта латиницей"),
    "input",
  );
  code.placeholder = "Оставьте пустым для автоматического ID";
  title.focus();
};
window.onbeforeunload = (e) => {
  if (!desktop && window.hasChanges) {
    e.preventDefault();
    e.returnValue = "";
  }
};
window.onkeydown = (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
    e.preventDefault();
    if (!$("save").disabled && !document.querySelector("dialog[open]")) save();
  }
};
load();
poll();
setInterval(poll, 1000);
