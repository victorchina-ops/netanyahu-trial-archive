/**
 * Multi-View SPA, Case-by-Case Modular Explorer, View Transitions & Native <dialog> Reader.
 */
(function () {
  "use strict";

  const PAGE_SIZE = 50;
  const VALID_VIEWS = ["home", "cases", "timelines", "figures", "dual-lens", "verdict", "archive", "transparency"];

  const state = {
    catalog: [],
    byId: new Map(),
    srcToId: new Map(),
    legalContent: null,
    releasesManifest: null,
    textCache: new Map(),

    activeView: "home",
    activeCaseId: "case_4000",
    figureFilter: "all",
    timelineTrack: "events",
    timelineCaseFilter: "all",
    timelineAllExpanded: false,
    allComponentsExpanded: false,

    lensMode: "both",
    verdictKey: "verdict_hakraa",
    proseScale: 1,

    filterText: "",
    filterCat: "all",
    filterYear: "all",
    sortMode: "date_desc",
    currentPage: 1,
    filteredDocs: [],

    activeDocId: null,
    lastNonDocHash: "#home",
    drawerRawMode: false,
    drawerMatches: [],
    drawerMatchIdx: -1,
  };

  const els = {};
  let verdictSpyObserver = null;

  function $(id) {
    return document.getElementById(id);
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatHeDate(dateStr) {
    if (!dateStr || dateStr === "0000-00-00" || dateStr.length < 10) return "תאריך לא צוין";
    return `${dateStr.slice(8, 10)}.${dateStr.slice(5, 7)}.${dateStr.slice(0, 4)}`;
  }

  function formatNumber(n) {
    return Number(n || 0).toLocaleString("en-US");
  }

  /* ========================================================================
     Theme (Light / Dark)
     ======================================================================== */
  function initTheme() {
    const saved = localStorage.getItem("archive_theme") || "light";
    applyTheme(saved);
    els.themeToggle.addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(next);
      localStorage.setItem("archive_theme", next);
    });
  }

  function applyTheme(mode) {
    if (mode === "dark") {
      document.documentElement.setAttribute("data-theme", "dark");
      els.themeToggle.setAttribute("aria-pressed", "true");
      els.themeToggleLabel.textContent = "מצב בהיר";
    } else {
      document.documentElement.removeAttribute("data-theme");
      els.themeToggle.setAttribute("aria-pressed", "false");
      els.themeToggleLabel.textContent = "מצב כהה";
    }
  }

  /* ========================================================================
     Multi-View Navigation with View Transitions API + Focus Routing
     ======================================================================== */
  function activateViewDom(viewId) {
    if (!VALID_VIEWS.includes(viewId)) viewId = "home";
    state.activeView = viewId;

    document.querySelectorAll(".view-panel").forEach((sec) => {
      const match = sec.getAttribute("data-view") === viewId;
      sec.classList.toggle("is-active", match);
      sec.hidden = !match;
    });

    document.querySelectorAll(".primary-nav .nav-tab").forEach((btn) => {
      const match = btn.getAttribute("data-nav-view") === viewId;
      btn.classList.toggle("is-active", match);
      btn.setAttribute("aria-selected", match ? "true" : "false");
    });
  }

  function navigateToView(viewId, options = {}) {
    const {
      updateHash = true,
      hashOverride = "",
      scrollTop = true,
      focusHeading = true,
      onAfterUpdate = null,
      onTransitionDone = null,
    } = options;

    const applyUpdate = () => {
      activateViewDom(viewId);
      if (typeof onAfterUpdate === "function") onAfterUpdate();
      if (scrollTop) window.scrollTo({ top: 0, behavior: "auto" });
    };

    const finishHook = () => {
      if (focusHeading) {
        document.querySelector(`#view-${viewId} .view-heading-focus`)?.focus({ preventScroll: true });
      }
      if (typeof onTransitionDone === "function") onTransitionDone();
    };

    const nextHash = hashOverride || `#${viewId}`;
    state.lastNonDocHash = nextHash;
    if (updateHash && window.location.hash !== nextHash) {
      history.pushState(null, "", nextHash);
    }

    if (!document.startViewTransition || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      applyUpdate();
      finishHook();
    } else {
      const transition = document.startViewTransition(() => {
        applyUpdate();
      });
      transition.finished.finally(finishHook);
    }
  }

  /* ========================================================================
     HOME VIEW: Intro, 4 Executive Scorecards, Infographics, Timeline
     ======================================================================== */
  function renderProbMeter(probs, extraCls = "") {
    if (!probs) return "";
    const acq = Number(probs.acqPct ?? 0);
    const conv = Number(probs.convPct ?? 0);
    const acqLbl = probs.acqLabel || "סיכוי לזיכוי";
    const convLbl = probs.convLabel || "סיכוי להרשעה";
    const subNote = probs.subNote
      ? `<div class="prob-subnote">${escapeHtml(probs.subNote)}</div>`
      : "";
    return `
      <div class="prob-meter ${extraCls}">
        <div class="prob-labels">
          <span class="prob-lbl-acq">${escapeHtml(acqLbl)}: <strong class="mono-num">${acq}%</strong></span>
          <span class="prob-lbl-conv">${escapeHtml(convLbl)}: <strong class="mono-num">${conv}%</strong></span>
        </div>
        <div class="prob-track" aria-hidden="true">
          <div class="prob-fill-acq" style="width:${acq}%"></div>
          <div class="prob-fill-conv" style="width:${conv}%"></div>
        </div>
        ${subNote}
      </div>
    `;
  }

  function renderHomeOverview() {
    const ov = window.TRIAL_OVERVIEW;
    if (!ov) return;

    els.homeIntroGrid.innerHTML = ov.introCards
      .map(
        (c) => `
        <article class="intro-card">
          <div>
            <h3 class="heading-with-icon">
              <img class="heading-inline-icon" src="${escapeHtml(c.iconImg)}" alt="" width="26" height="26" loading="lazy" />
              <span>${escapeHtml(c.title)}</span>
            </h3>
            <p>${escapeHtml(c.text)}</p>
          </div>
          <div>
            <a href="#doc/${escapeHtml(c.docId)}" class="cite-chip" data-doc-id="${escapeHtml(c.docId)}">${escapeHtml(c.docLabel)}</a>
          </div>
        </article>
      `
      )
      .join("");

    els.homeScorecardsGrid.innerHTML = ov.scorecards
      .map((sc) => {
        const bannerCls = sc.benchTone === "acquittal" ? "is-acquittal" : "is-split";
        const dots = sc.benchVotes
          .map((v, i) => {
            // In 2:1, last dot is dissent
            const isDissent = sc.benchTone === "split" && i === 2;
            return `<span class="vote-dot ${isDissent ? "is-dissent" : ""}" title="${isDissent ? "דעת מיעוט מזכה" : "דעת הרוב"}"></span>`;
          })
          .join("");
        const bullets = sc.bullets.map((b) => `<li>${escapeHtml(b)}</li>`).join("");
        const objDisplay = sc.objProbsText || sc.objectiveOutcome;

        return `
          <article class="scorecard">
            <div class="scorecard-media">
              <img src="${escapeHtml(sc.image)}" alt="${escapeHtml(sc.title)}" width="960" height="540" loading="lazy" />
              <span class="scorecard-tag">${escapeHtml(sc.tag)}</span>
            </div>
            <div class="scorecard-body">
              <div>
                <h3 class="scorecard-title">${escapeHtml(sc.title)}</h3>
                <p class="scorecard-indictment">${escapeHtml(sc.indictmentSummary)}</p>
              </div>
              <div class="outcome-banner ${bannerCls}">
                <strong>${escapeHtml(sc.benchOutcome)}</strong>
                <span class="vote-meter">${dots}<span>${escapeHtml(sc.benchVoteText)}</span></span>
              </div>
              ${renderProbMeter(sc.benchProbs)}
              <div class="objective-strip">
                <strong>בוחן אובייקטיבי (בניכוי השופטים):</strong> ${escapeHtml(objDisplay)}
              </div>
              <ul class="scorecard-bullets">${bullets}</ul>
              <div class="scorecard-foot">
                <button type="button" class="btn btn-primary btn-sm" data-open-case="${escapeHtml(sc.caseId)}">לפירוק התיק ומרכיביו</button>
                <button type="button" class="btn btn-quiet btn-sm" data-jump-verdict="${escapeHtml((sc.verdictTarget?.key || "verdict_hakraa") + "|" + (sc.verdictTarget?.sec || "sec-1"))}">${escapeHtml(sc.verdictBtnLabel || "לפרק בהכרעת הדין")}</button>
              </div>
            </div>
          </article>
        `;
      })
      .join("");

    // Render 3 visual infographic cards
    const c1000 = window.CASES_EXPLORER?.case_1000?.infographic;
    const c4000 = window.CASES_EXPLORER?.case_4000?.infographic;
    const renderBars = (bars) =>
      (bars || [])
        .map((b) => {
          const fillCls = b.tone === "amber" ? "is-amber" : b.tone === "muted" ? "is-muted" : b.tone === "green" ? "is-green" : "";
          return `
            <div class="bar-row">
              <div class="bar-meta">
                <span class="bar-label">${escapeHtml(b.label)}</span>
                <span class="bar-val mono-num">${escapeHtml(b.valueText)}</span>
              </div>
              <div class="bar-track">
                <div class="bar-fill ${fillCls}" style="width: ${b.pct}%"></div>
              </div>
            </div>
          `;
        })
        .join("");

    const corpusBars = [
      { label: "תמלילי פרוטוקול מוקלט", valueText: "455 קבצים (59,367 עמ׳)", pct: 58, tone: "cobalt" },
      { label: "כתבי טענות ובקשות", valueText: "218 קבצים (3,166 עמ׳)", pct: 28, tone: "amber" },
      { label: "החלטות מחוזי ועליון", valueText: "102 קבצים (527 עמ׳)", pct: 13, tone: "green" },
      { label: "פרוטוקולים מסכמים ומוצגים", valueText: "9 קבצים (247 עמ׳)", pct: 4, tone: "muted" },
    ];

    els.homeInfographicsGrid.innerHTML = `
      <article class="chart-card">
        <h3>${escapeHtml(c1000?.title || "תיק 1000")}</h3>
        ${renderBars(c1000?.bars)}
      </article>
      <article class="chart-card">
        <h3>${escapeHtml(c4000?.title || "תיק 4000")}</h3>
        ${renderBars(c4000?.bars)}
      </article>
      <article class="chart-card">
        <h3>התפלגות 784 המסמכים הקנוניים במאגר</h3>
        ${renderBars(corpusBars)}
      </article>
    `;

    renderHomeTimeline();
    renderHomeFigures();
  }

  function normalizePersonKey(name) {
    return String(name || "")
      .replace(/^(?:כב׳\s+השופטת\s+|כב׳\s+השופט\s+|פרופ׳\s+|עו״ד\s+|ד״ר\s+|רנ״צ\s+\(דימ׳\)\s+)/g, "")
      .replace(/["'׳״]/g, "")
      .replace(/\s+/g, " ")
      .trim();
  }

  function findFigureByName(name) {
    const figs = window.KEY_FIGURES_DATA?.figures || [];
    const target = normalizePersonKey(name);
    if (!target) return null;
    return figs.find((f) => {
      const fn = normalizePersonKey(f.name);
      return fn === target || fn.includes(target) || target.includes(fn);
    }) || null;
  }

  function renderTimelinePeopleChips(people) {
    return (people || [])
      .map((name) => {
        const fig = findFigureByName(name);
        if (fig && fig.image) {
          return `<span class="v-tl-person-chip has-avatar"><img class="v-tl-person-avatar" src="${escapeHtml(fig.image)}" alt="" width="22" height="22" loading="lazy" /><span>${escapeHtml(name)}</span></span>`;
        }
        return `<span class="v-tl-person-chip">${escapeHtml(name)}</span>`;
      })
      .join("");
  }

  function syncTimelineToggleBtn() {
    if (!els.tlToggleAllBtn || !els.homeTimelineVertical) return;
    const allDetails = Array.from(els.homeTimelineVertical.querySelectorAll("details.v-tl-details"));
    const allOpen = allDetails.length > 0 && allDetails.every((d) => d.open);
    state.timelineAllExpanded = allOpen;
    els.tlToggleAllBtn.setAttribute("aria-expanded", String(allOpen));
    els.tlToggleAllBtn.textContent = allOpen ? "כיווץ כל התחנות" : "הרחבת כל התחנות";
    els.tlToggleAllBtn.disabled = allDetails.length === 0;
  }

  function renderHomeTimeline() {
    const tlData = window.TRIAL_TIMELINES;
    if (!tlData || !els.homeTimelineVertical) return;

    const trackCounts = {
      events: (tlData.events || []).length,
      legal: (tlData.legal || []).length,
      both: (tlData.events || []).length + (tlData.legal || []).length,
    };

    if (els.timelineTrackBar) {
      els.timelineTrackBar.innerHTML = (tlData.tracks || [])
        .map((tr) => {
          const active = state.timelineTrack === tr.id;
          return `
            <button type="button" class="tl-track-btn${active ? " is-active" : ""}" role="tab" aria-selected="${active ? "true" : "false"}" data-tl-track="${escapeHtml(tr.id)}">
              <div class="tl-track-top">
                <span class="tl-track-period mono-num">${escapeHtml(tr.period)}</span>
                <span class="tl-track-count mono-num">${trackCounts[tr.id] || 0} תחנות</span>
              </div>
              <div class="tl-track-title">${escapeHtml(tr.title)}</div>
              <div class="tl-track-sub">${escapeHtml(tr.subtitle)}</div>
            </button>
          `;
        })
        .join("");
    }

    let trackBase = [];
    if (state.timelineTrack === "events") {
      trackBase = [...(tlData.events || [])];
    } else if (state.timelineTrack === "legal") {
      trackBase = [...(tlData.legal || [])];
    } else {
      trackBase = [...(tlData.events || []), ...(tlData.legal || [])].sort((a, b) =>
        String(a.sortKey).localeCompare(String(b.sortKey))
      );
    }

    if (els.timelineCasePills) {
      els.timelineCasePills.innerHTML = (tlData.caseFilters || [])
        .map((cf) => {
          const count =
            cf.id === "all" ? trackBase.length : trackBase.filter((item) => item.caseId === cf.id).length;
          const active = state.timelineCaseFilter === cf.id;
          return `
            <button type="button" class="tl-case-pill is-${escapeHtml(cf.tone)}${active ? " is-active" : ""}" data-tl-case="${escapeHtml(cf.id)}" aria-pressed="${active ? "true" : "false"}"${count === 0 ? " disabled" : ""}>
              <span>${escapeHtml(cf.label)}</span>
              <span class="mono-num">(${count})</span>
            </button>
          `;
        })
        .join("");
    }

    const filtered =
      state.timelineCaseFilter === "all"
        ? trackBase
        : trackBase.filter((item) => item.caseId === state.timelineCaseFilter);

    if (filtered.length === 0) {
      els.homeTimelineVertical.innerHTML = `
        <div class="v-tl-empty">
          <p>אין תחנות משנה תחת הסינון הנבחר בציר זה.</p>
          <button type="button" class="btn btn-secondary btn-sm" data-tl-case="all">הצגת כל התיקים בציר</button>
        </div>
      `;
      syncTimelineToggleBtn();
      return;
    }

    const nodesHtml = filtered
      .map((item) => {
        const trackTag =
          item.track === "events" ? `מאורע בפרשה · ${item.kindLabel}` : `הליך משפטי · ${item.kindLabel}`;
        const bulletsHtml = (item.bullets || [])
          .map((b) => `<li>${escapeHtml(b)}</li>`)
          .join("");
        const openAttr = state.timelineAllExpanded ? " open" : "";
        return `
          <article class="v-tl-node is-tone-${escapeHtml(item.tone)} is-track-${escapeHtml(item.track)}">
            <div class="v-tl-marker" aria-hidden="true"><span class="v-tl-marker-dot"></span></div>
            <details class="v-tl-details"${openAttr}>
              <summary class="v-tl-summary">
                <div class="v-tl-summary-main">
                  <div class="v-tl-meta-row">
                    <span class="v-tl-date mono-num">${escapeHtml(item.date)}</span>
                    <span class="v-tl-case-badge is-${escapeHtml(item.tone)}">${escapeHtml(item.caseTag)}</span>
                    <span class="v-tl-kind-badge">${escapeHtml(trackTag)}</span>
                  </div>
                  <h3 class="v-tl-title">${escapeHtml(item.title)}</h3>
                  <p class="v-tl-teaser">${escapeHtml(item.teaser)}</p>
                </div>
                <span class="v-tl-expand-pill" aria-hidden="true">
                  <span class="v-tl-expand-text-closed">הרחבה קצרה</span>
                  <span class="v-tl-expand-text-open">סגירה</span>
                  <span class="v-tl-chevron"></span>
                </span>
              </summary>
              <div class="v-tl-body">
                <ul class="v-tl-bullets">${bulletsHtml}</ul>
                <div class="v-tl-people-row">
                  <span class="v-tl-people-label">אנשים וגורמים מעורבים:</span>
                  <div class="v-tl-people-chips">${renderTimelinePeopleChips(item.people)}</div>
                </div>
                <div class="v-tl-actions">
                  <a href="#doc/${escapeHtml(item.docId)}" class="cite-chip" data-doc-id="${escapeHtml(item.docId)}">${escapeHtml(item.docLabel || "למסמך המקור")}</a>
                  <button type="button" class="btn btn-secondary btn-sm" data-open-case="${escapeHtml(item.caseId)}">להעמקה בתיק ומרכיביו</button>
                </div>
              </div>
            </details>
          </article>
        `;
      })
      .join("");

    const footerCta =
      state.timelineTrack === "events"
        ? `
          <div class="v-tl-continuation">
            <button type="button" class="btn btn-primary btn-sm" data-tl-track="legal" data-tl-scroll="true">
              המשך כרונולוגי: מעבר לציר החקירות וההליך המשפטי (2016-2026)
            </button>
          </div>
        `
        : "";

    els.homeTimelineVertical.innerHTML = nodesHtml + footerCta;
    syncTimelineToggleBtn();
  }

  function renderPersonMedia(person, imgCls) {
    if (person.image) {
      return `<img class="${imgCls}" src="${escapeHtml(person.image)}" alt="${escapeHtml(person.name)}" width="360" height="450" loading="lazy" />`;
    }
    return `<div class="person-monogram ${imgCls}" aria-hidden="true">${escapeHtml(person.monogram || "•")}</div>`;
  }

  function renderPersonCredit(person) {
    if (person.creditUrl) {
      return `<a href="${escapeHtml(person.creditUrl)}" target="_blank" rel="noopener noreferrer" class="person-credit">${escapeHtml(person.creditText || "Wikimedia Commons")}</a>`;
    }
    return `<span class="person-credit person-credit-none">${escapeHtml(person.creditText || "ללא תצלום חופשי")}</span>`;
  }

  function renderHomeFigures() {
    const kf = window.KEY_FIGURES_DATA;
    if (!kf || !els.figuresFilterBar || !els.homeFiguresContainer) return;

    const cats = kf.categories || [];
    const figs = kf.figures || [];
    const counts = { all: figs.length };
    cats.forEach((c) => {
      counts[c.id] = figs.filter((f) => f.category === c.id).length;
    });

    els.figuresFilterBar.innerHTML = [
      `<button type="button" class="pill-btn ${state.figureFilter === "all" ? "is-active" : ""}" aria-pressed="${state.figureFilter === "all" ? "true" : "false"}" data-figure-cat="all">הכול <span class="pill-count">${counts.all}</span></button>`,
      ...cats.map(
        (c) =>
          `<button type="button" class="pill-btn ${state.figureFilter === c.id ? "is-active" : ""}" aria-pressed="${state.figureFilter === c.id ? "true" : "false"}" data-figure-cat="${escapeHtml(c.id)}">${escapeHtml(c.label)} <span class="pill-count">${counts[c.id] || 0}</span></button>`
      ),
    ].join("");

    const renderCard = (p) => `
      <article class="person-card" data-person-id="${escapeHtml(p.id)}">
        <div class="person-media-col">
          ${renderPersonMedia(p, "person-portrait")}
          ${renderPersonCredit(p)}
        </div>
        <div class="person-body">
          <div class="person-top">
            <span class="person-role-badge tone-${escapeHtml(p.badgeTone || "cobalt")}">${escapeHtml(p.role)}</span>
            <h3 class="person-name">${escapeHtml(p.name)}</h3>
          </div>
          <p class="person-summary">${escapeHtml(p.summary)}</p>
          <div class="person-actions">
            <a href="#doc/${escapeHtml(p.docId)}" class="cite-chip" data-doc-id="${escapeHtml(p.docId)}">${escapeHtml(p.docLabel)}</a>
            <button type="button" class="btn btn-quiet btn-sm" data-open-case="${escapeHtml(p.primaryCase)}">לתיק הרלוונטי</button>
          </div>
        </div>
      </article>
    `;

    if (state.figureFilter === "all") {
      els.homeFiguresContainer.innerHTML = cats
        .map((c) => {
          const groupFigs = figs.filter((f) => f.category === c.id);
          return `
            <div class="figures-group-block">
              <div class="figures-group-header">
                <h3>${escapeHtml(c.label)} <span class="mono-num">(${groupFigs.length})</span></h3>
                <p>${escapeHtml(c.subtitle)}</p>
              </div>
              <div class="figures-grid">${groupFigs.map(renderCard).join("")}</div>
            </div>
          `;
        })
        .join("");
    } else {
      const cat = cats.find((c) => c.id === state.figureFilter);
      const filtered = figs.filter((f) => f.category === state.figureFilter);
      els.homeFiguresContainer.innerHTML = `
        <div class="figures-group-block">
          ${cat ? `<div class="figures-group-header"><h3>${escapeHtml(cat.label)} <span class="mono-num">(${filtered.length})</span></h3><p>${escapeHtml(cat.subtitle)}</p></div>` : ""}
          <div class="figures-grid">${filtered.map(renderCard).join("")}</div>
        </div>
      `;
    }
  }

  function renderCaseCastStrip(caseId) {
    const kf = window.KEY_FIGURES_DATA;
    if (!kf || !els.caseCastContainer) return;
    const matching = (kf.figures || []).filter((f) => (f.cases || []).includes(caseId));
    if (!matching.length) {
      els.caseCastContainer.innerHTML = "";
      return;
    }
    els.caseCastContainer.innerHTML = `
      <div class="case-cast-header">
        <strong>אנשי המפתח, הצוותים והעדים המרכזיים בתיק זה (<span class="mono-num">${matching.length}</span>)</strong>
        <span>לחיצה על כל קישור תפתח ישירות את תמליל העדות או המסמך המשפטי במאגר.</span>
      </div>
      <div class="cast-mini-grid">
        ${matching
          .map(
            (p) => `
            <article class="cast-mini-card">
              ${renderPersonMedia(p, "cast-mini-portrait")}
              <div class="cast-mini-info">
                <div class="cast-mini-name">${escapeHtml(p.name)}</div>
                <div class="cast-mini-role">${escapeHtml(p.role)}</div>
                <a href="#doc/${escapeHtml(p.docId)}" class="cite-chip" data-doc-id="${escapeHtml(p.docId)}">${escapeHtml(p.docLabel)}</a>
              </div>
            </article>
          `
          )
          .join("")}
      </div>
    `;
  }

  function renderVerdictBenchStrip() {
    const kf = window.KEY_FIGURES_DATA;
    if (!kf || !els.verdictBenchStrip) return;
    const judges = (kf.figures || []).filter((f) => f.category === "judges");
    els.verdictBenchStrip.innerHTML = judges
      .map(
        (j) => `
        <article class="bench-judge-card">
          ${renderPersonMedia(j, "bench-judge-portrait")}
          <div class="bench-judge-body">
            <div class="bench-judge-name">${escapeHtml(j.name)}</div>
            <div class="bench-judge-role">${escapeHtml(j.role)}</div>
            <div class="bench-judge-note">${escapeHtml(j.verdictNote || "")}</div>
            <a href="#doc/${escapeHtml(j.docId)}" class="cite-chip" data-doc-id="${escapeHtml(j.docId)}">${escapeHtml(j.docLabel)}</a>
          </div>
        </article>
      `
      )
      .join("");
  }

  function renderVerdictProbStrip() {
    if (!els.verdictProbStrip) return;
    const items = [
      {
        title: "תיק 4000 · שוחד (סע׳ 290)",
        benchNote: "זיכוי מלא 3:0",
        tone: "acquittal",
        probs: { acqPct: 95, convPct: 5, acqLabel: "זיכוי", convLabel: "הרשעה", subNote: "אובייקטיבי: 91% זיכוי / 9% הרשעה (מבוצר לפי קריאף)" }
      },
      {
        title: "תיק 4000 · הפרת אמונים (284)",
        benchNote: "זיכוי מלא 3:0",
        tone: "acquittal",
        probs: { acqPct: 80, convPct: 20, acqLabel: "זיכוי", convLabel: "הרשעה", subNote: "אובייקטיבי: 55% זיכוי / 45% הרשעה (כיול דנ״פ שבס מול נ/2336)" }
      },
      {
        title: "תיק 2000 · הפרת אמונים (284)",
        benchNote: "זיכוי מלא 3:0",
        tone: "acquittal",
        probs: { acqPct: 88, convPct: 12, acqLabel: "זיכוי", convLabel: "הרשעה", subNote: "אובייקטיבי: 80% זיכוי / 20% הרשעה (עלה מכוח אסד וסע׳ 34כא)" }
      },
      {
        title: "תיק 1000 · הפרת אמונים (284)",
        benchNote: "הרשעה מצומצמת 2:1 (תלוי חיקור דין)",
        tone: "split",
        probs: { acqPct: 27, convPct: 73, acqLabel: "זיכוי מלא", convLabel: "הרשעה מצומצמת", subNote: "אובייקטיבי: 31% זיכוי / 69% הרשעה (עלה בשל תנובה/טגר וטלנסקי)" }
      }
    ];
    els.verdictProbStrip.innerHTML = `
      <div class="verdict-prob-head">
        <strong>הערכת סיכויים אנליטית להכרעות באישומים (%)</strong>
        <span>אומדן פרשני מכויל לפי תקדימי בית המשפט העליון וחומר 784 המסמכים עד 03.12.2026 (אינו תחזית פסק דין רשמית)</span>
      </div>
      <div class="verdict-prob-cards">
        ${items
          .map(
            (it) => `
            <article class="verdict-prob-card is-${escapeHtml(it.tone)}">
              <div class="verdict-prob-card-top">
                <span class="verdict-prob-title">${escapeHtml(it.title)}</span>
                <span class="verdict-prob-outcome">${escapeHtml(it.benchNote)}</span>
              </div>
              ${renderProbMeter(it.probs, "is-compact")}
            </article>
          `
          )
          .join("")}
      </div>
    `;
  }

  /* ========================================================================
     CASE-BY-CASE MODULAR EXPLORER (#cases)
     ======================================================================== */
  function renderCaseSwitcher() {
    const cases = window.CASES_EXPLORER || {};
    const order = ["case_4000", "case_2000", "case_1000", "case_preliminary"];

    els.caseSwitcherBar.innerHTML = order
      .map((cid) => {
        const c = cases[cid];
        if (!c) return "";
        const active = cid === state.activeCaseId;
        const probChip = c.tabProbText ? `<span class="case-tab-prob mono-num">${escapeHtml(c.tabProbText)}</span>` : "";
        return `
          <button type="button" class="case-tab-btn ${active ? "is-active" : ""}" role="tab" aria-selected="${active ? "true" : "false"}" data-select-case="${escapeHtml(cid)}">
            <span class="case-tab-title">${escapeHtml(c.tabLabel)}</span>
            <span class="case-tab-sub">${escapeHtml(c.benchOutcome)}</span>
            ${probChip}
          </button>
        `;
      })
      .join("");
  }

  function renderActiveCase() {
    const cases = window.CASES_EXPLORER || {};
    const c = cases[state.activeCaseId];
    if (!c) return;

    renderCaseSwitcher();

    const toneCls = c.benchTone === "acquittal" ? "badge-acquittal" : "badge-split";
    const infoBars = (c.infographic?.bars || [])
      .map((b) => {
        const fillCls = b.tone === "amber" ? "is-amber" : b.tone === "muted" ? "is-muted" : "";
        return `
          <div class="bar-row">
            <div class="bar-meta">
              <span class="bar-label">${escapeHtml(b.label)}</span>
              <span class="bar-val mono-num">${escapeHtml(b.valueText)}</span>
            </div>
            <div class="bar-track"><div class="bar-fill ${fillCls}" style="width:${b.pct}%"></div></div>
          </div>
        `;
      })
      .join("");

    els.caseHeroContainer.innerHTML = `
      <div class="case-hero-panel">
        <div>
          <div class="case-statute-line">${escapeHtml(c.statute)}</div>
          <h2 class="case-hero-title">${escapeHtml(c.title)}</h2>
          <p style="margin:0 0 0.85rem; color:var(--ink-muted); font-size:0.94rem;">${escapeHtml(c.subtitle)}</p>

          <div style="display:flex; flex-wrap:wrap; gap:0.5rem; margin-bottom:0.85rem;">
            <span class="status-badge ${toneCls}">סימולציית ההרכב: ${escapeHtml(c.benchOutcome)}</span>
            <span class="status-badge badge-split">בוחן אובייקטיבי: ${escapeHtml(c.objectiveOutcome)}</span>
          </div>

          ${
            c.benchProbs || c.objProbs
              ? `<div class="case-probs-grid">
                  ${c.benchProbs ? renderProbMeter(c.benchProbs) : ""}
                  ${c.objProbs ? renderProbMeter(c.objProbs) : ""}
                </div>`
              : ""
          }

          ${
            c.precedentImpact
              ? `<div class="precedent-impact-banner">${escapeHtml(c.precedentImpact)}</div>`
              : ""
          }

          <p class="case-overview-text">${escapeHtml(c.overviewText)}</p>

          <div class="case-positions-grid">
            <div class="pos-box">
              <strong>עמדת התביעה</strong>
              <span>${escapeHtml(c.prosecutionSummary)}</span>
            </div>
            <div class="pos-box">
              <strong>עמדת ההגנה</strong>
              <span>${escapeHtml(c.defenseSummary)}</span>
            </div>
          </div>

          <div style="display:flex; flex-wrap:wrap; gap:0.5rem;">
            <button type="button" class="btn btn-primary btn-sm" data-jump-verdict="${escapeHtml(c.verdictKey)}|${escapeHtml(c.verdictTargetSec)}">לפרק המלא בפסק הדין המדומה</button>
            <button type="button" class="btn btn-secondary btn-sm" data-jump-synthesis="${escapeHtml(c.synthesisKey)}|${escapeHtml(c.synthesisTargetSec)}">לסינתזה המלאה של התיק בהמשך העמוד</button>
          </div>
        </div>

        <div class="case-hero-aside">
          <div class="case-art-box">
            <img src="${escapeHtml(c.image)}" alt="${escapeHtml(c.title)}" width="960" height="540" />
          </div>
          <div class="chart-card" style="padding:1rem 1.1rem;">
            <h3 style="font-size:1rem; margin-bottom:0.75rem;">${escapeHtml(c.infographic?.title || "")}</h3>
            ${infoBars}
          </div>
        </div>
      </div>
    `;

    renderCaseCastStrip(state.activeCaseId);
    renderCasePrecedents(c);

    els.caseComponentsCount.textContent = String(c.components.length);
    state.allComponentsExpanded = false;
    els.toggleAllBtn.setAttribute("aria-expanded", "false");
    els.toggleAllBtn.textContent = "הרחבת כל הפירוטים בתוך התיק";

    els.caseComponentsStack.innerHTML = c.components
      .map((comp) => {
        const badgeCls = comp.statusTone === "acquittal" ? "badge-acquittal" : "badge-split";
        const bullets = comp.deepDiveBullets.map((b) => `<li>${escapeHtml(b)}</li>`).join("");
        const cites = comp.citations
          .map(
            (ct) =>
              `<a href="#doc/${escapeHtml(ct.doc_id)}" class="cite-chip" data-doc-id="${escapeHtml(ct.doc_id)}">${escapeHtml(ct.label)}</a>`
          )
          .join("");

        return `
          <article class="comp-card" id="comp-${escapeHtml(comp.id)}">
            <div class="comp-head">
              <div class="comp-title-wrap">
                <span class="comp-num">${escapeHtml(comp.num)}</span>
                <h3 class="comp-title">${escapeHtml(comp.title)}</h3>
              </div>
              <span class="status-badge ${badgeCls}">${escapeHtml(comp.statusLabel)}</span>
            </div>

            <p class="comp-tldr">${escapeHtml(comp.tldr)}</p>

            ${comp.probs ? renderProbMeter(comp.probs, "is-compact") : ""}

            <div class="case-positions-grid" style="margin-bottom:0.85rem;">
              <div class="pos-box"><strong>עמדת התביעה במרכיב זה</strong><span>${escapeHtml(comp.prosecution)}</span></div>
              <div class="pos-box"><strong>עמדת ההגנה במרכיב זה</strong><span>${escapeHtml(comp.defense)}</span></div>
            </div>

            <details class="comp-details">
              <summary>פירוט ראייתי והרחבה בתוך התיק (עדים, מוצגים ומראי מקום)</summary>
              <div class="comp-details-inner">
                <ul class="comp-bullets">${bullets}</ul>
              </div>
            </details>

            <div class="comp-expansions">
              <span class="exp-label">הרחבות ומקורות:</span>
              <button type="button" class="btn btn-secondary btn-sm" data-jump-synthesis="${escapeHtml(comp.synthesisTarget.key)}|${escapeHtml(comp.synthesisTarget.sec)}">הרחבה בסינתזה המלאה</button>
              <button type="button" class="btn btn-quiet btn-sm" data-jump-verdict="${escapeHtml(comp.verdictTarget.key)}|${escapeHtml(comp.verdictTarget.sec)}">הרחבה בפסק הדין המדומה</button>
              ${cites}
            </div>
          </article>
        `;
      })
      .join("");

    // Render full synthesis below components
    if (state.legalContent && state.legalContent[c.synthesisKey]) {
      const syn = state.legalContent[c.synthesisKey];
      els.caseSynthesisTitle.textContent = `סינתזה ראייתית ומשפטית מלאה - ${c.tabLabel}`;
      els.caseSynthesisMeta.textContent = `${syn.toc.length} פרקי ניתוח`;
      els.caseSynthesisProse.innerHTML = syn.html;
    }
  }

  function renderCasePrecedents(caseObj) {
    if (!els.casePrecedentsContainer) return;
    const precs = caseObj?.precedents || [];
    if (!precs.length) {
      els.casePrecedentsContainer.innerHTML = "";
      els.casePrecedentsContainer.hidden = true;
      return;
    }
    els.casePrecedentsContainer.hidden = false;
    els.casePrecedentsContainer.innerHTML = `
      <div class="case-cast-header">
        <strong class="heading-with-icon" style="gap:0.45rem;">
          <img class="heading-inline-icon" src="./assets/images/icons/icon-scales-seal.webp?v=prec2" alt="" width="24" height="24" loading="lazy" />
          <span>אדני הפסיקה והתקדימים המנחים בתיק זה (<span class="mono-num">${precs.length}</span>)</span>
        </strong>
        <span>הלכות בית המשפט העליון והערכאות הקודמות והיישום הדו-צדדי שלהן על הראיות בתיק.</span>
      </div>
      <div class="precedents-grid">
        ${precs
          .map(
            (pr) => `
          <article class="precedent-card">
            <div class="prec-head">
              <div class="prec-cite">${escapeHtml(pr.cite)}</div>
              <div class="prec-note">${escapeHtml(pr.courtNote)}</div>
            </div>
            <p class="prec-rule"><strong>הכלל המשפטי:</strong> ${escapeHtml(pr.rule)}</p>
            <div class="prec-split">
              <div class="prec-box is-pros">
                <strong>יישום התביעה / שופט מחמיר:</strong>
                <span>${escapeHtml(pr.prosecutionUse)}</span>
              </div>
              <div class="prec-box is-bench">
                <strong>יישום הסימולציה / ההגנה:</strong>
                <span>${escapeHtml(pr.benchApplication)}</span>
              </div>
            </div>
          </article>
        `
          )
          .join("")}
      </div>
    `;
  }

  /* ========================================================================
     Dual-Lens Bench Matrix (#dual-lens)
     ======================================================================== */
  function renderDualLens() {
    const mode = state.lensMode;
    const axes = window.DUAL_LENS_AXES || [];
    els.dualLensContainer.innerHTML = axes
      .map((item) => {
        const showBench = mode === "both" || mode === "bench";
        const showObj = mode === "both" || mode === "objective";
        const colsClass = mode === "both" ? "lens-columns" : "lens-columns is-single";

        const benchPane = showBench
          ? `<div class="lens-pane">
               <div class="lens-pane-label">סימולציית מותב שלושת השופטים</div>
               <span class="status-badge ${item.benchBadgeClass}">${escapeHtml(item.benchOutcome)}</span>
               ${renderProbMeter(item.benchProbs, "is-compact")}
               <p class="lens-pane-summary">${escapeHtml(item.benchSummary)}</p>
             </div>`
          : "";

        const objPane = showObj
          ? `<div class="lens-pane is-objective">
               <div class="lens-pane-label">בוחן פלילי אובייקטיבי (בניכוי הערות השופטים)</div>
               <span class="status-badge ${item.objectiveBadgeClass}">${escapeHtml(item.objectiveOutcome)}</span>
               ${renderProbMeter(item.objProbs, "is-compact")}
               <p class="lens-pane-summary">${escapeHtml(item.objectiveSummary)}</p>
             </div>`
          : "";

        const chips = (item.citations || [])
          .map(
            (c) =>
              `<a href="#doc/${escapeHtml(c.doc_id)}" class="cite-chip" data-doc-id="${escapeHtml(c.doc_id)}">${escapeHtml(c.label)}</a>`
          )
          .join("");

        return `
          <article class="lens-card" id="lens-${escapeHtml(item.id)}">
            <div class="lens-card-head">
              <div>
                <h2 class="lens-axis-title">${escapeHtml(item.axisName)}</h2>
                <div class="lens-statute">${escapeHtml(item.statute)}</div>
              </div>
              <span class="lens-divergence-note">${escapeHtml(item.divergenceNote)}</span>
            </div>
            <div class="${colsClass}">
              ${benchPane}
              ${objPane}
            </div>
            <div class="lens-positions">
              <div><strong>עמדת התביעה:</strong> ${escapeHtml(item.prosecutionView)}</div>
              <div><strong>עמדת ההגנה:</strong> ${escapeHtml(item.defenseView)}</div>
            </div>
            <div class="lens-citations">
              <span style="font-weight:700; color:var(--ink-muted);">אסמכתאות ליבה:</span>
              ${chips}
            </div>
            ${
              item.precedentsNote
                ? `<div class="lens-precedents-strip">${escapeHtml(item.precedentsNote)}</div>`
                : ""
            }
          </article>
        `;
      })
      .join("");
  }

  /* ========================================================================
     Verdict Reader (#verdict)
     ======================================================================== */
  function buildTocMarkup(tocItems) {
    if (!tocItems || !tocItems.length) return "<li>אין כותרות משנה</li>";
    return tocItems
      .map(
        (t) =>
          `<li><a href="#${escapeHtml(t.id)}" class="toc-link level-${t.level}" data-toc-target="${escapeHtml(t.id)}">${escapeHtml(t.text)}</a></li>`
      )
      .join("");
  }

  function renderVerdict(key) {
    state.verdictKey = key;
    document.querySelectorAll("[data-verdict-key]").forEach((btn) => {
      const active = btn.getAttribute("data-verdict-key") === key;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });

    if (!state.legalContent || !state.legalContent[key]) return;
    const entry = state.legalContent[key];
    els.verdictProse.innerHTML = entry.html;
    const tocHtml = buildTocMarkup(entry.toc);
    els.verdictTocList.innerHTML = tocHtml;
    els.verdictTocMobile.innerHTML = tocHtml;
    attachVerdictTocSpy();
  }

  function attachVerdictTocSpy() {
    if (verdictSpyObserver) verdictSpyObserver.disconnect();
    const headings = els.verdictProse.querySelectorAll("h2[id], h3[id]");
    if (!headings.length) return;
    verdictSpyObserver = new IntersectionObserver(
      (entries) => {
        for (const ent of entries) {
          if (ent.isIntersecting) {
            const id = ent.target.id;
            document.querySelectorAll("#verdict-toc-list .toc-link").forEach((lnk) => {
              lnk.classList.toggle("is-active", lnk.getAttribute("data-toc-target") === id);
            });
            break;
          }
        }
      },
      { rootMargin: "-90px 0px -75% 0px" }
    );
    headings.forEach((h) => verdictSpyObserver.observe(h));
  }

  function jumpToSectionInElement(containerEl, secId) {
    if (!containerEl || !secId) return;
    const el = containerEl.querySelector(`#${CSS.escape(secId)}`);
    if (!el) return;
    el.scrollIntoView({ behavior: "smooth", block: "start" });
    el.classList.remove("is-jump-highlighted");
    void el.offsetWidth;
    el.classList.add("is-jump-highlighted");
  }

  /* ========================================================================
     Transparency & GitHub Releases (#transparency)
     ======================================================================== */
  function renderMissingAndReleases() {
    if (state.legalContent && state.legalContent.missing_report) {
      els.missingReportProse.innerHTML = state.legalContent.missing_report.html;
    }
    const manifest = state.releasesManifest;
    if (!manifest || !manifest.releases) return;

    const isLocal = window.ARCHIVE_CONFIG.isLocalHost();
    const repo = window.ARCHIVE_CONFIG.detectGithubRepo();

    els.releasesGrid.innerHTML = manifest.releases
      .map((rel) => {
        const actionUrl = isLocal
          ? `#archive/cat/${encodeURIComponent(rel.category)}`
          : window.ARCHIVE_CONFIG.getReleaseTagUrl(rel.tag);
        const actionText = isLocal
          ? "סינון קבצי הקטגוריה במאגר"
          : repo
          ? "פתיחת חבילת Release ב-GitHub"
          : "סינון קבצי הקטגוריה במאגר";
        const targetAttr = !isLocal && repo ? 'target="_blank" rel="noopener"' : "";

        return `
          <div class="release-card">
            <div>
              <span class="release-tag-code">${escapeHtml(rel.tag)}</span>
              <h3 class="release-title">${escapeHtml(rel.label_he)}</h3>
            </div>
            <div class="release-stats">
              <span><strong class="mono-num">${formatNumber(rel.file_count)}</strong> קבצי PDF</span>
              <span class="mono-num">${rel.total_mb} MB (מקס׳ ${rel.max_file_mb} MB)</span>
            </div>
            <div>
              <a class="btn btn-secondary btn-sm" href="${actionUrl}" ${targetAttr} data-release-cat="${escapeHtml(rel.category)}">${actionText}</a>
            </div>
          </div>
        `;
      })
      .join("");
  }

  /* ========================================================================
     784-Document Archival Explorer (#archive)
     ======================================================================== */
  function initArchiveControls() {
    const catOrder = [
      ["all", "הכול"],
      ["05_protocols_verbatim", "תמלילי פרוטוקול"],
      ["01_pleadings", "כתבי טענות ובקשות"],
      ["02_district_decisions", "החלטות מחוזי"],
      ["03_supreme_decisions", "החלטות עליון"],
      ["04_protocols_summary", "פרוטוקולים מסכמים"],
      ["06_official_exhibits", "מוצגים ונספחים"],
    ];

    const counts = { all: state.catalog.length };
    const years = new Set();
    state.catalog.forEach((d) => {
      counts[d.category] = (counts[d.category] || 0) + 1;
      years.add(d.year);
    });

    els.categoryPills.innerHTML = catOrder
      .map(
        ([key, label]) => `
        <button type="button" class="pill-btn ${key === "all" ? "is-active" : ""}" data-cat-filter="${key}">
          <span>${label}</span>
          <span class="pill-count">(${formatNumber(counts[key] || 0)})</span>
        </button>`
      )
      .join("");

    const sortedYears = Array.from(years)
      .filter((y) => y !== "0000")
      .sort((a, b) => b.localeCompare(a));
    if (years.has("0000")) sortedYears.push("0000");

    sortedYears.forEach((y) => {
      const opt = document.createElement("option");
      opt.value = y;
      opt.textContent = y === "0000" ? "ללא תאריך בקובץ" : y;
      els.yearSelect.appendChild(opt);
    });

    let debounceTimer = null;
    els.searchInput.addEventListener("input", () => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => {
        state.filterText = els.searchInput.value.trim();
        state.currentPage = 1;
        applyArchiveFilters();
      }, 120);
    });

    els.yearSelect.addEventListener("change", () => {
      state.filterYear = els.yearSelect.value;
      state.currentPage = 1;
      applyArchiveFilters();
    });

    els.sortSelect.addEventListener("change", () => {
      state.sortMode = els.sortSelect.value;
      state.currentPage = 1;
      applyArchiveFilters();
    });

    els.categoryPills.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-cat-filter]");
      if (!btn) return;
      state.filterCat = btn.getAttribute("data-cat-filter");
      state.currentPage = 1;
      updateCategoryPillStates();
      applyArchiveFilters();
    });

    els.resetBtn.addEventListener("click", () => {
      state.filterText = "";
      state.filterCat = "all";
      state.filterYear = "all";
      state.sortMode = "date_desc";
      state.currentPage = 1;
      els.searchInput.value = "";
      els.yearSelect.value = "all";
      els.sortSelect.value = "date_desc";
      updateCategoryPillStates();
      applyArchiveFilters();
    });

    els.pagePrevBtn.addEventListener("click", () => {
      if (state.currentPage > 1) {
        state.currentPage--;
        renderArchivePage();
      }
    });

    els.pageNextBtn.addEventListener("click", () => {
      const totalPages = Math.max(1, Math.ceil(state.filteredDocs.length / PAGE_SIZE));
      if (state.currentPage < totalPages) {
        state.currentPage++;
        renderArchivePage();
      }
    });
  }

  function updateCategoryPillStates() {
    document.querySelectorAll("[data-cat-filter]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.getAttribute("data-cat-filter") === state.filterCat);
    });
  }

  function applyArchiveFilters() {
    const q = state.filterText.toLowerCase();
    const isPureNum = /^\d{1,5}$/.test(q);
    const targetPageNum = isPureNum ? parseInt(q, 10) : null;
    let protoMatchesCount = 0;

    let list = state.catalog.filter((d) => {
      if (state.filterCat !== "all" && d.category !== state.filterCat) return false;
      if (state.filterYear !== "all" && d.year !== state.filterYear) return false;
      if (!q) return true;

      if (targetPageNum !== null) {
        const inRange =
          d.proto_page_start !== null &&
          d.proto_page_end !== null &&
          targetPageNum >= d.proto_page_start &&
          targetPageNum <= d.proto_page_end;
        if (inRange) {
          protoMatchesCount++;
          return true;
        }
      }

      const hay = `${d.display_title} ${d.raw_title} ${d.witness_hint} ${d.doc_id} ${(d.sources || []).join(" ")} ${d.snippet}`.toLowerCase();
      return hay.includes(q);
    });

    if (targetPageNum !== null && protoMatchesCount > 0) {
      els.protoMatchBanner.hidden = false;
      els.protoMatchBanner.textContent = `החיפוש התאים לעמוד פרוטוקול ${formatNumber(targetPageNum)} - נמצאו ${protoMatchesCount} תמלילים בטווח זה.`;
    } else {
      els.protoMatchBanner.hidden = true;
    }

    list = list.slice();
    list.sort((a, b) => {
      if (state.sortMode === "date_asc") {
        return a.date.localeCompare(b.date) || a.doc_id.localeCompare(b.doc_id);
      }
      if (state.sortMode === "proto_asc") {
        const ap = a.proto_page_start ?? 9999999;
        const bp = b.proto_page_start ?? 9999999;
        return ap - bp || a.date.localeCompare(b.date);
      }
      if (state.sortMode === "pages_desc") {
        return (b.pages || 0) - (a.pages || 0);
      }
      const ad = a.date === "0000-00-00" ? "0000" : a.date;
      const bd = b.date === "0000-00-00" ? "0000" : b.date;
      return bd.localeCompare(ad) || a.doc_id.localeCompare(b.doc_id);
    });

    state.filteredDocs = list;
    renderArchivePage();
  }

  function renderArchivePage() {
    const total = state.filteredDocs.length;
    const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    if (state.currentPage > totalPages) state.currentPage = totalPages;

    const startIdx = (state.currentPage - 1) * PAGE_SIZE;
    const endIdx = Math.min(startIdx + PAGE_SIZE, total);
    const slice = state.filteredDocs.slice(startIdx, endIdx);

    els.archiveCountLabel.textContent = `מציג ${formatNumber(total)} מסמכים מתוך ${formatNumber(state.catalog.length)}`;
    els.archivePageLabel.textContent = `עמוד ${state.currentPage} / ${totalPages}`;
    els.pageIndicator.textContent = `${state.currentPage} / ${totalPages}`;
    els.archiveRangeFooter.textContent = total ? `רשומות ${startIdx + 1}–${endIdx} מתוך ${total}` : "0 תוצאות";
    els.pagePrevBtn.disabled = state.currentPage <= 1;
    els.pageNextBtn.disabled = state.currentPage >= totalPages;

    if (!slice.length) {
      els.archiveRowsContainer.innerHTML = `
        <div class="archive-row" style="grid-template-columns: 1fr; text-align: center; padding: 2rem;">
          <div>
            <strong>לא נמצאו מסמכים התואמים לחיפוש הנוכחי.</strong>
            <div style="margin-top: 0.4rem; color: var(--ink-muted);">נסה לנקות את הסינון או לחפש לפי תאריך, שם עד או מספר עמוד פרוטוקול.</div>
          </div>
        </div>
      `;
      return;
    }

    els.archiveRowsContainer.innerHTML = slice
      .map((d) => {
        const protoRange =
          d.proto_page_start !== null && d.proto_page_end !== null
            ? `<div>פרוטוקול: <span class="mono-num">${formatNumber(d.proto_page_start)}–${formatNumber(d.proto_page_end)}</span></div>`
            : "";
        const closedBadge = d.closed_doors_notice
          ? `<span class="status-badge badge-split" style="font-size:0.72rem; margin-inline-start:0.35rem;">איזכור דלתיים סגורות</span>`
          : "";
        const pdfUrl = window.ARCHIVE_CONFIG.getPdfUrl(d);

        return `
          <div class="archive-row">
            <div class="mono-num" style="font-size:0.84rem; color: var(--ink-muted);">${escapeHtml(formatHeDate(d.date))}</div>
            <div><span class="cat-tag">${escapeHtml(d.category_label)}</span></div>
            <div>
              <div class="doc-title-main">${escapeHtml(d.display_title)}${closedBadge}</div>
              ${d.snippet ? `<div class="doc-snippet">${escapeHtml(d.snippet)}</div>` : ""}
              <div style="margin-top:0.2rem; font-size:0.76rem; color:var(--ink-muted);">
                <span class="mono-num">${escapeHtml(d.doc_id)}</span>
              </div>
            </div>
            <div class="doc-meta-cell">
              <div><span class="mono-num">${formatNumber(d.pages)}</span> עמ׳ PDF (<span class="mono-num">${d.size_mb} MB</span>)</div>
              ${protoRange}
            </div>
            <div class="doc-actions-cell">
              <button type="button" class="btn btn-primary btn-sm" data-open-doc="${escapeHtml(d.doc_id)}">קריאת טקסט מלא</button>
              <a href="${pdfUrl}" class="btn btn-secondary btn-sm" target="_blank" rel="noopener">הורדת PDF</a>
            </div>
          </div>
        `;
      })
      .join("");
  }

  /* ========================================================================
     Native <dialog closedby="any"> Document Reader
     ======================================================================== */
  function installDialogLightDismissFallback(dialog) {
    if ("closedBy" in HTMLDialogElement.prototype) return;
    const outside = (e) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    let pressedOutside = false;
    dialog.addEventListener("pointerdown", (e) => {
      pressedOutside = outside(e);
    });
    dialog.addEventListener("pointerup", (e) => {
      if (pressedOutside && outside(e)) dialog.close();
    });
  }

  async function openDocument(docId, updateHash = true) {
    const doc = state.byId.get(docId);
    if (!doc) return;

    if (!window.location.hash.startsWith("#doc/")) {
      state.lastNonDocHash = window.location.hash || `#${state.activeView}`;
    }
    state.activeDocId = docId;

    if (updateHash) {
      history.pushState(null, "", `#doc/${encodeURIComponent(docId)}`);
    }

    els.drawerTitle.textContent = doc.display_title;
    const protoText =
      doc.proto_page_start !== null ? `עמודי פרוטוקול: ${formatNumber(doc.proto_page_start)}–${formatNumber(doc.proto_page_end)}` : "";
    els.drawerMetaStrip.innerHTML = `
      <span>קטגוריה: <strong>${escapeHtml(doc.category_label)}</strong></span>
      <span>תאריך: <strong class="mono-num">${escapeHtml(formatHeDate(doc.date))}</strong></span>
      <span>עמודי PDF: <strong class="mono-num">${formatNumber(doc.pages)}</strong> (<span class="mono-num">${doc.size_mb} MB</span>)</span>
      ${protoText ? `<span>${protoText}</span>` : ""}
      <span>מקור: <span class="mono-num">${escapeHtml((doc.sources || []).join(", "))}</span></span>
      <span title="${escapeHtml(doc.sha256)}">SHA-256: <span class="mono-num">${escapeHtml((doc.sha256 || "").slice(0, 12))}…</span></span>
    `;

    els.drawerPdfLink.href = window.ARCHIVE_CONFIG.getPdfUrl(doc);
    els.drawerSearchInput.value = "";
    els.drawerMatchInfo.textContent = "";
    state.drawerMatches = [];
    state.drawerMatchIdx = -1;
    els.drawerBody.innerHTML = `<p style="padding:1rem; color:var(--ink-muted);">טוען את הטקסט המלא של ${escapeHtml(doc.doc_id)}…</p>`;

    if (!els.docDialog.open) {
      els.docDialog.showModal();
    }

    try {
      let text = state.textCache.get(docId);
      if (!text) {
        const resp = await fetch(`./data/texts/${encodeURIComponent(docId)}.txt`);
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        text = await resp.text();
        state.textCache.set(docId, text);
      }
      if (state.activeDocId !== docId) return;
      renderDrawerText(text, "");
      els.drawerBody.scrollTop = 0;
    } catch (err) {
      els.drawerBody.innerHTML = `<p style="padding:1rem; color:var(--split-ink);">שגיאה בטעינת הטקסט (${escapeHtml(err.message)}).</p>`;
    }
  }

  function highlightMatches(escapedLine, queryLower, queryLen) {
    if (!queryLower) return escapedLine;
    const lower = escapedLine.toLowerCase();
    let idx = lower.indexOf(queryLower);
    if (idx === -1) return escapedLine;
    let out = "";
    let last = 0;
    while (idx !== -1) {
      out += escapedLine.slice(last, idx);
      out += `<mark>${escapedLine.slice(idx, idx + queryLen)}</mark>`;
      last = idx + queryLen;
      idx = lower.indexOf(queryLower, last);
    }
    out += escapedLine.slice(last);
    return out;
  }

  function renderDrawerText(rawText, searchQuery) {
    const qEsc = searchQuery ? escapeHtml(searchQuery) : "";
    const qLower = qEsc.toLowerCase();
    const qLen = qEsc.length;

    const normalizer = window.COURT_TEXT_NORMALIZER;
    const items = normalizer
      ? normalizer.formatDocumentItems(rawText, state.drawerRawMode)
      : String(rawText || "")
          .split(/\r?\n/)
          .filter((l) => l && !l.startsWith("=== DOC_ID:"))
          .map((l) => ({ type: "line", num: "", text: l, isPara: false }));

    const chunks = [];
    for (let i = 0; i < items.length; i++) {
      const it = items[i];
      if (it.type === "divider") {
        chunks.push(`<div class="doc-page-divider">${escapeHtml(it.text)}</div>`);
      } else {
        const escapedBody = escapeHtml(it.text);
        const renderedBody = qLower ? highlightMatches(escapedBody, qLower, qLen) : escapedBody;
        const rowCls = it.isPara ? "doc-line-row is-para" : "doc-line-row";
        chunks.push(
          `<div class="${rowCls}"><span class="doc-line-num">${escapeHtml(it.num)}</span><span class="doc-line-text">${renderedBody || "&nbsp;"}</span></div>`
        );
      }
    }

    els.drawerBody.innerHTML = chunks.join("");
    state.drawerMatches = Array.from(els.drawerBody.querySelectorAll("mark"));
    if (searchQuery) {
      if (state.drawerMatches.length) {
        state.drawerMatchIdx = 0;
        focusDrawerMatch(0);
      } else {
        state.drawerMatchIdx = -1;
        els.drawerMatchInfo.textContent = "0 התאמות";
      }
    } else {
      state.drawerMatchIdx = -1;
      els.drawerMatchInfo.textContent = "";
    }
  }

  function focusDrawerMatch(idx) {
    if (!state.drawerMatches.length) return;
    state.drawerMatches.forEach((m) => m.classList.remove("is-current"));
    const wrapped = (idx + state.drawerMatches.length) % state.drawerMatches.length;
    state.drawerMatchIdx = wrapped;
    const target = state.drawerMatches[wrapped];
    target.classList.add("is-current");
    target.scrollIntoView({ block: "center", behavior: "smooth" });
    els.drawerMatchInfo.textContent = `${wrapped + 1} / ${state.drawerMatches.length}`;
  }

  /* ========================================================================
     Routing & Global Events
     ======================================================================== */
  function handleHash() {
    const rawHash = decodeURIComponent(window.location.hash || "#home");
    if (rawHash.startsWith("#doc/")) {
      const docId = rawHash.slice("#doc/".length);
      if (state.byId.has(docId)) {
        openDocument(docId, false);
        return;
      }
    } else if (els.docDialog && els.docDialog.open) {
      els.docDialog.close();
    }

    if (rawHash === "#home" || rawHash === "#overview" || rawHash === "") {
      navigateToView("home", { updateHash: false });
      return;
    }

    if (rawHash === "#cases" || rawHash.startsWith("#cases/")) {
      const cid = rawHash.split("/")[1];
      if (cid && window.CASES_EXPLORER?.[cid]) {
        state.activeCaseId = cid;
      }
      navigateToView("cases", {
        updateHash: false,
        hashOverride: `#cases/${state.activeCaseId}`,
        onAfterUpdate: () => renderActiveCase(),
      });
      return;
    }

    if (rawHash === "#timelines" || rawHash.startsWith("#timelines/")) {
      const sub = rawHash.split("/")[1];
      if (sub === "events" || sub === "legal" || sub === "both") {
        state.timelineTrack = sub;
      }
      navigateToView("timelines", {
        updateHash: false,
        hashOverride: sub ? `#timelines/${state.timelineTrack}` : "#timelines",
        onAfterUpdate: () => renderHomeTimeline(),
      });
      return;
    }

    if (rawHash === "#figures") {
      navigateToView("figures", {
        updateHash: false,
        onAfterUpdate: () => renderHomeFigures(),
      });
      return;
    }

    if (rawHash === "#dual-lens") {
      navigateToView("dual-lens", { updateHash: false });
      return;
    }

    if (rawHash === "#verdict" || rawHash.startsWith("#verdict/")) {
      const sub = rawHash.split("/")[1];
      const map = { hakraa: "verdict_hakraa", gezer: "verdict_gezer", complete: "verdict_complete" };
      const key = map[sub] || state.verdictKey;
      navigateToView("verdict", {
        updateHash: false,
        hashOverride: sub ? `#verdict/${sub}` : "#verdict",
        onAfterUpdate: () => renderVerdict(key),
      });
      return;
    }

    if (rawHash.startsWith("#syntheses/")) {
      const axis = rawHash.slice("#syntheses/".length);
      const map = {
        preliminary: "case_preliminary",
        case_4000: "case_4000",
        case_2000: "case_2000",
        case_1000: "case_1000",
      };
      if (map[axis]) state.activeCaseId = map[axis];
      navigateToView("cases", {
        updateHash: false,
        onAfterUpdate: () => {
          renderActiveCase();
          els.caseSynthesisProse.scrollIntoView({ behavior: "smooth" });
        },
      });
      return;
    }

    if (rawHash === "#archive" || rawHash.startsWith("#archive/cat/")) {
      if (rawHash.startsWith("#archive/cat/")) {
        state.filterCat = rawHash.slice("#archive/cat/".length);
        state.currentPage = 1;
        updateCategoryPillStates();
        applyArchiveFilters();
      }
      navigateToView("archive", { updateHash: false });
      return;
    }

    if (rawHash === "#transparency") {
      navigateToView("transparency", { updateHash: false });
    }
  }

  function setupEventListeners() {
    // View navigation buttons
    document.addEventListener("click", (e) => {
      const navBtn = e.target.closest("[data-nav-view]");
      if (navBtn) {
        e.preventDefault();
        const target = navBtn.getAttribute("data-nav-view");
        if (target === "cases") {
          navigateToView("cases", {
            hashOverride: `#cases/${state.activeCaseId}`,
            onAfterUpdate: () => renderActiveCase(),
          });
        } else {
          navigateToView(target);
        }
        return;
      }

      const openCaseBtn = e.target.closest("[data-open-case]");
      if (openCaseBtn) {
        e.preventDefault();
        const cid = openCaseBtn.getAttribute("data-open-case");
        if (window.CASES_EXPLORER?.[cid]) state.activeCaseId = cid;
        navigateToView("cases", {
          hashOverride: `#cases/${state.activeCaseId}`,
          onAfterUpdate: () => renderActiveCase(),
        });
        return;
      }

      const figCatBtn = e.target.closest("[data-figure-cat]");
      if (figCatBtn) {
        e.preventDefault();
        state.figureFilter = figCatBtn.getAttribute("data-figure-cat") || "all";
        renderHomeFigures();
        return;
      }

      const tlTrackBtn = e.target.closest("[data-tl-track]");
      if (tlTrackBtn) {
        e.preventDefault();
        const nextTrack = tlTrackBtn.getAttribute("data-tl-track") || "events";
        const shouldScroll = tlTrackBtn.getAttribute("data-tl-scroll") === "true";
        state.timelineTrack = nextTrack;
        state.timelineAllExpanded = false;
        const tlData = window.TRIAL_TIMELINES;
        if (tlData && state.timelineCaseFilter !== "all") {
          const trackItems =
            nextTrack === "events"
              ? tlData.events || []
              : nextTrack === "legal"
              ? tlData.legal || []
              : [...(tlData.events || []), ...(tlData.legal || [])];
          if (!trackItems.some((item) => item.caseId === state.timelineCaseFilter)) {
            state.timelineCaseFilter = "all";
          }
        }
        renderHomeTimeline();
        if (shouldScroll) {
          (document.getElementById("timeline-track-bar") || document.getElementById("timelines-heading"))?.scrollIntoView({ behavior: "smooth", block: "start" });
        }
        return;
      }

      const tlCaseBtn = e.target.closest("[data-tl-case]");
      if (tlCaseBtn) {
        e.preventDefault();
        state.timelineCaseFilter = tlCaseBtn.getAttribute("data-tl-case") || "all";
        state.timelineAllExpanded = false;
        renderHomeTimeline();
        return;
      }

      const selectCaseBtn = e.target.closest("[data-select-case]");
      if (selectCaseBtn) {
        e.preventDefault();
        const cid = selectCaseBtn.getAttribute("data-select-case");
        if (window.CASES_EXPLORER?.[cid]) {
          state.activeCaseId = cid;
          history.replaceState(null, "", `#cases/${cid}`);
          state.lastNonDocHash = `#cases/${cid}`;
          renderActiveCase();
        }
        return;
      }

      const jumpSyn = e.target.closest("[data-jump-synthesis]");
      if (jumpSyn) {
        e.preventDefault();
        const [synKey, secId] = jumpSyn.getAttribute("data-jump-synthesis").split("|");
        if (els.caseSynthesisProse) {
          jumpToSectionInElement(els.caseSynthesisProse, secId);
        }
        return;
      }

      const jumpVer = e.target.closest("[data-jump-verdict]");
      if (jumpVer) {
        e.preventDefault();
        const [vKey, secId] = jumpVer.getAttribute("data-jump-verdict").split("|");
        const vSub = vKey === "verdict_gezer" ? "gezer" : vKey === "verdict_complete" ? "complete" : "hakraa";
        navigateToView("verdict", {
          scrollTop: false,
          focusHeading: false,
          hashOverride: `#verdict/${vSub}`,
          onAfterUpdate: () => renderVerdict(vKey),
          onTransitionDone: () => jumpToSectionInElement(els.verdictProse, secId),
        });
        return;
      }

      const openBtn = e.target.closest("[data-open-doc]");
      if (openBtn) {
        e.preventDefault();
        openDocument(openBtn.getAttribute("data-open-doc"), true);
        return;
      }

      const citeLink = e.target.closest("a.cite-chip[data-doc-id]");
      if (citeLink) {
        e.preventDefault();
        openDocument(citeLink.getAttribute("data-doc-id"), true);
        return;
      }

      const intRoute = e.target.closest("a.internal-route-link");
      if (intRoute) {
        e.preventDefault();
        window.location.hash = intRoute.getAttribute("href");
        return;
      }

      const tocLink = e.target.closest("a.toc-link[data-toc-target]");
      if (tocLink) {
        e.preventDefault();
        jumpToSectionInElement(els.verdictProse, tocLink.getAttribute("data-toc-target"));
        return;
      }

      const relCat = e.target.closest("[data-release-cat]");
      if (relCat && relCat.getAttribute("href").startsWith("#archive/cat/")) {
        e.preventDefault();
        state.filterCat = relCat.getAttribute("data-release-cat");
        state.currentPage = 1;
        updateCategoryPillStates();
        applyArchiveFilters();
        navigateToView("archive", { hashOverride: `#archive/cat/${state.filterCat}` });
      }
    });

    // Expand / Collapse All components in Cases Explorer
    els.toggleAllBtn.addEventListener("click", () => {
      state.allComponentsExpanded = !state.allComponentsExpanded;
      els.caseComponentsStack.querySelectorAll("details.comp-details").forEach((det) => {
        det.open = state.allComponentsExpanded;
      });
      els.toggleAllBtn.setAttribute("aria-expanded", String(state.allComponentsExpanded));
      els.toggleAllBtn.textContent = state.allComponentsExpanded ? "כיווץ כל הפירוטים" : "הרחבת כל הפירוטים בתוך התיק";
    });

    // Keep Expand/Collapse All button state synced with individual toggles
    els.caseComponentsStack.addEventListener(
      "toggle",
      (e) => {
        if (!e.target.matches("details.comp-details")) return;
        const allDetails = Array.from(els.caseComponentsStack.querySelectorAll("details.comp-details"));
        const allOpen = allDetails.length > 0 && allDetails.every((d) => d.open);
        state.allComponentsExpanded = allOpen;
        els.toggleAllBtn.setAttribute("aria-expanded", String(allOpen));
        els.toggleAllBtn.textContent = allOpen ? "כיווץ כל הפירוטים" : "הרחבת כל הפירוטים בתוך התיק";
      },
      { capture: true }
    );

    if (els.tlToggleAllBtn && els.homeTimelineVertical) {
      els.tlToggleAllBtn.addEventListener("click", () => {
        state.timelineAllExpanded = !state.timelineAllExpanded;
        els.homeTimelineVertical.querySelectorAll("details.v-tl-details").forEach((det) => {
          det.open = state.timelineAllExpanded;
        });
        syncTimelineToggleBtn();
      });

      els.homeTimelineVertical.addEventListener(
        "toggle",
        (e) => {
          if (!e.target.matches("details.v-tl-details")) return;
          syncTimelineToggleBtn();
        },
        { capture: true }
      );
    }

    els.jumpTopCaseBtn.addEventListener("click", () => {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });

    // Dual-lens segmented switch
    document.querySelectorAll("[data-lens-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.lensMode = btn.getAttribute("data-lens-mode");
        document.querySelectorAll("[data-lens-mode]").forEach((b) => b.classList.toggle("is-active", b === btn));
        renderDualLens();
      });
    });

    // Verdict subtabs & tools
    document.querySelectorAll("[data-verdict-key]").forEach((btn) => {
      btn.addEventListener("click", () => renderVerdict(btn.getAttribute("data-verdict-key")));
    });
    els.fontDecBtn.addEventListener("click", () => {
      state.proseScale = Math.max(0.85, +(state.proseScale - 0.08).toFixed(2));
      document.documentElement.style.setProperty("--prose-scale", state.proseScale);
    });
    els.fontIncBtn.addEventListener("click", () => {
      state.proseScale = Math.min(1.4, +(state.proseScale + 0.08).toFixed(2));
      document.documentElement.style.setProperty("--prose-scale", state.proseScale);
    });
    els.printVerdictBtn.addEventListener("click", () => window.print());

    // Quick jump form in masthead
    els.quickJumpForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const q = els.quickJumpInput.value.trim();
      if (!q) return;
      if (state.byId.has(q)) {
        openDocument(q, true);
        return;
      }
      if (state.srcToId.has(q)) {
        openDocument(state.srcToId.get(q), true);
        return;
      }
      els.searchInput.value = q;
      state.filterText = q;
      state.filterCat = "all";
      state.filterYear = "all";
      els.yearSelect.value = "all";
      updateCategoryPillStates();
      applyArchiveFilters();
      navigateToView("archive");
    });

    // RTL keyboard navigation across top navigation tabs
    if (els.primaryNav) {
      els.primaryNav.addEventListener("keydown", (e) => {
        const current = e.target.closest('.nav-tab[role="tab"]');
        if (!current) return;
        const tabs = Array.from(els.primaryNav.querySelectorAll('.nav-tab[role="tab"]'));
        const idx = tabs.indexOf(current);
        if (idx === -1) return;
        let nextIdx = -1;
        if (e.key === "ArrowLeft") nextIdx = (idx + 1) % tabs.length;
        else if (e.key === "ArrowRight") nextIdx = (idx - 1 + tabs.length) % tabs.length;
        else if (e.key === "Home") nextIdx = 0;
        else if (e.key === "End") nextIdx = tabs.length - 1;
        if (nextIdx !== -1) {
          e.preventDefault();
          tabs[nextIdx].focus();
          tabs[nextIdx].click();
        }
      });
    }

    // Native <dialog> close & light-dismiss handling
    installDialogLightDismissFallback(els.docDialog);
    els.drawerCloseBtn.addEventListener("click", () => els.docDialog.close());
    els.docDialog.addEventListener("close", () => {
      state.activeDocId = null;
      if (window.location.hash.startsWith("#doc/")) {
        history.replaceState(null, "", state.lastNonDocHash || `#${state.activeView}`);
      }
    });

    let drawerSearchTimer = null;
    els.drawerSearchInput.addEventListener("input", () => {
      clearTimeout(drawerSearchTimer);
      drawerSearchTimer = setTimeout(() => {
        if (!state.activeDocId) return;
        const txt = state.textCache.get(state.activeDocId);
        if (txt) renderDrawerText(txt, els.drawerSearchInput.value.trim());
      }, 140);
    });
    els.drawerSearchInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        focusDrawerMatch(state.drawerMatchIdx + (e.shiftKey ? -1 : 1));
      }
    });
    els.drawerNextMatch.addEventListener("click", () => focusDrawerMatch(state.drawerMatchIdx + 1));
    els.drawerPrevMatch.addEventListener("click", () => focusDrawerMatch(state.drawerMatchIdx - 1));
    if (els.drawerRawToggle) {
      els.drawerRawToggle.addEventListener("click", () => {
        state.drawerRawMode = !state.drawerRawMode;
        els.drawerRawToggle.setAttribute("aria-pressed", String(state.drawerRawMode));
        els.drawerRawToggle.textContent = state.drawerRawMode ? "תצוגה מתוקנת" : "חילוץ גולמי";
        if (state.activeDocId) {
          const txt = state.textCache.get(state.activeDocId);
          if (txt) renderDrawerText(txt, els.drawerSearchInput.value.trim());
        }
      });
    }

    window.addEventListener("hashchange", handleHash);
  }

  /* ========================================================================
     Bootstrap
     ======================================================================== */
  async function boot() {
    els.themeToggle = $("theme-toggle");
    els.themeToggleLabel = $("theme-toggle-label");
    els.primaryNav = $("primary-nav");
    els.quickJumpForm = $("quick-jump-form");
    els.quickJumpInput = $("quick-jump-input");

    els.homeIntroGrid = $("home-intro-grid");
    els.homeScorecardsGrid = $("home-scorecards-grid");
    els.figuresFilterBar = $("figures-filter-bar");
    els.homeFiguresContainer = $("home-figures-container");
    els.homeInfographicsGrid = $("home-infographics-grid");
    els.timelineTrackBar = $("timeline-track-bar");
    els.timelineCasePills = $("timeline-case-pills");
    els.tlToggleAllBtn = $("tl-toggle-all-btn");
    els.homeTimelineVertical = $("home-timeline-vertical");

    els.caseSwitcherBar = $("case-switcher-bar");
    els.caseHeroContainer = $("case-hero-container");
    els.caseCastContainer = $("case-cast-container");
    els.casePrecedentsContainer = $("case-precedents-container");
    els.caseComponentsCount = $("case-components-count");
    els.toggleAllBtn = $("toggle-all-components-btn");
    els.caseComponentsStack = $("case-components-stack");
    els.caseSynthesisTitle = $("case-synthesis-title");
    els.caseSynthesisMeta = $("case-synthesis-meta");
    els.caseSynthesisProse = $("case-synthesis-prose");
    els.jumpTopCaseBtn = $("jump-top-case-btn");

    els.dualLensContainer = $("dual-lens-container");
    els.verdictBenchStrip = $("verdict-bench-strip");
    els.verdictProbStrip = $("verdict-prob-strip");
    els.verdictProse = $("verdict-prose");
    els.verdictTocList = $("verdict-toc-list");
    els.verdictTocMobile = $("verdict-toc-mobile");
    els.fontDecBtn = $("font-dec-btn");
    els.fontIncBtn = $("font-inc-btn");
    els.printVerdictBtn = $("print-verdict-btn");

    els.searchInput = $("archive-search-input");
    els.yearSelect = $("archive-year-select");
    els.sortSelect = $("archive-sort-select");
    els.resetBtn = $("archive-reset-btn");
    els.categoryPills = $("archive-category-pills");
    els.protoMatchBanner = $("proto-match-banner");
    els.archiveCountLabel = $("archive-count-label");
    els.archivePageLabel = $("archive-page-label");
    els.archiveRowsContainer = $("archive-rows-container");
    els.archiveRangeFooter = $("archive-range-footer");
    els.pagePrevBtn = $("page-prev-btn");
    els.pageNextBtn = $("page-next-btn");
    els.pageIndicator = $("page-indicator");

    els.releasesGrid = $("releases-grid");
    els.missingReportProse = $("missing-report-prose");
    els.footerEnvStatus = $("footer-env-status");

    els.docDialog = $("doc-dialog");
    els.drawerTitle = $("drawer-doc-title");
    els.drawerMetaStrip = $("drawer-meta-strip");
    els.drawerCloseBtn = $("drawer-close-btn");
    els.drawerSearchInput = $("drawer-search-input");
    els.drawerPrevMatch = $("drawer-prev-match");
    els.drawerNextMatch = $("drawer-next-match");
    els.drawerMatchInfo = $("drawer-match-info");
    els.drawerRawToggle = $("drawer-raw-toggle");
    els.drawerPdfLink = $("drawer-pdf-link");
    els.drawerBody = $("drawer-body");

    initTheme();
    renderHomeOverview();
    renderDualLens();
    renderVerdictBenchStrip();
    renderVerdictProbStrip();
    setupEventListeners();

    const isLocal = window.ARCHIVE_CONFIG.isLocalHost();
    const repo = window.ARCHIVE_CONFIG.detectGithubRepo();
    els.footerEnvStatus.textContent = isLocal
      ? "Local Archive Mode (/local-releases)"
      : repo
      ? `GitHub Pages + Releases (${repo})`
      : "GitHub Pages Ready";

    try {
      const [catResp, lcResp, relResp] = await Promise.all([
        fetch("./data/catalog_web.json"),
        fetch("./data/legal_content.json"),
        fetch("./data/releases_manifest.json"),
      ]);
      if (!catResp.ok || !lcResp.ok || !relResp.ok) {
        throw new Error("נכשלה טעינת קובצי הנתונים מהשרת המקומי.");
      }

      const [catData, lcData, relData] = await Promise.all([
        catResp.json(),
        lcResp.json(),
        relResp.json(),
      ]);

      state.catalog = catData.documents || [];
      state.catalog.forEach((d) => {
        state.byId.set(d.doc_id, d);
        (d.sources || []).forEach((s) => {
          if (!state.srcToId.has(s)) state.srcToId.set(s, d.doc_id);
        });
      });

      state.legalContent = lcData;
      state.releasesManifest = relData;

      renderActiveCase();
      renderVerdict(state.verdictKey);
      initArchiveControls();
      applyArchiveFilters();
      renderMissingAndReleases();
      handleHash();
    } catch (err) {
      els.verdictProse.innerHTML = `<p>שגיאה בטעינת הנתונים: ${escapeHtml(err.message)}.</p>`;
    }
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
