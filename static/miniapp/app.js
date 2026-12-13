/* Wortschatz Mini App — логика интерфейса. */
(() => {
  "use strict";

  // ---------------------------------------------------------------- constants

  const LEVELS = ["A1", "A2", "B1", "B2", "C1"];
  const LEVEL_NAMES = {
    A1: "Начальный",
    A2: "Базовый",
    B1: "Средний",
    B2: "Выше среднего",
    C1: "Продвинутый",
  };
  const LEVEL_COLORS = {
    A1: "#34d399",
    A2: "#22d3ee",
    B1: "#818cf8",
    B2: "#c084fc",
    C1: "#f472b6",
  };
  const STATUS = {
    new: { label: "Новое", cls: "status-new" },
    due: { label: "Повторить", cls: "status-due" },
    learning: { label: "В процессе", cls: "status-learning" },
    mastered: { label: "Выучено", cls: "status-mastered" },
  };
  const TABS = [
    { id: "home", label: "Главная", icon: "home" },
    { id: "dictionary", label: "Словарь", icon: "book" },
    { id: "progress", label: "Прогресс", icon: "chart" },
    { id: "settings", label: "Настройки", icon: "settings" },
  ];
  const TAB_VIEWS = new Set(TABS.map((tab) => tab.id));

  const tg =
    window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;

  const $screen = document.getElementById("screen");
  const $tabbar = document.getElementById("tabbar");
  const $modal = document.getElementById("modal-root");
  const $toasts = document.getElementById("toast-root");

  const state = {
    boot: null,
    view: "boot",
    lastView: null,
    query: "",
    filter: "all",
    dictionary: null,
    dictLoading: false,
    dictError: "",
    learn: null,
    quiz: null,
    learnSummary: null,
    quizSummary: null,
    sheet: null,
    add: null,
    bootError: "",
  };

  // ---------------------------------------------------------------- utils

  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (char) => {
      switch (char) {
        case "&":
          return "&amp;";
        case "<":
          return "&lt;";
        case ">":
          return "&gt;";
        case '"':
          return "&quot;";
        default:
          return "&#39;";
      }
    });

  function plural(number, forms) {
    const value = Math.abs(Number(number) || 0);
    const tail100 = value % 100;
    const tail10 = value % 10;
    if (tail100 > 10 && tail100 < 20) return forms[2];
    if (tail10 > 1 && tail10 < 5) return forms[1];
    if (tail10 === 1) return forms[0];
    return forms[2];
  }

  const wordCount = (n) => `${n} ${plural(n, ["слово", "слова", "слов"])}`;
  const dayCount = (n) => `${n} ${plural(n, ["день", "дня", "дней"])}`;

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function percent(value, total) {
    if (!total) return 0;
    return clamp(Math.round((Number(value) / Number(total)) * 100), 0, 100);
  }

  function icon(name, cls = "") {
    return `<svg class="icon ${cls}" aria-hidden="true"><use href="#i-${name}"></use></svg>`;
  }

  function levelName(level) {
    return LEVEL_NAMES[level] || level;
  }

  function levelBadge(level, extra = "") {
    return `<span class="lvl-badge ${extra}" style="--lv:${LEVEL_COLORS[level] || "#a855f7"}">${esc(level)}</span>`;
  }

  function track(pct, cls = "") {
    return `<div class="track ${cls}"><i style="width:${clamp(pct, 0, 100)}%"></i></div>`;
  }

  function statusOf(word) {
    return STATUS[word.status] || STATUS.learning;
  }

  function initialOf(user) {
    const name = String(user?.first_name || "W").trim();
    return esc((Array.from(name)[0] || "W").toUpperCase());
  }

  function greeting() {
    const hour = new Date().getHours();
    if (hour >= 5 && hour < 12) return "Доброе утро";
    if (hour >= 12 && hour < 18) return "Добрый день";
    if (hour >= 18 && hour < 23) return "Добрый вечер";
    return "Доброй ночи";
  }

  function dateLabel() {
    const text = new Date().toLocaleDateString("ru-RU", {
      weekday: "long",
      day: "numeric",
      month: "long",
    });
    return text.charAt(0).toUpperCase() + text.slice(1);
  }

  function directionLabel(direction) {
    if (direction === "de_ru") return "DE → RU";
    if (direction === "ru_de") return "RU → DE";
    return "Микс";
  }

  function isTab(view = state.view) {
    return TAB_VIEWS.has(view);
  }

  function findWord(id) {
    const numeric = Number(id);
    return (state.dictionary || []).find((word) => Number(word.id) === numeric) || null;
  }

  function findDictionaryWord(word) {
    if (!word) return null;
    return (
      (state.dictionary || []).find(
        (item) => Number(item.id) === Number(word.id)
      ) || word
    );
  }

  // ---------------------------------------------------------------- telegram

  function initTelegram() {
    if (!tg) return;
    try {
      tg.ready();
      tg.expand();
      tg.setHeaderColor("#1b0729");
      tg.setBackgroundColor("#150621");
    } catch (error) {
      console.warn("Telegram theme:", error);
    }
    try {
      if (tg.BackButton) {
        tg.BackButton.onClick(handleBack);
      }
    } catch (error) {
      console.warn("Telegram BackButton:", error);
    }
    try {
      tg.onEvent("activated", () => {
        if (isTab()) refreshBoot();
      });
    } catch (error) {
      /* старые версии WebApp */
    }
  }

  function haptic(style = "light") {
    try {
      tg?.HapticFeedback?.impactOccurred(style);
    } catch (error) {
      /* no-op */
    }
  }

  function notify(type) {
    try {
      tg?.HapticFeedback?.notificationOccurred(type);
    } catch (error) {
      /* no-op */
    }
  }

  function syncTelegramChrome() {
    if (!tg) return;
    try {
      if (state.view === "home") {
        tg.BackButton?.hide();
      } else {
        tg.BackButton?.show();
      }
    } catch (error) {
      /* no-op */
    }
    const active = state.view === "learn" || state.view === "quiz";
    try {
      if (active) {
        tg.enableClosingConfirmation?.();
      } else {
        tg.disableClosingConfirmation?.();
      }
    } catch (error) {
      /* no-op */
    }
  }

  function handleBack() {
    if (state.sheet) {
      closeSheet();
      return;
    }
    if (state.view === "learn" || state.view === "quiz") {
      confirmExitSession();
      return;
    }
    if (state.view !== "home") {
      navigate("home");
    }
  }

  // ---------------------------------------------------------------- api

  class ApiError extends Error {
    constructor(message, status, data) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.data = data;
    }
  }

  const API_BASE = String(window.WORTSCHATZ_API_BASE || "").replace(/\/+$/, "");
  const REMOTE_API = API_BASE !== "";
  let sessionId = "";
  let memoryGuestKey = "";

  function guestKey() {
    // Вне Telegram и с отдельным сервером: случайный ключ в localStorage
    const name = "wortschatz_guest_key";
    try {
      let key = localStorage.getItem(name);
      if (!key) {
        key = randomKey();
        localStorage.setItem(name, key);
      }
      return key;
    } catch (error) {
      if (!memoryGuestKey) memoryGuestKey = randomKey();
      return memoryGuestKey;
    }
  }

  function randomKey() {
    const bytes = new Uint8Array(24);
    crypto.getRandomValues(bytes);
    return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  }

  async function api(path, options = {}) {
    const { method = "GET", body = null } = options;
    const headers = {};
    let payload;
    if (body !== null) {
      headers["Content-Type"] = "application/json";
      payload = JSON.stringify(body);
    }
    if (tg?.initData) headers["X-Telegram-Init-Data"] = tg.initData;
    else if (REMOTE_API) headers["X-Guest-Key"] = guestKey();
    if (sessionId) headers["X-Session-Id"] = sessionId;

    let response;
    try {
      response = await fetch(API_BASE + path, {
        method,
        headers,
        body: payload,
        credentials: "same-origin",
      });
    } catch (error) {
      throw new ApiError("Нет связи с сервером. Проверь интернет.", 0, null);
    }
    const newSid = response.headers.get("X-Session-Id");
    if (newSid) sessionId = newSid;

    let data = null;
    try {
      data = await response.json();
    } catch (error) {
      data = null;
    }
    if (!response.ok) {
      throw new ApiError(
        (data && data.error) || "Не удалось выполнить действие.",
        response.status,
        data
      );
    }
    return data || {};
  }

  // ---------------------------------------------------------------- ui helpers

  function toast(message, options = {}) {
    const { type = "info", iconName = "", duration = 2600 } = options;
    if (!$toasts) return;
    const name =
      iconName ||
      (type === "error" ? "x-circle" : type === "xp" ? "star" : "check-circle");
    const element = document.createElement("div");
    element.className =
      "toast" + (type === "error" ? " error" : type === "xp" ? " xp" : "");
    element.innerHTML = `${icon(name, type === "xp" ? "fill" : "")}<span>${esc(message)}</span>`;
    while ($toasts.children.length >= 3) {
      $toasts.firstElementChild.remove();
    }
    $toasts.append(element);
    window.setTimeout(() => {
      element.classList.add("out");
      window.setTimeout(() => element.remove(), 240);
    }, duration);
  }

  function showXp(amount) {
    const value = Number(amount) || 0;
    if (value > 0) toast(`+${value} XP`, { type: "xp" });
  }

  function handleError(error) {
    console.error(error);
    if (error instanceof ApiError && error.status === 401) {
      toast(error.message, { type: "error", duration: 4200 });
      return;
    }
    toast(error?.message || "Что-то пошло не так. Попробуй ещё раз.", {
      type: "error",
    });
  }

  function openSheet(html) {
    state.sheet = html;
    if (!$modal) return;
    $modal.innerHTML = `<div class="backdrop" data-act="sheet:close"></div><div class="sheet" role="dialog" aria-modal="true">${html}</div>`;
    $modal.classList.add("open");
    document.body.classList.add("locked");
  }

  function closeSheet() {
    state.sheet = null;
    if (!$modal) return;
    $modal.classList.remove("open");
    $modal.innerHTML = "";
    document.body.classList.remove("locked");
  }

  function sheetHandle() {
    return '<div class="sheet-handle"></div>';
  }

  function render() {
    if (!state.boot) return;
    const animate = state.lastView !== state.view;
    let html = "";
    switch (state.view) {
      case "home":
        html = homeView();
        break;
      case "dictionary":
        html = dictionaryView();
        break;
      case "progress":
        html = progressView();
        break;
      case "settings":
        html = settingsView();
        break;
      case "learn":
        html = learnView();
        break;
      case "quiz":
        html = quizView();
        break;
      case "learn-summary":
        html = learnSummaryView();
        break;
      case "quiz-summary":
        html = quizSummaryView();
        break;
      default:
        html = homeView();
    }
    $screen.innerHTML = html;
    $screen.classList.toggle("enter", animate);
    state.lastView = state.view;
    renderTabbar();
    document.body.classList.toggle("in-session", !isTab());
    syncTelegramChrome();
  }

  function renderTabbar() {
    if (!isTab()) {
      $tabbar.hidden = true;
      $tabbar.innerHTML = "";
      return;
    }
    $tabbar.hidden = false;
    $tabbar.innerHTML = TABS.map(
      (tab) => `
      <button class="tab ${state.view === tab.id ? "active" : ""}" data-act="tab:${tab.id}" aria-label="${esc(tab.label)}">
        <span class="tab-ico">${icon(tab.icon)}</span>
        <span>${esc(tab.label)}</span>
      </button>`
    ).join("");
  }

  function navigate(tab, options = {}) {
    const { scroll = true } = options;
    if (!TAB_VIEWS.has(tab)) return;
    if (state.sheet) closeSheet();
    const changed = state.view !== tab;
    state.view = tab;
    if (changed && scroll) window.scrollTo(0, 0);
    render();
    if (tab === "dictionary") ensureDictionary();
    if (tab === "home" || tab === "progress" || tab === "settings") {
      refreshBoot();
    }
  }

  let bootRequest = null;

  function refreshBoot() {
    if (bootRequest) return bootRequest;
    bootRequest = api("/api/bootstrap")
      .then((data) => {
        state.boot = data;
        if (isTab()) render();
      })
      .catch((error) => {
        console.warn("bootstrap refresh:", error);
      })
      .finally(() => {
        bootRequest = null;
      });
    return bootRequest;
  }

  // ---------------------------------------------------------------- home

  function bestLevel() {
    const overview = state.boot?.overview || {};
    let best = null;
    for (const level of LEVELS) {
      const item = overview[level] || {};
      if (
        (item.due || 0) > 0 &&
        (!best || (item.due || 0) > (overview[best]?.due || 0))
      ) {
        best = level;
      }
    }
    if (best) return best;
    for (const level of LEVELS) {
      if ((overview[level]?.new_available || 0) > 0) return level;
    }
    return "A1";
  }

  function homeCta() {
    const boot = state.boot;
    if (boot.due_total > 0) {
      return {
        act: `learn:start:${bestLevel()}`,
        title: "Продолжить",
        sub: `${boot.due_total} ${plural(boot.due_total, ["слово", "слова", "слов"])} к повторению`,
        icon: "play",
        cls: "fill",
      };
    }
    if (boot.new_today > 0) {
      return {
        act: `learn:start:${bestLevel()}`,
        title: "Начать урок",
        sub: `${boot.new_today} ${plural(boot.new_today, ["новое слово", "новых слова", "новых слов"])} сегодня`,
        icon: "sparkles",
        cls: "",
      };
    }
    return {
      act: "quiz:pick",
      title: "Проверить себя",
      sub: "Повторений нет — попробуй тест",
      icon: "target",
      cls: "",
    };
  }

  function homeView() {
    const boot = state.boot;
    const user = boot.user;
    const cta = homeCta();
    const reviews = boot.today?.reviews || 0;
    const goal = user.daily_goal || 20;
    const goalPct = percent(reviews, goal);
    const word = boot.word_of_day;

    const levelCards = LEVELS.map((level) => {
      const item = boot.overview?.[level] || {};
      const pct = item.percent || 0;
      const meta = item.due
        ? `${item.due} к повторению`
        : item.new_available
          ? `${item.new_available} новых`
          : `${item.seen || 0} из ${item.total || 0}`;
      return `
        <button class="level-card" style="--lv:${LEVEL_COLORS[level]}" data-act="level:open:${level}">
          <span class="lvl-top">
            ${levelBadge(level)}
            <span class="lvl-count">${wordCount(item.total || 0)}</span>
          </span>
          <h3>${esc(level)} · ${esc(levelName(level))}</h3>
          <div class="lvl-name">${esc(meta)}</div>
          <div class="lvl-pct"><span>Прогресс</span><b>${pct}%</b></div>
          ${track(pct)}
        </button>`;
    }).join("");

    return `
      <div class="greet">
        <div class="greet-date">${esc(dateLabel())}</div>
        <h1>${esc(greeting())}, ${esc(user.first_name || "друг")} <span aria-hidden="true">👋</span></h1>
        <p>Немецкий каждый день — по чуть-чуть и с удовольствием.</p>
      </div>

      <section class="hero">
        <div class="hero-art" aria-hidden="true">
          <span class="aa">Aa</span>
          <span class="hero-pill p1">der Apfel</span>
          <span class="hero-pill p2">die Reise</span>
          <span class="hero-pill p3">lernen</span>
        </div>
        <div class="hero-badge">🇩🇪 Wortschatz</div>
        <div class="hero-copy">
          <h2>Немецкий<br>без зубрёжки</h2>
          <p>Карточки, интервальные повторения и короткие тесты по уровням A1–C1.</p>
        </div>
        <button class="hero-cta" data-act="${cta.act}">
          <span class="play">${icon(cta.icon, cta.cls)}</span>
          <span class="hero-cta-text">
            <b>${esc(cta.title)}</b>
            <small>${esc(cta.sub)}</small>
          </span>
          <span class="chev">${icon("chevron-right")}</span>
        </button>
      </section>

      <div class="stats">
        <div class="stat flame">
          <span class="stat-ico">${icon("flame", "fill")}</span>
          <b>${user.streak || 0}</b>
          <span>${esc(dayCount(user.streak || 0))} подряд</span>
        </div>
        <div class="stat star">
          <span class="stat-ico">${icon("star", "fill")}</span>
          <b>${user.xp || 0}</b>
          <span>XP всего</span>
        </div>
        <div class="stat repeat">
          <span class="stat-ico">${icon("repeat")}</span>
          <b>${boot.due_total || 0}</b>
          <span>к повторению</span>
        </div>
      </div>

      <div class="goal ${goalPct >= 100 ? "done" : ""}">
        <div class="goal-top">
          <span>🎯 Цель на сегодня</span>
          <b>${reviews} / ${goal}</b>
        </div>
        ${track(goalPct, goalPct >= 100 ? "green" : "")}
        <div class="goal-meta">
          <span>${goalPct >= 100 ? "Цель выполнена — отличная работа!" : `Осталось ${Math.max(0, goal - reviews)} ${plural(Math.max(0, goal - reviews), ["повторение", "повторения", "повторений"])}`}</span>
          <span>Новых: ${boot.today?.new_words || 0} / ${user.new_limit}</span>
        </div>
      </div>

      <div class="sec">
        <h2>Уровни</h2>
        <button class="sec-link" data-act="tab:dictionary">Словарь ${icon("chevron-right")}</button>
      </div>
      <div class="hscroll">${levelCards}</div>

      ${
        word
          ? `
      <div class="sec">
        <h2>Слово дня</h2>
        <button class="sec-link" data-act="word:open" data-id="${word.id}">Подробнее ${icon("chevron-right")}</button>
      </div>
      <div class="wod">
        <div class="wod-top">
          <span class="wod-tag">${esc(word.level)} · ${esc(statusOf(word).label)}</span>
          <button class="speak-btn" data-act="speak" data-text="${esc(word.de)}" aria-label="Произнести слово">
            ${icon("speaker")}
          </button>
        </div>
        <h3>${esc(word.de)}</h3>
        <div class="wod-ru">${esc(word.ru)}</div>
        <div class="wod-meta">
          ${word.pos_label ? `<span class="meta-chip">${esc(word.pos_label)}</span>` : ""}
          ${word.extra ? `<span class="meta-chip">${esc(word.extra)}</span>` : ""}
        </div>
        ${word.example_de ? `<div class="wod-example">${esc(word.example_de)}</div>` : ""}
      </div>`
          : ""
      }

      <div class="sec">
        <h2>Быстрые действия</h2>
      </div>
      <div class="quick">
        <button class="quick-card" data-act="quiz:pick">
          <span class="qico">${icon("target")}</span>
          <span><b>Тест</b><small>10 вопросов</small></span>
        </button>
        <button class="quick-card" data-act="add:open">
          <span class="qico">${icon("plus")}</span>
          <span><b>Добавить слово</b><small>с автопереводом</small></span>
        </button>
        <button class="quick-card" data-act="tab:dictionary">
          <span class="qico">${icon("book")}</span>
          <span><b>Словарь</b><small>${wordCount(boot.total_words || 0)}</small></span>
        </button>
        <button class="quick-card" data-act="tab:progress">
          <span class="qico">${icon("chart")}</span>
          <span><b>Прогресс</b><small>точность ${boot.accuracy || 0}%</small></span>
        </button>
      </div>
    `;
  }

  // ---------------------------------------------------------------- dictionary

  function filteredWords() {
    const dictionary = state.dictionary || [];
    const query = state.query.trim().toLowerCase();
    return dictionary.filter((word) => {
      if (state.filter === "mine" && !word.custom) return false;
      if (LEVELS.includes(state.filter) && word.level !== state.filter) {
        return false;
      }
      if (!query) return true;
      return (
        String(word.de).toLowerCase().includes(query) ||
        String(word.ru).toLowerCase().includes(query)
      );
    });
  }

  function dictionaryListHtml() {
    if (state.dictLoading && !state.dictionary) {
      return Array.from({ length: 7 })
        .map(
          () => `
        <div class="sk-row">
          <div class="sk" style="width:40px;height:40px;border-radius:13px"></div>
          <div style="flex:1">
            <div class="sk" style="width:55%;height:12px;margin-bottom:6px"></div>
            <div class="sk" style="width:38%;height:10px"></div>
          </div>
        </div>`
        )
        .join("");
    }
    if (state.dictError) {
      return `<div class="empty"><div class="empty-ico">⚠️</div><h2>Не удалось загрузить</h2><p>${esc(state.dictError)}</p><button class="btn btn-ghost" data-act="dict:reload">${icon("refresh")} Повторить</button></div>`;
    }
    const words = filteredWords();
    if (!words.length) {
      const title = state.query ? "Ничего не найдено" : "Здесь пока пусто";
      const text = state.query
        ? "Попробуй другое слово или сбрось фильтр."
        : "Добавь своё слово — бот подберёт перевод автоматически.";
      return `<div class="empty"><div class="empty-ico">🔍</div><h2>${title}</h2><p>${text}</p><button class="btn btn-primary" data-act="add:open">${icon("plus")} Добавить слово</button></div>`;
    }
    return words
      .map((word) => {
        const status = statusOf(word);
        return `
        <button class="word-row" data-act="word:open" data-id="${word.id}">
          ${levelBadge(word.level)}
          <span class="word-main">
            <span class="word-de">${esc(word.de)}</span>
            <span class="word-ru">${esc(word.ru)}</span>
          </span>
          <span class="word-side">
            ${word.custom ? '<span class="mine-tag">моё</span>' : `<span class="status-dot ${status.cls}">${esc(status.label)}</span>`}
          </span>
        </button>`;
      })
      .join("");
  }

  function dictionarySummaryHtml() {
    const words = filteredWords();
    const total = state.dictionary?.length || 0;
    return `<span>${words.length}${total ? ` из ${total}` : ""} ${plural(words.length, ["слово", "слова", "слов"])}</span><span>${state.boot?.custom_count ? `Своих: ${state.boot.custom_count}` : "Свои слова: добавляй любые"}</span>`;
  }

  function dictionaryView() {
    const boot = state.boot;
    const filters = [
      { id: "all", label: "Все" },
      ...LEVELS.map((level) => ({ id: level, label: level })),
      { id: "mine", label: "Мои" },
    ];
    return `
      <div class="top">
        <div>
          <h1>Словарь</h1>
          <p>${wordCount(boot.total_words || 0)} · ${boot.custom_count || 0} ${plural(boot.custom_count || 0, ["своё", "своих", "своих"])}</p>
        </div>
        <button class="icon-btn accent" data-act="add:open" aria-label="Добавить слово">${icon("plus")}</button>
      </div>

      <div class="search">
        ${icon("search")}
        <input id="dict-search" type="search" inputmode="search" autocomplete="off" placeholder="Найти слово или перевод" value="${esc(state.query)}">
        ${
          state.query
            ? `<button class="search-clear" data-act="dict:clear" aria-label="Очистить">${icon("close", "sm")}</button>`
            : ""
        }
      </div>

      <div class="chips">
        ${filters
          .map(
            (filter) =>
              `<button class="chip ${state.filter === filter.id ? "on" : ""}" data-act="dict:filter:${filter.id}">${esc(filter.label)}</button>`
          )
          .join("")}
      </div>

      <div class="dict-summary" id="dict-summary">${dictionarySummaryHtml()}</div>
      <div class="dict-list" id="dict-list">${dictionaryListHtml()}</div>
      ${
        boot.custom_count
          ? `<div class="dict-custom">Свои слова помечены значком «моё». Нажми на слово, чтобы посмотреть детали или удалить его.</div>`
          : `<div class="dict-custom">Свои слова можно добавлять с автопереводом — они сразу попадут в уроки и тесты.</div>`
      }
    `;
  }

  function ensureDictionary(force = false) {
    if (state.dictLoading) return;
    if (state.dictionary && !force) return;
    state.dictLoading = true;
    state.dictError = "";
    if (state.view === "dictionary") render();
    api("/api/dictionary")
      .then((data) => {
        state.dictionary = Array.isArray(data.words) ? data.words : [];
        state.boot.custom_count = data.custom_count ?? state.boot.custom_count;
        state.boot.total_words = data.total ?? state.dictionary.length;
      })
      .catch((error) => {
        state.dictError = error.message || "Не удалось загрузить словарь.";
      })
      .finally(() => {
        state.dictLoading = false;
        if (state.view === "dictionary") render();
      });
  }

  function updateDictionaryList() {
    const list = document.getElementById("dict-list");
    const summary = document.getElementById("dict-summary");
    if (list) list.innerHTML = dictionaryListHtml();
    if (summary) summary.innerHTML = dictionarySummaryHtml();
  }

  // ---------------------------------------------------------------- word details

  function openWordSheet(word) {
    if (!word) return;
    const status = statusOf(word);
    const canDelete = Boolean(word.custom);
    openSheet(`
      ${sheetHandle()}
      <div class="word-detail">
        <div class="word-detail-top">
          <div>
            <div class="meta-chips" style="margin:0 0 10px">
              <span class="meta-chip">${esc(word.level)} · ${esc(levelName(word.level))}</span>
              ${!canDelete ? `<span class="status-dot ${status.cls}">${esc(status.label)}</span>` : '<span class="mine-tag">моё слово</span>'}
            </div>
            <h2>${esc(word.de)}</h2>
            <div class="wd-ru">${esc(word.ru)}</div>
            <div class="meta-chips">
              ${word.pos_label ? `<span class="meta-chip">${esc(word.pos_label)}</span>` : ""}
              ${word.extra ? `<span class="meta-chip">${esc(word.extra)}</span>` : ""}
              ${word.custom ? `<span class="meta-chip">добавлено тобой</span>` : ""}
            </div>
          </div>
          <button class="speak-btn" data-act="speak" data-text="${esc(word.de)}" aria-label="Произнести">${icon("speaker")}</button>
        </div>
        ${word.example_de ? `<div class="example-box">${esc(word.example_de)}</div>` : ""}
        <div class="word-detail-actions">
          <button class="btn btn-primary" data-act="speak" data-text="${esc(word.de)}">${icon("speaker")} Произнести</button>
          ${canDelete ? `<button class="icon-btn" data-act="word:delete" data-id="${word.id}" aria-label="Удалить слово">${icon("trash")}</button>` : ""}
        </div>
        <button class="link-btn" data-act="sheet:close">Закрыть</button>
      </div>
    `);
  }

  // ---------------------------------------------------------------- progress

  function weekChart() {
    const week = state.boot.week || [];
    const max = Math.max(1, ...week.map((day) => Number(day.reviews) || 0));
    return week
      .map((day) => {
        const reviews = Number(day.reviews) || 0;
        const height = reviews ? Math.max(6, Math.round((reviews / max) * 78)) : 4;
        return `
          <div class="week-col ${day.is_today ? "today" : ""} ${reviews ? "" : "zero"}">
            <span class="week-count">${reviews || ""}</span>
            <div class="week-bar-wrap"><div class="week-bar" style="height:${height}px"></div></div>
            <span class="week-label">${esc(day.label)}</span>
          </div>`;
      })
      .join("");
  }

  function progressView() {
    const boot = state.boot;
    const overall = boot.overall || {};
    const pct = overall.percent || 0;
    const weekTotal = (boot.week || []).reduce(
      (sum, day) => sum + (Number(day.reviews) || 0),
      0
    );

    const levelRows = LEVELS.map((level) => {
      const item = boot.overview?.[level] || {};
      const itemPct = item.percent || 0;
      return `
        <div class="level-progress">
          ${levelBadge(level)}
          <div class="lp-main">
            <div class="lp-top"><b>${esc(level)} · ${esc(levelName(level))}</b><span>${itemPct}%</span></div>
            ${track(itemPct)}
            <div class="lp-meta">${item.seen || 0} из ${item.total || 0} начато · ${item.mastered || 0} выучено${item.due ? ` · ${item.due} к повторению` : ""}</div>
          </div>
        </div>`;
    }).join("");

    return `
      <div class="top">
        <div>
          <h1>Прогресс</h1>
          <p>Твоя статистика и путь по уровням</p>
        </div>
        <div class="icon-btn" aria-hidden="true">${icon("chart")}</div>
      </div>

      <div class="progress-hero">
        <div class="ring" style="--p:${pct}"><b>${pct}<small>%</small></b></div>
        <div class="progress-copy">
          <h2>Общий прогресс</h2>
          <p>${overall.seen || 0} из ${overall.total || 0} слов начато. Выучено наизусть: ${overall.mastered || 0}.</p>
          <div class="pct-line">${pct >= 100 ? "Весь словарь пройден 🎉" : `Осталось ${Math.max(0, (overall.total || 0) - (overall.seen || 0))} ${plural(Math.max(0, (overall.total || 0) - (overall.seen || 0)), ["слово", "слова", "слов"])} начать`}</div>
        </div>
      </div>

      <div class="mini-stats">
        <div class="mini-stat"><span class="qico">${icon("star", "fill")}</span><span><b>${boot.user.xp || 0}</b><span>XP всего</span></span></div>
        <div class="mini-stat"><span class="qico">${icon("flame", "fill")}</span><span><b>${boot.user.streak || 0}</b><span>${esc(dayCount(boot.user.streak || 0))} подряд</span></span></div>
        <div class="mini-stat"><span class="qico">${icon("target")}</span><span><b>${boot.accuracy || 0}%</b><span>точность ответов</span></span></div>
        <div class="mini-stat"><span class="qico">${icon("repeat")}</span><span><b>${boot.due_total || 0}</b><span>к повторению</span></span></div>
      </div>

      <div class="sec"><h2>Эта неделя</h2><span class="sec-link">${weekTotal} ${plural(weekTotal, ["повторение", "повторения", "повторений"])}</span></div>
      <div class="week-card">
        <div class="week-chart">${weekChart()}</div>
        <div class="week-legend"><span>Лучшая серия: ${boot.user.best_streak || 0} ${plural(boot.user.best_streak || 0, ["день", "дня", "дней"])}</span><span>Сегодня: ${boot.today?.reviews || 0}</span></div>
      </div>

      <div class="sec"><h2>По уровням</h2></div>
      <div class="level-progress-list">${levelRows}</div>

      <button class="btn btn-primary btn-block mt-16" data-act="home:continue">${icon("play", "fill")} Продолжить учить</button>
    `;
  }

  // ---------------------------------------------------------------- settings

  function settingsView() {
    const boot = state.boot;
    const user = boot.user;
    const reminders = [
      { id: "09:00", label: "09:00" },
      { id: "12:00", label: "12:00" },
      { id: "18:00", label: "18:00" },
      { id: "20:00", label: "20:00" },
      { id: "off", label: "Выкл" },
    ];
    return `
      <div class="top">
        <div>
          <h1>Настройки</h1>
          <p>Подстрой обучение под себя</p>
        </div>
        <div class="icon-btn" aria-hidden="true">${icon("settings")}</div>
      </div>

      <div class="profile">
        <div class="avatar">${initialOf(user)}</div>
        <div class="profile-copy">
          <h2>${esc(user.first_name || "друг")}</h2>
          <p>${user.username ? "@" + esc(user.username) : "Telegram Mini App"}</p>
          <div class="profile-badges">
            <span class="p-badge">${icon("flame", "fill xs")} ${user.streak || 0} ${plural(user.streak || 0, ["день", "дня", "дней"])}</span>
            <span class="p-badge">${icon("star", "fill xs")} ${user.xp || 0} XP</span>
          </div>
        </div>
      </div>

      <div class="panel">
        <h2 class="panel-title">${icon("book")} Обучение</h2>

        <div class="setting">
          <div class="setting-label"><span>Цель дня</span><b>${user.daily_goal} повторений</b></div>
          <div class="chips wrap">
            ${[10, 20, 30, 50]
              .map(
                (value) =>
                  `<button class="chip ${user.daily_goal === value ? "on" : ""}" data-act="settings:goal:${value}">${value}</button>`
              )
              .join("")}
          </div>
        </div>

        <div class="setting">
          <div class="setting-label"><span>Новых слов в день</span><b>${user.new_limit}</b></div>
          <div class="chips wrap">
            ${[3, 5, 10]
              .map(
                (value) =>
                  `<button class="chip ${user.new_limit === value ? "on" : ""}" data-act="settings:new:${value}">${value}</button>`
              )
              .join("")}
          </div>
        </div>

        <div class="setting">
          <div class="setting-label"><span>Направление</span><b>${esc(directionLabel(user.direction))}</b></div>
          <div class="seg">
            <button class="${user.direction === "de_ru" ? "on" : ""}" data-act="settings:dir:de_ru">DE → RU</button>
            <button class="${user.direction === "ru_de" ? "on" : ""}" data-act="settings:dir:ru_de">RU → DE</button>
            <button class="${user.direction === "mix" ? "on" : ""}" data-act="settings:dir:mix">Микс</button>
          </div>
        </div>

        <div class="setting">
          <div class="setting-label"><span>Напоминание</span><b>${user.reminder_time ? user.reminder_time : "выключено"}</b></div>
          <div class="chips wrap">
            ${reminders
              .map((item) => {
                const selected =
                  item.id === "off"
                    ? !user.reminder_time
                    : user.reminder_time === item.id;
                return `<button class="chip ${selected ? "on" : ""}" data-act="settings:rem:${item.id}">${item.label}</button>`;
              })
              .join("")}
          </div>
        </div>
      </div>

      <div class="panel">
        <h2 class="panel-title">${icon("layers")} Слова</h2>
        <div class="btn-row">
          <button class="btn btn-ghost" data-act="add:open">${icon("plus")} Добавить</button>
          <button class="btn btn-ghost" data-act="dict:mine">${icon("book")} Мои слова</button>
        </div>
      </div>

      <div class="panel">
        <h2 class="panel-title">${icon("refresh")} Данные</h2>
        <p class="sheet-sub" style="margin-bottom:12px">Сброс удалит историю повторений, серию и XP. Свои слова останутся.</p>
        <button class="btn btn-danger btn-block" data-act="reset:ask">${icon("trash")} Сбросить прогресс</button>
      </div>

      <div class="settings-footer">
        <b>Wortschatz</b> · немецкий по уровням A1–C1<br>
        ${boot.total_words || 0} слов · ${boot.custom_count || 0} своих · Telegram Mini App
      </div>
    `;
  }

  // ---------------------------------------------------------------- sessions

  function sessionTop(level, kind, index, total, xp) {
    const pct = total ? Math.round((index / total) * 100) : 0;
    return `
      <div class="session-top">
        <button class="icon-btn" data-act="session:exit" aria-label="Закрыть">${icon("close")}</button>
        <div class="session-title"><b>${esc(level)} · ${esc(kind)}</b><small>${index} из ${total}</small></div>
        <div class="session-count">${index} / ${total}</div>
      </div>
      <div class="session-bar">
        ${track(pct)}
        <span class="xp-pill">${icon("star", "fill")} ${xp} XP</span>
      </div>
    `;
  }

  function wordMeta(word) {
    const parts = [];
    if (word.pos_label) parts.push(word.pos_label);
    if (word.extra) parts.push(word.extra);
    return parts.length
      ? parts.map((part) => `<span class="meta-chip">${esc(part)}</span>`).join("")
      : "";
  }

  function learnView() {
    const session = state.learn;
    if (!session || !session.card) {
      return `<div class="empty"><div class="empty-ico">📚</div><h2>Урок не начат</h2><p>Вернись на главную и выбери уровень.</p><button class="btn btn-primary" data-act="summary:home">На главную</button></div>`;
    }
    const card = session.card;
    const direction = card.direction || "de_ru";
    const front = direction === "de_ru" ? card.de : card.ru;
    const back = direction === "de_ru" ? card.ru : card.de;
    const frontLabel = direction === "de_ru" ? "Немецкое слово" : "Перевод";
    const backLabel = direction === "de_ru" ? "Перевод" : "Немецкое слово";
    const hint =
      direction === "de_ru" ? "Вспомни перевод" : "Вспомни немецкое слово";

    return `
      <div class="screen">
        ${sessionTop(session.level, "Учёба", session.index + 1, session.total, session.xp)}
        <section class="learn-card">
          <span class="learn-kicker">${esc(card.level)} · ${card.is_new ? "Новое слово" : "Повторение"}</span>
          <div class="learn-word">${esc(front)}</div>
          <div class="learn-meta">${wordMeta(card)}</div>
          ${
            session.revealed
              ? `
            <div class="learn-answer" style="width:100%">
              <div class="learn-translation">${esc(back)}</div>
              <div class="learn-meta"><span class="meta-chip">${esc(backLabel)}</span></div>
              ${card.example_de ? `<div class="learn-example">${esc(card.example_de)}</div>` : ""}
            </div>`
              : `<div class="learn-hint">${esc(hint)} и нажми «Показать ответ»</div>
                 <button class="btn btn-ghost mt-16" data-act="learn:reveal">${icon("eye")} Показать ответ</button>`
          }
        </section>
        ${
          session.revealed
            ? `<div class="session-actions rate-row">
                <button class="rate rate-0" data-act="learn:rate:0"><small>Не помню</small><b>Не знал</b><small>1 XP</small></button>
                <button class="rate rate-1" data-act="learn:rate:1"><small>С трудом</small><b>Трудно</b><small>2 XP</small></button>
                <button class="rate rate-2" data-act="learn:rate:2"><small>Уверенно</small><b>Знаю</b><small>3 XP</small></button>
              </div>`
            : `<div class="session-actions">
                <button class="btn btn-primary btn-block" data-act="learn:reveal">${icon("eye")} Показать ответ</button>
              </div>`
        }
        <button class="link-btn" data-act="session:exit">Завершить урок</button>
      </div>
    `;
  }

  function quizView() {
    const session = state.quiz;
    if (!session || !session.question) {
      return `<div class="empty"><div class="empty-ico">🎯</div><h2>Тест не начат</h2><p>Вернись на главную и выбери уровень.</p><button class="btn btn-primary" data-act="summary:home">На главную</button></div>`;
    }
    const question = session.question;
    const feedback = session.feedback;
    const answered = Boolean(feedback);
    const direction = question.direction || "de_ru";
    const kicker = direction === "de_ru" ? "Выбери перевод" : "Выбери слово";
    const index = (feedback ? feedback.index : question.index) + 1;
    const total = feedback ? feedback.total : question.total;
    const xp = feedback ? feedback.xp : question.xp;

    const options = question.options
      .map((option, optionIndex) => {
        let cls = "";
        if (answered) {
          if (optionIndex === feedback.correct_index) cls = "correct";
          else if (optionIndex === feedback.chosen) cls = "wrong";
          else cls = "dim";
        }
        const letter = String.fromCharCode(65 + optionIndex);
        return `
          <button class="option ${cls}" ${answered ? "disabled" : ""} data-act="quiz:answer:${optionIndex}">
            <span class="key">${letter}</span>
            <span>${esc(option)}</span>
          </button>`;
      })
      .join("");

    return `
      <div class="screen">
        ${sessionTop(session.level, "Тест", index, total, xp)}
        <section class="quiz-question">
          <div class="quiz-kicker">${esc(kicker)}</div>
          <div class="quiz-prompt">${esc(question.prompt)}</div>
          <div class="quiz-meta">${question.pos_label ? esc(question.pos_label) : "&nbsp;"}</div>
        </section>
        <div class="options">${options}</div>
        ${
          feedback
            ? `<div class="feedback ${feedback.correct ? "ok" : "bad"}">
                <span class="fb-ico">${icon(feedback.correct ? "check-circle" : "x-circle")}</span>
                <div>
                  <b>${feedback.correct ? "Верно!" : "Почти получилось"}</b>
                  <p>${
                    feedback.correct
                      ? "Так держать — слово станет крепче."
                      : `Правильный ответ: <b>${esc(feedback.correct_answer)}</b>`
                  }</p>
                </div>
                <span class="fb-xp">+${feedback.xp_gain || 0} XP</span>
              </div>
              <div class="session-actions">
                <button class="btn btn-primary btn-block" data-act="quiz:next">${feedback.last ? "Итоги" : "Дальше"} ${icon("arrow-right")}</button>
              </div>`
            : ""
        }
        <button class="link-btn" data-act="session:exit">Завершить тест</button>
      </div>
    `;
  }

  function learnSummaryView() {
    const summary = state.learnSummary;
    if (!summary) return "";
    const pct = summary.percent || 0;
    const emoji = pct >= 80 ? "🎉" : pct >= 50 ? "💪" : "📚";
    const title =
      pct >= 80
        ? "Отличная работа!"
        : pct >= 50
          ? "Хороший темп!"
          : "Главное — практика";
    const text =
      pct >= 80
        ? `Ты уверенно знаешь слова уровня ${summary.level}. Продолжай в том же духе.`
        : pct >= 50
          ? `Больше половины слов уже даются легко. Ещё пара подходов — и будет отлично.`
          : `Сложные слова вернутся в повторение. Отдохни и возвращайся — прогресс никуда не денется.`;
    return `
      <div class="screen">
        <div class="summary">
          <div class="summary-ring" style="--p:${pct}">
            <span class="sr-inner">
              <span class="sr-emoji">${emoji}</span>
              <b>${pct}%</b>
              <small>хорошо</small>
            </span>
          </div>
          <h1>${esc(title)}</h1>
          <p>${esc(text)}</p>
          <div class="summary-stats">
            <div class="summary-stat"><b>+${summary.xp || 0}</b><span>XP за урок</span></div>
            <div class="summary-stat"><b>${summary.good || 0} / ${summary.total || 0}</b><span>знаю</span></div>
            <div class="summary-stat"><b>${summary.due_now || 0}</b><span>к повторению</span></div>
          </div>
          <div class="summary-actions">
            <button class="btn btn-primary btn-block" data-act="again:learn">${icon("repeat")} Ещё урок</button>
            <button class="btn btn-ghost btn-block" data-act="quiz:start:${summary.level}">${icon("target")} Тест по уровню</button>
            <button class="link-btn" data-act="summary:home">На главную</button>
          </div>
        </div>
      </div>
    `;
  }

  function quizSummaryView() {
    const summary = state.quizSummary;
    if (!summary) return "";
    const pct = summary.percent || 0;
    const emoji = pct >= 80 ? "🏆" : pct >= 50 ? "🎯" : "📚";
    const title =
      pct >= 80
        ? "Блестящий результат!"
        : pct >= 50
          ? "Есть над чем поработать"
          : "Тест — это тренировка";
    const text =
      pct >= 80
        ? "Узнавание слов на высоте. Загляни в словарь, чтобы закрепить редкие слова."
        : pct >= 50
          ? "Половина пути пройдена. Повтори ошибки в уроке — и результат вырастет."
          : "Ошибки помогают запомнить лучше. Пройди урок по уровню и возвращайся.";
    return `
      <div class="screen">
        <div class="summary">
          <div class="summary-ring" style="--p:${pct}">
            <span class="sr-inner">
              <span class="sr-emoji">${emoji}</span>
              <b>${pct}%</b>
              <small>верно</small>
            </span>
          </div>
          <h1>${esc(title)}</h1>
          <p>${esc(text)}</p>
          <div class="summary-stats">
            <div class="summary-stat"><b>+${summary.xp || 0}</b><span>XP за тест</span></div>
            <div class="summary-stat"><b>${summary.score || 0} / ${summary.total || 0}</b><span>верно</span></div>
            <div class="summary-stat"><b>${summary.streak || 0}</b><span>${esc(dayCount(summary.streak || 0))} серия</span></div>
          </div>
          <div class="summary-actions">
            <button class="btn btn-primary btn-block" data-act="again:quiz">${icon("repeat")} Ещё тест</button>
            <button class="btn btn-ghost btn-block" data-act="learn:start:${summary.level}">${icon("book")} Учить слова</button>
            <button class="link-btn" data-act="summary:home">На главную</button>
          </div>
        </div>
      </div>
    `;
  }

  // ---------------------------------------------------------------- flows

  function openLevelSheet(level, mode = "learn") {
    const item = state.boot?.overview?.[level] || {};
    openSheet(`
      ${sheetHandle()}
      <div class="sheet-head">
        ${levelBadge(level, "lg")}
        <div>
          <h2>${esc(level)} · ${esc(levelName(level))}</h2>
          <p>${wordCount(item.total || 0)} · ${item.seen || 0} начато</p>
        </div>
      </div>
      <div class="level-metrics">
        <div class="level-metric"><b>${item.due || 0}</b><span>к повторению</span></div>
        <div class="level-metric"><b>${item.new_available || 0}</b><span>новых</span></div>
        <div class="level-metric"><b>${item.mastered || 0}</b><span>выучено</span></div>
      </div>
      <div class="sheet-actions">
        <button class="btn btn-primary btn-block" data-act="learn:start:${level}">${icon("play", "fill")} Учить слова</button>
        <button class="btn btn-ghost btn-block" data-act="quiz:start:${level}">${icon("target")} Пройти тест</button>
        <button class="link-btn" data-act="dict:level:${level}">Слова уровня ${esc(level)} ${icon("chevron-right")}</button>
      </div>
    `);
  }

  function openQuizPicker() {
    const rows = LEVELS.map((level) => {
      const item = state.boot?.overview?.[level] || {};
      const meta = item.due
        ? `${item.due} к повторению`
        : item.new_available
          ? `${item.new_available} новых`
          : `${item.total || 0} слов`;
      return `
        <button class="pick-row" data-act="quiz:start:${level}">
          ${levelBadge(level)}
          <span class="pick-main"><b>${esc(level)} · ${esc(levelName(level))}</b><small>${esc(meta)}</small></span>
          ${icon("chevron-right")}
        </button>`;
    }).join("");
    openSheet(`
      ${sheetHandle()}
      <h2 class="sheet-title">Тест по уровню</h2>
      <p class="sheet-sub">10 вопросов с вариантами ответов. Тест тренирует узнавание, но не меняет график повторений.</p>
      <div class="pick-list">${rows}</div>
    `);
  }

  function openEmptyLearn(data) {
    const next = data.next_due?.label
      ? `Следующее повторение — ${data.next_due.label}.`
      : "";
    openSheet(`
      ${sheetHandle()}
      <div class="empty" style="padding:16px 4px 8px">
        <div class="empty-ico">${data.new_left === 0 ? "🌙" : "✅"}</div>
        <h2>${data.new_left === 0 ? "Лимит новых слов на сегодня" : "Пока нечего учить"}</h2>
        <p>${esc(data.reason || "Все слова на сегодня уже повторены.")} ${esc(next)}</p>
        <div class="summary-actions" style="width:100%">
          <button class="btn btn-primary btn-block" data-act="quiz:pick">${icon("target")} Пройти тест</button>
          <button class="btn btn-ghost btn-block" data-act="tab:settings">${icon("settings")} Настроить лимит</button>
          <button class="link-btn" data-act="sheet:close">Закрыть</button>
        </div>
      </div>
    `);
  }

  function openResetConfirm() {
    openSheet(`
      ${sheetHandle()}
      <div class="confirm-icon">⚠️</div>
      <h2 class="confirm-title">Сбросить прогресс?</h2>
      <p class="confirm-text">Удалятся все повторения, серия, XP и статистика. Свои слова останутся в словаре. Это действие нельзя отменить.</p>
      <div class="form-actions">
        <button class="btn btn-danger btn-block" data-act="reset:confirm">${icon("trash")} Да, сбросить</button>
        <button class="btn btn-ghost btn-block" data-act="sheet:close">Отмена</button>
      </div>
    `);
  }

  function confirmExitSession() {
    const isQuiz = state.view === "quiz";
    openSheet(`
      ${sheetHandle()}
      <div class="confirm-icon">${isQuiz ? "🎯" : "📚"}</div>
      <h2 class="confirm-title">Выйти из ${isQuiz ? "теста" : "урока"}?</h2>
      <p class="confirm-text">${isQuiz ? "Ответы уже сохранены, но текущий тест начнётся заново." : "Оценки уже сохранены. Незавершённые карточки вернутся позже."}</p>
      <div class="form-actions">
        <button class="btn btn-primary btn-block" data-act="sheet:close">Продолжить</button>
        <button class="btn btn-ghost btn-block" data-act="session:leave">Выйти</button>
      </div>
    `);
  }

  function openAddSheet() {
    state.add = {
      de: "",
      ru: "",
      level: LEVELS.includes(state.filter) ? state.filter : "A1",
      pos: "other",
      posLabel: "",
      note: "",
      noteError: false,
      translating: false,
      saving: false,
    };
    renderAddSheet();
  }

  function addSheetHtml() {
    const add = state.add;
    return `
      ${sheetHandle()}
      <h2 class="sheet-title">Новое слово</h2>
      <p class="sheet-sub">Введи немецкое слово — перевод подберётся автоматически. Потом его можно поправить.</p>
      <div class="field">
        <label for="add-de">Немецкое слово <span>🇩🇪</span></label>
        <div class="input-row">
          <input class="input" id="add-de" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="der Apfel" value="${esc(add.de)}">
          <button class="btn btn-ghost" data-act="add:translate" ${add.translating ? "disabled" : ""}>
            ${add.translating ? '<span class="spinner"></span>' : "Перевести"}
          </button>
        </div>
        <div class="hint">Артикль можно писать вместе со словом: der, die, das.</div>
      </div>
      <div class="field">
        <label for="add-ru">Перевод <span>🇷🇺</span></label>
        <input class="input" id="add-ru" autocomplete="off" placeholder="яблоко" value="${esc(add.ru)}">
      </div>
      <div class="field">
        <label>Уровень</label>
        <div class="chips wrap">
          ${LEVELS.map(
            (level) =>
              `<button class="chip ${add.level === level ? "on" : ""}" data-act="add:level:${level}">${level}</button>`
          ).join("")}
        </div>
      </div>
      ${add.note ? `<div class="note ${add.noteError ? "error" : ""}">${esc(add.note)}</div>` : ""}
      <div class="form-actions">
        <button class="btn btn-primary btn-block" data-act="add:save" ${add.saving ? "disabled" : ""}>
          ${add.saving ? '<span class="spinner"></span> Сохраняем…' : `${icon("plus")} Добавить слово`}
        </button>
        <button class="btn btn-ghost btn-block" data-act="sheet:close">Отмена</button>
      </div>
      <div class="hint" style="text-align:center">Слово появится в уроках и тестах выбранного уровня.</div>
    `;
  }

  function renderAddSheet() {
    if (!state.add) return;
    openSheet(addSheetHtml());
  }

  function syncAddFields() {
    if (!state.add) return;
    const de = document.getElementById("add-de");
    const ru = document.getElementById("add-ru");
    if (de) state.add.de = de.value;
    if (ru) state.add.ru = ru.value;
  }

  // ---------------------------------------------------------------- actions

  async function startLearn(level) {
    const data = await api("/api/learn/start", {
      method: "POST",
      body: { level },
    });
    closeSheet();
    if (data.empty) {
      openEmptyLearn(data);
      return;
    }
    state.learn = {
      level: data.level,
      total: data.total,
      index: data.index || 0,
      xp: data.xp || 0,
      card: data.card,
      revealed: false,
    };
    state.view = "learn";
    state.lastView = null;
    window.scrollTo(0, 0);
    render();
    haptic("medium");
  }

  async function startQuiz(level) {
    const data = await api("/api/quiz/start", {
      method: "POST",
      body: { level },
    });
    closeSheet();
    state.quiz = {
      sessionId: data.session_id,
      level,
      question: data.question,
      feedback: null,
    };
    state.view = "quiz";
    state.lastView = null;
    window.scrollTo(0, 0);
    render();
    haptic("medium");
  }

  async function rateLearn(rating) {
    if (!state.learn) return;
    const result = await api("/api/learn/rate", {
      method: "POST",
      body: { rating },
    });
    state.boot = {
      ...state.boot,
      user: { ...state.boot.user, xp: (state.boot.user.xp || 0) + (result.xp_gain || 0) },
    };
    showXp(result.xp_gain);
    if (result.done) {
      state.learnSummary = result.summary;
      state.learn = null;
      state.view = "learn-summary";
      state.lastView = null;
      state.dictionary = null;
      window.scrollTo(0, 0);
      render();
      notify("success");
      haptic("medium");
      return;
    }
    state.learn = {
      ...state.learn,
      index: result.index,
      total: result.total,
      xp: result.xp,
      card: result.card,
      revealed: false,
    };
    render();
    haptic("light");
  }

  async function answerQuiz(option) {
    const session = state.quiz;
    if (!session || session.feedback) return;
    const feedback = await api("/api/quiz/answer", {
      method: "POST",
      body: { option },
    });
    session.feedback = feedback;
    session.question = { ...session.question, ...feedback.word };
    state.boot = {
      ...state.boot,
      user: { ...state.boot.user, xp: feedback.xp || state.boot.user.xp },
    };
    render();
    notify(feedback.correct ? "success" : "error");
    haptic("light");
  }

  async function nextQuiz() {
    const result = await api("/api/quiz/next", { method: "POST" });
    if (result.done) {
      state.quizSummary = result.summary;
      state.quiz = null;
      state.view = "quiz-summary";
      state.lastView = null;
      state.dictionary = null;
      window.scrollTo(0, 0);
      render();
      notify("success");
      return;
    }
    state.quiz = {
      ...state.quiz,
      question: result.question,
      feedback: null,
    };
    render();
    haptic("light");
  }

  async function saveWord() {
    syncAddFields();
    const add = state.add;
    if (!add) return;
    const de = add.de.trim();
    const ru = add.ru.trim();
    if (!de) {
      add.note = "Введи немецкое слово.";
      add.noteError = true;
      renderAddSheet();
      return;
    }
    if (!ru) {
      add.note = "Добавь перевод — его можно получить кнопкой «Перевести».";
      add.noteError = true;
      renderAddSheet();
      return;
    }
    add.saving = true;
    add.note = "";
    renderAddSheet();
    try {
      await api("/api/words", {
        method: "POST",
        body: { de, ru, level: add.level, pos: add.pos },
      });
      closeSheet();
      state.add = null;
      state.dictionary = null;
      state.query = "";
      state.filter = add.level;
      state.boot.custom_count = (state.boot.custom_count || 0) + 1;
      state.boot.total_words = (state.boot.total_words || 0) + 1;
      state.view = "dictionary";
      state.lastView = null;
      window.scrollTo(0, 0);
      render();
      ensureDictionary(true);
      toast("Слово добавлено в словарь");
      notify("success");
    } catch (error) {
      add.saving = false;
      add.note = error.message;
      add.noteError = true;
      if (error.data?.duplicate) {
        add.note = `Такое слово уже есть: ${error.data.duplicate.de} — ${error.data.duplicate.ru}`;
        add.ru = add.ru || error.data.duplicate.ru;
        add.pos = error.data.duplicate.pos || add.pos;
      }
      renderAddSheet();
      toast(error.message, { type: "error" });
    }
  }

  async function translateWord() {
    syncAddFields();
    const add = state.add;
    if (!add) return;
    const de = add.de.trim();
    if (!de) {
      add.note = "Сначала введи немецкое слово.";
      add.noteError = true;
      renderAddSheet();
      return;
    }
    add.translating = true;
    add.note = "";
    renderAddSheet();
    try {
      const data = await api("/api/translate", {
        method: "POST",
        body: { text: de },
      });
      add.de = data.de || de;
      add.pos = data.pos || "other";
      add.posLabel = data.pos || "";
      if (data.duplicate) {
        add.note = `Уже в словаре: ${data.duplicate.de} — ${data.duplicate.ru}`;
        add.noteError = false;
        add.ru = add.ru || data.duplicate.ru;
      } else if (data.error) {
        add.note = data.error;
        add.noteError = true;
      } else {
        add.ru = data.ru || add.ru;
        add.note = "Перевод подставлен — проверь и сохрани.";
        add.noteError = false;
      }
    } catch (error) {
      add.note = error.message;
      add.noteError = true;
    } finally {
      add.translating = false;
      renderAddSheet();
    }
  }

  async function deleteWord(word) {
    try {
      await api(`/api/words/${word.id}`, { method: "DELETE" });
      closeSheet();
      state.dictionary = (state.dictionary || []).filter(
        (item) => Number(item.id) !== Number(word.id)
      );
      state.boot.custom_count = Math.max(0, (state.boot.custom_count || 0) - 1);
      state.boot.total_words = Math.max(0, (state.boot.total_words || 0) - 1);
      render();
      toast("Слово удалено");
      notify("success");
    } catch (error) {
      toast(error.message, { type: "error" });
    }
  }

  async function updateSetting(patch) {
    try {
      const data = await api("/api/settings", { method: "POST", body: patch });
      state.boot.user = data.user;
      render();
      toast("Сохранено");
      haptic("light");
    } catch (error) {
      handleError(error);
    }
  }

  async function resetProgress() {
    try {
      const data = await api("/api/reset", { method: "POST" });
      if (data.bootstrap) state.boot = data.bootstrap;
      state.dictionary = null;
      closeSheet();
      state.view = "home";
      state.lastView = null;
      window.scrollTo(0, 0);
      render();
      toast("Прогресс сброшен");
      notify("success");
    } catch (error) {
      toast(error.message, { type: "error" });
    }
  }

  function speak(text) {
    if (!text) return;
    try {
      if (!("speechSynthesis" in window)) {
        toast("Озвучка не поддерживается на этом устройстве");
        return;
      }
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = "de-DE";
      utterance.rate = 0.9;
      window.speechSynthesis.speak(utterance);
      haptic("light");
    } catch (error) {
      console.warn("speech:", error);
    }
  }

  function leaveSession() {
    if (state.view === "learn" || state.view === "quiz") {
      api("/api/session/clear", { method: "POST" }).catch(() => {});
    }
    state.learn = null;
    state.quiz = null;
    state.dictionary = null;
    closeSheet();
    state.view = "home";
    state.lastView = null;
    window.scrollTo(0, 0);
    render();
    refreshBoot();
  }

  function goHome() {
    state.learn = null;
    state.quiz = null;
    state.learnSummary = null;
    state.quizSummary = null;
    state.view = "home";
    state.lastView = null;
    window.scrollTo(0, 0);
    render();
    refreshBoot();
  }

  async function handleAction(action, element) {
    // навигация
    if (action.startsWith("tab:")) {
      navigate(action.slice(4));
      return;
    }
    if (action === "sheet:close") {
      closeSheet();
      return;
    }
    if (action === "session:exit") {
      confirmExitSession();
      return;
    }
    if (action === "session:leave") {
      leaveSession();
      return;
    }
    if (action === "summary:home") {
      goHome();
      return;
    }
    if (action === "home:continue") {
      const cta = homeCta();
      if (cta.act === "quiz:pick") {
        openQuizPicker();
      } else {
        await startLearn(cta.act.split(":")[2]);
      }
      return;
    }

    // уровни
    if (action.startsWith("level:open:")) {
      openLevelSheet(action.split(":")[2]);
      haptic("light");
      return;
    }
    if (action === "quiz:pick") {
      openQuizPicker();
      haptic("light");
      return;
    }
    if (action.startsWith("learn:start:")) {
      await startLearn(action.split(":")[2]);
      return;
    }
    if (action.startsWith("quiz:start:")) {
      await startQuiz(action.split(":")[2]);
      return;
    }

    // урок
    if (action === "learn:reveal") {
      if (state.learn) {
        state.learn.revealed = true;
        render();
        haptic("light");
      }
      return;
    }
    if (action.startsWith("learn:rate:")) {
      await rateLearn(Number(action.split(":")[2]));
      return;
    }

    // тест
    if (action.startsWith("quiz:answer:")) {
      await answerQuiz(Number(action.split(":")[2]));
      return;
    }
    if (action === "quiz:next") {
      await nextQuiz();
      return;
    }

    // итоги
    if (action === "again:learn") {
      const level = state.learnSummary?.level || "A1";
      state.learnSummary = null;
      await startLearn(level);
      return;
    }
    if (action === "again:quiz") {
      const level = state.quizSummary?.level || "A1";
      state.quizSummary = null;
      await startQuiz(level);
      return;
    }

    // словарь
    if (action === "dict:filter" || action.startsWith("dict:filter:")) {
      state.filter = action.split(":")[2] || "all";
      render();
      haptic("light");
      return;
    }
    if (action.startsWith("dict:level:")) {
      state.filter = action.split(":")[2];
      state.query = "";
      closeSheet();
      navigate("dictionary");
      return;
    }
    if (action === "dict:mine") {
      state.filter = "mine";
      state.query = "";
      closeSheet();
      navigate("dictionary");
      return;
    }
    if (action === "dict:clear") {
      state.query = "";
      render();
      return;
    }
    if (action === "dict:reload") {
      ensureDictionary(true);
      return;
    }
    if (action === "word:open") {
      const word =
        findWord(element?.dataset?.id) ||
        (state.boot?.word_of_day &&
        Number(state.boot.word_of_day.id) === Number(element?.dataset?.id)
          ? state.boot.word_of_day
          : null);
      if (word) openWordSheet(findDictionaryWord(word));
      return;
    }
    if (action === "word:delete") {
      const word = findWord(element?.dataset?.id);
      if (word) await deleteWord(word);
      return;
    }

    // добавление
    if (action === "add:open") {
      openAddSheet();
      haptic("light");
      return;
    }
    if (action === "add:translate") {
      await translateWord();
      return;
    }
    if (action.startsWith("add:level:")) {
      syncAddFields();
      if (state.add) {
        state.add.level = action.split(":")[2];
        renderAddSheet();
        haptic("light");
      }
      return;
    }
    if (action === "add:save") {
      await saveWord();
      return;
    }

    // настройки
    if (action.startsWith("settings:goal:")) {
      await updateSetting({ daily_goal: Number(action.split(":")[2]) });
      return;
    }
    if (action.startsWith("settings:new:")) {
      await updateSetting({ new_limit: Number(action.split(":")[2]) });
      return;
    }
    if (action.startsWith("settings:dir:")) {
      await updateSetting({ direction: action.split(":")[2] });
      return;
    }
    if (action.startsWith("settings:rem:")) {
      const value = action.split(":")[2];
      await updateSetting({ reminder_time: value === "off" ? null : value });
      return;
    }
    if (action === "reset:ask") {
      openResetConfirm();
      haptic("medium");
      return;
    }
    if (action === "reset:confirm") {
      await resetProgress();
      return;
    }

    // прочее
    if (action === "speak") {
      speak(element?.dataset?.text || "");
      return;
    }
    if (action === "noop") {
      return;
    }
  }

  // ---------------------------------------------------------------- events

  let actionBusy = false;

  document.addEventListener("click", async (event) => {
    const element = event.target.closest("[data-act]");
    if (!element) return;
    const action = element.dataset.act || "";
    if (!action) return;
    event.preventDefault();
    if (actionBusy) return;

    const isAsync =
      action.startsWith("learn:rate:") ||
      action.startsWith("quiz:answer:") ||
      action === "quiz:next" ||
      action === "add:translate" ||
      action === "add:save" ||
      action === "reset:confirm" ||
      action === "speak" ||
      action === "dict:reload" ||
      action.startsWith("settings:") ||
      action.startsWith("again:");
    if (!isAsync) {
      try {
        await handleAction(action, element);
      } catch (error) {
        handleError(error);
      }
      return;
    }

    actionBusy = true;
    element.classList.add("is-busy");
    try {
      await handleAction(action, element);
    } catch (error) {
      handleError(error);
    } finally {
      actionBusy = false;
      element.classList.remove("is-busy");
    }
  });

  document.addEventListener("input", (event) => {
    const target = event.target;
    if (!target) return;
    if (target.id === "dict-search") {
      state.query = target.value;
      updateDictionaryList();
      const clear = document.querySelector(".search-clear");
      if (state.query && !clear) {
        const search = document.querySelector(".search");
        if (search) {
          const button = document.createElement("button");
          button.className = "search-clear";
          button.dataset.act = "dict:clear";
          button.setAttribute("aria-label", "Очистить");
          button.innerHTML = icon("close", "sm");
          search.append(button);
        }
      } else if (!state.query && clear) {
        clear.remove();
      }
      return;
    }
    if (target.id === "add-de" && state.add) {
      state.add.de = target.value;
      return;
    }
    if (target.id === "add-ru" && state.add) {
      state.add.ru = target.value;
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && state.sheet) closeSheet();
  });

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && isTab()) refreshBoot();
  });

  // ---------------------------------------------------------------- boot

  function hideBoot() {
    const boot = document.getElementById("boot");
    if (!boot) return;
    boot.classList.add("hide");
    window.setTimeout(() => boot.remove(), 420);
  }

  function showBootError(error) {
    const boot = document.getElementById("boot");
    if (!boot) return;
    const localHint =
      "Если открываешь локально, запусти webapp.py и открой http://127.0.0.1:8000 — режим разработки включён по умолчанию.";
    const message = error?.message || "Не удалось загрузить приложение.";
    boot.innerHTML = `
      <div class="boot-logo">W</div>
      <h1>Wortschatz</h1>
      <div class="boot-error">${esc(message)}</div>
      <p>${esc(error?.status === 401 ? localHint : "Проверь, что сервер Mini App запущен, и попробуй снова.")}</p>
      <button class="btn btn-primary" data-act="boot:retry">${icon("refresh")} Повторить</button>
    `;
  }

  document.addEventListener("click", (event) => {
    const target = event.target.closest('[data-act="boot:retry"]');
    if (!target) return;
    target.classList.add("is-busy");
    init();
  });

  async function init() {
    initTelegram();
    state.bootError = "";
    state.view = "boot";
    try {
      const boot = await api("/api/bootstrap");
      state.boot = boot;
      state.view = "home";
      state.lastView = null;
      render();
      hideBoot();
    } catch (error) {
      state.bootError = error.message;
      showBootError(error);
    }
  }

  init();
})();
