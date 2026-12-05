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
  };

  const els = {};
  let quickJumpVersion = 0;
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

  function standardHyphens(text) {
    return text.replace(/[\u05be\u2010-\u2015]/g, "-");
  }

  function editorialText(text) {
    // The published analyses mark verbatim testimony with guillemets.
    return text.replace(/«[^»]*»|[\u05be\u2010-\u2015]/g, match => match.length === 1 ? "-" : match);
  }

  function renderEditorialProse(container, html) {
    container.innerHTML = html;
    const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (!node.parentElement.closest("blockquote, q, pre")) {
        const text = editorialText(node.data);
        if (text !== node.data) node.data = text;
      }
    }
    container.querySelectorAll("a[title]").forEach(link => { link.title = editorialText(link.title); });
  }

  function formatHeDate(dateStr) {
    if (!dateStr || dateStr === "0000-00-00" || dateStr.length < 10) return "תאריך לא צוין";
    return `${dateStr.slice(8, 10)}.${dateStr.slice(5, 7)}.${dateStr.slice(0, 4)}`;
  }

  function formatNumber(n) {
    return Number(n || 0).toLocaleString("en-US");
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

    if (viewId === "home" && !els.homeIntroGrid.hasChildNodes()) renderHomeOverview();
    if (viewId === "verdict" && !els.verdictBenchStrip.hasChildNodes()) {
      renderVerdictBenchStrip();
      renderVerdictProbStrip();
    }
    if (viewId === "transparency") renderMissingAndReleases();

    document.querySelectorAll(".primary-nav .nav-tab").forEach((btn) => {
      const match = btn.getAttribute("data-nav-view") === viewId;
      btn.classList.toggle("is-active", match);
      if (match) btn.setAttribute("aria-current", "page");
      else btn.removeAttribute("aria-current");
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

    const nextHash = hashOverride || (viewId === "archive" ? buildArchiveHash() : `#${viewId}`);
    if (updateHash) quickJumpVersion++;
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
  function renderForecastItem(axis, includeEvidence, showCaseName) {
    const f = axis.forecast;
    const reasoningLink = `<a href="./methodology-stage-b.html#${escapeHtml(f.stageBSection)}">לפסיקה ולהשוואה לתיק</a>`;
    if (f.editorialPct !== undefined) {
      return `<li>
        <strong>${escapeHtml(f.label)} · <bdi>${f.editorialPct}%</bdi></strong>
        <p>${escapeHtml(f.reading)} <bdi>${100 - f.editorialPct}%</bdi> למאסר לריצוי בעבודות שירות או בכלא, במשותף.</p>
        <p>${escapeHtml(f.condition)} ${reasoningLink}</p>
        <p class="forecast-method">זו הערכת מערכת מעוגלת. השינוי משקף שיקול דעת בעקבות העיון בפסיקה, ללא הרצה חדשה של המודלים או אימות סטטיסטי.</p>
        <p class="forecast-method">האומדנים המקוריים מ-3.12.2026: עם הערות ההרכב <bdi>${axis.benchProbs.acqPct}%</bdi> ללא מאסר לריצוי ו-<bdi>${axis.benchProbs.convPct}%</bdi> למאסר לריצוי. בלעדיהן <bdi>${axis.objProbs.acqPct}%</bdi> ו-<bdi>${axis.objProbs.convPct}%</bdi>, בהתאמה.</p>
      </li>`;
    }
    const bench = axis.benchProbs[f.field];
    const objective = axis.objProbs[f.field];
    const low = Math.min(bench, objective);
    const high = Math.max(bench, objective);
    const gap = f.showGap ? ` פער של ${high - low} נקודות אחוז בין המסלולים.` : "";
    const caseName = showCaseName ? `תיק ${f.caseId.slice(5)} · ` : "";
    const links = includeEvidence ? (f.documents || []).map(doc =>
      `<a class="cite-chip" href="#doc/${escapeHtml(doc.doc_id)}" data-doc-id="${escapeHtml(doc.doc_id)}">${escapeHtml(doc.label)}</a>`
    ).join(" ") : "";
    return `<li>
      <strong>${escapeHtml(caseName + f.label)} <bdi dir="ltr">${low}%-${high}%</bdi></strong>
      <p>${escapeHtml(f.reading + gap)} ${reasoningLink}</p>
      ${includeEvidence ? `<p>${escapeHtml(f.condition)}</p>` : ""}
      ${links ? `<div class="forecast-docs">${links}</div>` : ""}
    </li>`;
  }

  function renderUpdatedForecast(caseId, includeEvidence = false) {
    const axes = window.DUAL_LENS_AXES.filter(axis => axis.forecast && (!caseId || axis.forecast.caseId === caseId));
    const items = axes.map(axis => renderForecastItem(axis, includeEvidence, !caseId)).join("");
    const modelRanges = axes.some(axis => axis.forecast.field)
      ? "הטווח בכל אישום מציג את שתי הערכות המודל, עם הערות השופטים ובלעדיהן. הוא אינו רווח סמך סטטיסטי. "
      : "";
    return `<div class="current-forecast${caseId ? "" : " forecast-overview"}">
      <p class="forecast-date">ההערכה המעודכנת ל-<time datetime="2026-12-05">5.12.2026</time> · על סמך המסמכים עד <time datetime="2026-12-03">3.12.2026</time></p>
      <ul>${items}</ul>
      <p class="forecast-method">${modelRanges}<a href="./methodology-validation.html#trial-application">יישום השיטה במשפט נתניהו</a> · <a href="./methodology-stage-a.html">בדיקת השיטה בשלב א׳</a></p>
    </div>`;
  }

  function renderProbMeter(probs, extraCls = "") {
    if (!probs) return "";
    if (Array.isArray(probs)) {
      return probs.map((charge) => renderProbMeter(charge, extraCls)).join("");
    }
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
              ${renderUpdatedForecast(sc.caseId)}
              <details class="forecast-snapshot">
                <summary>הסימולציה המקורית מ-3.12.2026</summary>
              <div class="outcome-banner ${bannerCls}">
                <strong>${escapeHtml(sc.benchOutcome)}</strong>
                <span class="vote-meter">${dots}<span>${escapeHtml(sc.benchVoteText)}</span></span>
              </div>
              ${renderProbMeter(sc.benchProbs)}
              <div class="objective-strip">
                <strong>בוחן אובייקטיבי (בניכוי השופטים):</strong> ${escapeHtml(objDisplay)}
              </div>
              <ul class="scorecard-bullets">${bullets}</ul>
              </details>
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
      { label: "כתבי טענות ובקשות", valueText: "217 קבצים (3,154 עמ׳)", pct: 28, tone: "amber" },
      { label: "החלטות מחוזי ועליון", valueText: "103 קבצים (539 עמ׳)", pct: 13, tone: "green" },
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

  }

  function normalizePersonKey(name) {
    return standardHyphens(String(name || ""))
      .replace(/^(?:כב׳\s+השופטת\s+|כב׳\s+השופט\s+|פרופ׳\s+|עו״ד\s+|ד״ר\s+|רנ״צ\s+\(דימ׳\)\s+)/g, "")
      .replace(/["'׳״]/g, "")
      .replace(/[-\s]+/g, " ")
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

  const timelineTracks = {
    events: { title: "אירועי הפרשות", icon: "hourglass" },
    legal: { title: "חקירה ומשפט", icon: "gavel" },
    both: { title: "הציר המשולב", icon: "dossiers" },
  };

  const timelineDayMonth = new Intl.DateTimeFormat("he-IL", {
    day: "numeric", month: "long", timeZone: "UTC",
  });

  function timelineDateStamp(label) {
    label = standardHyphens(label);
    const years = label.match(/(?:19|20)\d{2}/g);
    if (!years) return escapeHtml(label);
    const first = years[0];
    const last = years[years.length - 1];
    const period = first === last ? first : `${first}-${last}`;
    const justYears = /^\d{4}(?:-\d{4})?$/.test(label);
    let detail = "";
    if (!justYears) {
      detail = label
        .replace(/(\d{4})-(?=\d{2}\.)/g, "$1 עד ")
        .replace(/(\d{2})\.(\d{2})\.(\d{4})/g, (_, day, month, year) => {
          const date = new Date(Date.UTC(Number(year), Number(month) - 1, Number(day)));
          return `${timelineDayMonth.format(date)} ${year}`;
        });
      if (first === last) detail = detail.replaceAll(first, "").replace(/\s+/g, " ").trim();
    }
    return `<bdi class="v-tl-year" dir="ltr">${period}</bdi>` +
      (detail ? `<span class="v-tl-date-note">${escapeHtml(detail)}</span>` : "");
  }

  function renderHomeTimeline() {
    const tlData = window.TRIAL_TIMELINES;
    if (!tlData || !els.homeTimelineVertical) return;
    const { events, legal } = tlData;
    const trackCounts = { events: events.length, legal: legal.length, both: events.length + legal.length };
    const focused = document.activeElement;
    const focusTrack = els.timelineTrackBar.contains(focused) && focused.dataset.tlTrack;
    const focusCase = els.timelineCasePills.contains(focused) && focused.dataset.tlCase;

    els.timelineTrackBar.innerHTML = tlData.tracks.map((track) => {
      const info = timelineTracks[track.id];
      const active = track.id === state.timelineTrack;
      return `
        <button type="button" class="tl-track-btn${active ? " is-active" : ""}"
          data-tl-track="${escapeHtml(track.id)}" aria-pressed="${active}" aria-controls="home-timeline-vertical" title="${escapeHtml(track.subtitle)}">
          <img class="tl-track-icon" src="./assets/images/icons/icon-${info.icon}.webp?v=engraved" width="44" height="44" alt="" />
          <span class="tl-track-copy">
            <span class="tl-track-title">${info.title}</span>
            <span class="tl-track-sub"><bdi class="tl-track-period" dir="ltr">${escapeHtml(standardHyphens(track.period))}</bdi><span class="tl-track-count">${trackCounts[track.id]} תחנות</span></span>
          </span>
        </button>`;
    }).join("");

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

    const filters = tlData.caseFilters.map((filter) => ({
      ...filter,
      count: filter.id === "all" ? trackBase.length : trackBase.filter(item => item.caseId === filter.id).length,
    }));
    if (!filters.some(filter => filter.id === state.timelineCaseFilter && filter.count)) {
      state.timelineCaseFilter = "all";
    }
    els.timelineCasePills.innerHTML = filters.map((filter) => {
      const active = state.timelineCaseFilter === filter.id;
      const shortLabel = filter.label.split(" (")[0];
      return `<button type="button" class="tl-case-pill${active ? " is-active" : ""}" data-tl-case="${escapeHtml(filter.id)}"
        aria-pressed="${active}" aria-controls="home-timeline-vertical" title="${escapeHtml(filter.label)}"${filter.count ? "" : " disabled"}>
        <span>${escapeHtml(shortLabel)}</span><bdi class="tl-filter-count">${filter.count}</bdi></button>`;
    }).join("");
    els.timelineCaseSelect.innerHTML = filters.map((filter) =>
      `<option value="${escapeHtml(filter.id)}"${filter.count ? "" : " disabled"}>${escapeHtml(filter.label)} (${filter.count})</option>`
    ).join("");
    els.timelineCaseSelect.value = state.timelineCaseFilter;
    if (focusTrack) els.timelineTrackBar.querySelector(`[data-tl-track="${CSS.escape(focusTrack)}"]`)?.focus({ preventScroll: true });
    if (focusCase) els.timelineCasePills.querySelector(`[data-tl-case="${CSS.escape(focusCase)}"]`)?.focus({ preventScroll: true });

    const filtered = state.timelineCaseFilter === "all" ? trackBase : trackBase.filter(item => item.caseId === state.timelineCaseFilter);
    els.timelineStatus.textContent = filtered.length === 1 ? "תחנה אחת" : `${formatNumber(filtered.length)} תחנות`;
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
        const bulletsHtml = (item.bullets || [])
          .map((b) => `<li>${escapeHtml(b)}</li>`)
          .join("");
        const openAttr = state.timelineAllExpanded ? " open" : "";
        return `
          <li class="v-tl-node" data-event-id="${escapeHtml(item.id)}">
            <details class="v-tl-details"${openAttr}>
              <summary class="v-tl-summary">
                <span class="v-tl-date">${timelineDateStamp(item.date)}</span>
                <span class="v-tl-marker" aria-hidden="true"></span>
                <span class="v-tl-summary-main">
                  <span class="v-tl-meta-row">
                    <span class="v-tl-case">${escapeHtml(item.caseTag)}</span>
                    <span>${escapeHtml(item.kindLabel)}</span>
                    ${state.timelineTrack === "both" ? `<span>${timelineTracks[item.track].title}</span>` : ""}
                  </span>
                  <strong class="v-tl-title">${escapeHtml(item.title)}</strong>
                  <span class="v-tl-teaser">${escapeHtml(item.teaser)}</span>
                </span>
                <span class="v-tl-chevron" aria-hidden="true"></span>
              </summary>
              <div class="v-tl-body">
                <ul class="v-tl-bullets">${bulletsHtml}</ul>
                <div class="v-tl-people-row">
                  <span class="v-tl-people-label">אנשים וגורמים מעורבים:</span>
                  <div class="v-tl-people-chips">${renderTimelinePeopleChips(item.people)}</div>
                </div>
                <div class="v-tl-actions">
                  <a href="#doc/${escapeHtml(item.docId)}" class="cite-chip" data-doc-id="${escapeHtml(item.docId)}">${escapeHtml(item.docLabel || "למסמך המקור")}</a>
                  <a href="#cases/${escapeHtml(item.caseId)}" class="btn btn-secondary btn-sm" data-open-case="${escapeHtml(item.caseId)}">לניתוח התיק</a>
                </div>
              </div>
            </details>
          </li>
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

    els.homeTimelineVertical.innerHTML = `<ol class="v-tl-list" aria-label="תחנות לפי סדר כרונולוגי">${nodesHtml}</ol>` + footerCta;
    syncTimelineToggleBtn();
  }

  function renderPersonMedia(person, imgCls) {
    if (person.image) {
      const alt = person.imageAlt || `דיוקן מאויר של ${person.name}`;
      return `<img class="${imgCls}" src="${escapeHtml(person.image)}" alt="${escapeHtml(alt)}" width="360" height="450" loading="lazy" />`;
    }
    return `<div class="person-monogram ${imgCls}" aria-hidden="true">${escapeHtml(person.monogram || "•")}</div>`;
  }

  function renderPersonCredit(person) {
    if (person.creditUrl) {
      return `<a href="${escapeHtml(person.creditUrl)}" target="_blank" rel="noopener noreferrer" class="person-credit">איור על פי תצלום מאת ${escapeHtml(person.creditText || "Wikimedia Commons")}</a>`;
    }
    return `<a class="person-credit" href="./illustration-credits.html#${encodeURIComponent(person.id)}">${escapeHtml(person.creditText)}</a>`;
  }

  function renderJudicialProfile(person) {
    const profile = person.judicialProfile;
    if (!profile) return "";
    const sources = profile.decisions.map(decision => `
      <li>
        <a href="${escapeHtml(decision.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(decision.label)}</a>
        <p>${escapeHtml(decision.reading)}</p>
      </li>`).join("");
    return `
      <details class="judge-profile" id="profile-${escapeHtml(profile.slug)}">
        <summary>פסיקות קודמות והקשר לתחזית</summary>
        <ul class="judge-profile-decisions">${sources}</ul>
        <h4>כיצד האתר קורא את הראיות</h4>
        <p>${escapeHtml(profile.application)}</p>
        <div class="judge-profile-links">
          <a href="#cases/${escapeHtml(profile.caseId)}/evidence">${escapeHtml(profile.caseLabel)}</a>
          <a href="./methodology-stage-b.html#${escapeHtml(profile.slug)}">להשוואה המלאה בשלב ב׳</a>
        </div>
      </details>`;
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
        ${renderJudicialProfile(p)}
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
        <strong>אנשי המפתח בתיק זה (<span class="mono-num">${matching.length}</span>)</strong>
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
            <a class="bench-judge-name" href="#figures/judges/${escapeHtml(j.judicialProfile.slug)}">${escapeHtml(j.name)}</a>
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
    els.verdictProbStrip.innerHTML = renderUpdatedForecast();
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
        return `
          <a href="#cases/${escapeHtml(cid)}" class="case-tab-btn${active ? " is-active" : ""}" data-select-case="${escapeHtml(cid)}"${active ? ' aria-current="page"' : ""}>
            <span class="case-tab-title">${escapeHtml(c.tabLabel)}</span>
          </a>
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
      <section class="case-summary">
        <div>
          <div class="case-statute-line">${escapeHtml(c.statute)}</div>
          <div class="case-summary-head">
            <h2 class="case-hero-title">${escapeHtml(c.title)}</h2>
            <a class="btn btn-primary case-evidence-link" href="#cases/${escapeHtml(state.activeCaseId)}/evidence">לראיות בתיק <span aria-hidden="true">↓</span></a>
          </div>
          <p class="case-summary-question">${escapeHtml(c.subtitle)}</p>
          ${renderUpdatedForecast(c.id, true)}
          ${c.proceduralAssessment ? `<p>${escapeHtml(c.proceduralAssessment)}</p>` : ""}
        </div>
        <details class="case-background">
          <summary>הסימולציה מ-3.12.2026, עמדות הצדדים והרקע לתיק</summary>
          <div class="case-hero-panel">
            <div>
              <span class="status-badge ${toneCls}">תוצאת הסימולציה המקורית · הרכב השופטים: ${escapeHtml(c.benchOutcome)}</span>
              <span class="status-badge badge-split">הניתוח המקורי ללא הערות השופטים: ${escapeHtml(c.objectiveOutcome)}</span>
              ${c.tabProbText ? `<p>הערכת המודל: ${escapeHtml(c.tabProbText)}</p>` : ""}
              ${
                c.benchProbs || c.objProbs
                  ? `<div class="case-probs-grid">
                      ${c.benchProbs ? `<div><strong>סימולציית ההרכב</strong>${renderProbMeter(c.benchProbs)}</div>` : ""}
                      ${c.objProbs ? `<div><strong>ניתוח ללא הערות השופטים</strong>${renderProbMeter(c.objProbs)}</div>` : ""}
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
                <a class="btn btn-primary btn-sm" href="${escapeHtml(verdictHash(c.verdictKey, c.verdictTargetSec))}">לפרק המלא בפסק הדין המדומה</a>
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
        </details>
      </section>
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
              <span class="status-badge ${badgeCls}">בסימולציה מ-3.12.2026: ${escapeHtml(comp.statusLabel)}</span>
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
              <a class="btn btn-quiet btn-sm" href="${escapeHtml(verdictHash(comp.verdictTarget.key, comp.verdictTarget.sec))}">הרחבה בפסק הדין המדומה</a>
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
      els.caseSynthesisMeta.textContent = `הניתוח המקורי מ-3.12.2026 · ${syn.toc.length} פרקים`;
      renderEditorialProse(els.caseSynthesisProse, syn.html);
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
          <img class="heading-inline-icon" src="./assets/images/icons/icon-scales-seal.webp?v=engraved" alt="" width="24" height="24" loading="lazy" />
          <span>אדני הפסיקה והתקדימים המנחים בתיק זה (<span class="mono-num">${precs.length}</span>)</span>
        </strong>
        <span>התקדימים שעליהם נשענה הסימולציה המקורית מ-3.12.2026 והיישום שלהם על ראיות התיק.</span>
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
                <strong>יישום התקדים בסימולציה מ-3.12.2026</strong>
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
  function selectMethodologyTab(hash) {
    const trial = hash === "#dual-lens/trial";
    const selected = $(trial ? "methodology-trial-tab" : "methodology-backtest-tab");
    for (const tab of $("methodology-view-tabs").querySelectorAll('[role="tab"]')) {
      const active = tab === selected;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      $(tab.getAttribute("aria-controls")).hidden = !active;
    }
    if (trial && !els.dualLensContainer.hasChildNodes()) renderDualLens();
    return selected;
  }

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
               <div class="lens-pane-label">סימולציית ההרכב מ-3.12.2026</div>
               <span class="status-badge ${item.benchBadgeClass}">${escapeHtml(item.benchOutcome)}</span>
               ${renderProbMeter(item.benchProbs, "is-compact")}
               <p class="lens-pane-summary">${escapeHtml(item.benchSummary)}</p>
             </div>`
          : "";

        const objPane = showObj
          ? `<div class="lens-pane is-objective">
               <div class="lens-pane-label">ניתוח מ-3.12.2026 ללא הערות השופטים</div>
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
            ${item.forecast ? `<div class="current-forecast"><p class="forecast-date">ההערכה המעודכנת ל-5.12.2026</p><ul>${renderForecastItem(item, true, false)}</ul></div>` : ""}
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
  function verdictHash(key, section = "") {
    const sub = key.replace("verdict_", "");
    return `#verdict/${sub}${section ? "/" + encodeURIComponent(section) : ""}`;
  }

  function buildTocMarkup(tocItems, key) {
    if (!tocItems || !tocItems.length) return "<li>אין כותרות משנה</li>";
    return tocItems
      .map(
        (t) =>
          `<li><a href="${escapeHtml(verdictHash(key, t.id))}" class="toc-link level-${t.level}" data-toc-target="${escapeHtml(t.id)}">${escapeHtml(editorialText(t.text))}</a></li>`
      )
      .join("");
  }

  function renderVerdict(key) {
    state.verdictKey = key;
    document.querySelectorAll("[data-verdict-key]").forEach((btn) => {
      const active = btn.getAttribute("data-verdict-key") === key;
      btn.classList.toggle("is-active", active);
      if (active) btn.setAttribute("aria-current", "page");
      else btn.removeAttribute("aria-current");
    });

    if (!state.legalContent || !state.legalContent[key]) return;
    const entry = state.legalContent[key];
    renderEditorialProse(els.verdictProse, entry.html);
    const tocHtml = buildTocMarkup(entry.toc, key);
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

  function focusReadingHeading(heading) {
    if (!heading) return;
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
    heading.scrollIntoView({ behavior: "instant", block: "start" });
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
      renderEditorialProse(els.missingReportProse, state.legalContent.missing_report.html);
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
  function normalizeCatalogQuery(text) {
    return standardHyphens(text.normalize("NFKC")).toLowerCase()
      .replace(/[\u05f3'’‘`´]/g, "")
      .replace(/[\u05f4"“”]/g, "")
      .replace(/[\u0591-\u05c7]/g, "")
      .trim();
  }

  function buildArchiveHash() {
    const params = new URLSearchParams();
    if (state.filterText) params.set("q", state.filterText);
    if (state.filterYear !== "all") params.set("year", state.filterYear);
    if (state.filterCat !== "all") params.set("category", state.filterCat);
    if (state.sortMode !== "date_desc") params.set("sort", state.sortMode);
    if (state.currentPage > 1) params.set("page", state.currentPage);
    const query = params.toString();
    return query ? `#archive?${query}` : "#archive";
  }

  function readArchiveHash(hash) {
    const [route, query] = hash.split("?");
    const params = new URLSearchParams(query);
    const legacyCategory = route.startsWith("#archive/cat/") ? route.slice("#archive/cat/".length) : "";
    function selectValue(select, key, fallback) {
      const value = params.get(key) || fallback;
      return Array.from(select.options).some(option => option.value === value) ? value : select.options[0].value;
    }
    state.filterText = (params.get("q") || "").trim();
    state.filterYear = selectValue(els.yearSelect, "year", "all");
    state.filterCat = selectValue(els.categorySelect, "category", legacyCategory || "all");
    state.sortMode = selectValue(els.sortSelect, "sort", "date_desc");
    const page = Number(params.get("page"));
    state.currentPage = Number.isSafeInteger(page) && page > 0 ? page : 1;
    els.searchInput.value = state.filterText;
    els.yearSelect.value = state.filterYear;
    els.categorySelect.value = state.filterCat;
    els.sortSelect.value = state.sortMode;
    applyArchiveFilters();
  }

  function writeArchiveHash(pushEntry = false) {
    const hash = buildArchiveHash();
    if (window.location.hash !== hash) {
      if (pushEntry) history.pushState(null, "", hash);
      else history.replaceState(null, "", hash);
    }
    state.lastNonDocHash = hash;
  }

  function rememberArchiveOrigin(docId) {
    if (state.activeView !== "archive") return;
    history.replaceState({ ...history.state, archiveOrigin: { docId, scrollY: window.scrollY } }, "");
  }

  function showArchiveRoute(hash) {
    readArchiveHash(hash);
    const origin = history.state?.archiveOrigin;
    navigateToView("archive", {
      updateHash: false,
      hashOverride: hash,
      scrollTop: !origin,
      focusHeading: !origin,
      onTransitionDone: () => {
        if (!origin) return;
        const link = els.archiveRowsContainer.querySelector(`[data-open-doc="${CSS.escape(origin.docId)}"]`);
        if (link) link.focus({ preventScroll: true });
        window.scrollTo({ top: origin.scrollY, behavior: "instant" });
      },
    });
  }

  function initArchiveControls() {
    const categories = [
      ["05_protocols_verbatim", "תמלילי פרוטוקול"],
      ["01_pleadings", "כתבי טענות ובקשות"],
      ["02_district_decisions", "החלטות מחוזי"],
      ["03_supreme_decisions", "החלטות עליון"],
      ["04_protocols_summary", "פרוטוקולים מסכמים"],
      ["06_official_exhibits", "מוצגים ונספחים"],
    ];
    for (const [key, label] of categories) els.categorySelect.add(new Option(label, key));
    const years = [...new Set(state.catalog.map(doc => doc.year))].sort().reverse();
    for (const year of years) els.yearSelect.add(new Option(year === "0000" ? "ללא תאריך" : year, year));

    // Keep quoted Hebrew names searchable across different keyboards and PDF extractions.
    for (const doc of state.catalog) {
      doc.catalogSearchText = normalizeCatalogQuery([
        doc.display_title, doc.raw_title, doc.witness_hint, doc.doc_id, ...(doc.sources || []), doc.snippet,
      ].join(" "));
    }

    els.searchInput.addEventListener("input", () => {
      state.filterText = els.searchInput.value.trim();
      state.currentPage = 1;
      applyArchiveFilters();
      writeArchiveHash();
    });
    for (const [select, key] of [[els.yearSelect, "filterYear"], [els.categorySelect, "filterCat"], [els.sortSelect, "sortMode"]]) {
      select.addEventListener("change", () => {
        state[key] = select.value;
        state.currentPage = 1;
        applyArchiveFilters();
        writeArchiveHash(true);
      });
    }
    els.filterToggle.addEventListener("click", () => {
      els.filterToggle.setAttribute("aria-expanded", String(els.filterToggle.getAttribute("aria-expanded") !== "true"));
    });
    els.resetBtn.addEventListener("click", () => {
      readArchiveHash("#archive");
      writeArchiveHash(true);
      els.searchInput.focus();
    });
    function turnPage(delta) {
      state.currentPage += delta;
      renderArchivePage();
      writeArchiveHash(true);
      els.archiveCountLabel.focus({ preventScroll: true });
      els.archiveCountLabel.scrollIntoView({ block: "start", behavior: "instant" });
    }
    els.pagePrevBtn.addEventListener("click", () => turnPage(-1));
    els.pageNextBtn.addEventListener("click", () => turnPage(1));
  }

  function protocolPageNumber(query) {
    return /^\d{1,5}$/.test(query) ? Number(query) : null;
  }

  function containsProtocolPage(doc, page) {
    return page !== null && doc.proto_page_start != null && doc.proto_page_end != null
      && doc.proto_page_start <= page && page <= doc.proto_page_end;
  }

  function applyArchiveFilters() {
    const q = normalizeCatalogQuery(state.filterText);
    const targetPageNum = protocolPageNumber(q);
    let protoMatchesCount = 0;

    let list = state.catalog.filter((d) => {
      if (state.filterCat !== "all" && d.category !== state.filterCat) return false;
      if (state.filterYear !== "all" && d.year !== state.filterYear) return false;
      if (!q) return true;

      if (containsProtocolPage(d, targetPageNum)) {
        protoMatchesCount++;
        return true;
      }

      return d.catalogSearchText.includes(q);
    });

    if (targetPageNum !== null && protoMatchesCount > 0) {
      els.protoMatchBanner.hidden = false;
      els.protoMatchBanner.textContent = protoMatchesCount === 1
        ? `עמוד ${formatNumber(targetPageNum)} נמצא בתמליל הבא.`
        : `עמוד ${formatNumber(targetPageNum)} נמצא ב-${formatNumber(protoMatchesCount)} תמלילים.`;
    } else {
      els.protoMatchBanner.hidden = true;
    }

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

    els.archiveCountLabel.textContent = total === 1 ? "מסמך אחד" : `${formatNumber(total)} מסמכים`;
    els.archivePageLabel.textContent = totalPages > 1 ? `עמוד ${state.currentPage} מתוך ${totalPages}` : "";
    els.pageIndicator.textContent = `${state.currentPage} / ${totalPages}`;
    els.archiveRangeFooter.textContent = total ? `מסמכים ${startIdx + 1}-${endIdx} מתוך ${formatNumber(total)}` : "";
    els.pagePrevBtn.disabled = state.currentPage <= 1;
    els.pageNextBtn.disabled = state.currentPage >= totalPages;
    els.pageNextBtn.closest("nav").hidden = totalPages <= 1;

    const filterCount = Number(state.filterYear !== "all") + Number(state.filterCat !== "all");
    $("archive-filter-label").textContent = filterCount ? `סינון תוצאות (${filterCount})` : "סינון תוצאות";
    els.resetBtn.hidden = !filterCount && !state.filterText && state.sortMode === "date_desc";

    if (!slice.length) {
      els.archiveRowsContainer.innerHTML = `
        <div class="catalog-empty">
          <h3>לא נמצאו מסמכים</h3>
          <p>אפשר לנסות שם אחר או מספר עמוד, או לנקות את החיפוש והסינון.</p>
        </div>`;
      return;
    }

    const pageQuery = protocolPageNumber(normalizeCatalogQuery(state.filterText));
    els.archiveRowsContainer.innerHTML = slice.map((doc) => {
      const title = escapeHtml(editorialText(doc.display_title || doc.raw_title || doc.doc_id));
      const id = escapeHtml(doc.doc_id);
      const pageMatch = containsProtocolPage(doc, pageQuery);
      const target = `#doc/${encodeURIComponent(doc.doc_id)}${pageMatch ? `/page/${pageQuery}` : ""}`;
      const pageLabel = pageMatch ? `פתיחה בעמוד ${formatNumber(pageQuery)}` : "פתיחת המסמך";
      const pdfUrl = escapeHtml(window.ARCHIVE_CONFIG.getPdfUrl(doc));
      const date = formatHeDate(doc.date);
      const protocol = doc.proto_page_start != null && doc.proto_page_end != null
        ? `<span>עמ׳ פרוטוקול <bdi>${formatNumber(doc.proto_page_start)}-${formatNumber(doc.proto_page_end)}</bdi></span>` : "";
      return `
        <article class="catalog-result">
          <div class="catalog-result-meta">
            <span><bdi>${escapeHtml(date)}</bdi></span>
            <span>${escapeHtml(doc.category_label)}</span>
            <span>${formatNumber(doc.pages)} עמ׳</span>
            ${protocol}
          </div>
          <h3>${title}</h3>
          ${doc.snippet ? `<p>${escapeHtml(doc.snippet)}</p>` : ""}
          ${doc.closed_doors_notice ? '<span class="catalog-closed-note">אזכור דיון בדלתיים סגורות</span>' : ""}
          <div class="catalog-result-actions">
            <a href="${target}" data-open-doc="${id}" ${pageMatch ? `data-proto-page="${pageQuery}"` : ""} aria-label="${pageLabel} - ${title}">${pageLabel}</a>
            <a href="${pdfUrl}" target="_blank" rel="noopener" title="פתיחת קובץ המקור באינטרנט" aria-label="PDF מקורי באינטרנט - ${title}">PDF מקורי${window.location.protocol === "file:" ? " (באינטרנט)" : ""}</a>
          </div>
        </article>`;
    }).join("");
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

  const reader = {
    pages: [], index: 0, query: "", counts: [], total: 0, match: -1,
    generation: 0, searchGeneration: 0, timer: null, copyTimer: null,
  };

  function parseReaderPages(text) {
    const markers = Array.from(text.matchAll(/^===\s*PDF_PAGE=(\d+)\s+PROTO_PAGE=(\S+)\s*===[^\S\n]*$/gm));
    if (!markers.length) return [{ pdf: 1, proto: null, raw: text }];
    return markers.map((m, i) => ({
      pdf: Number(m[1]),
      proto: /^\d+$/.test(m[2]) ? Number(m[2]) : null,
      raw: text.slice(m.index, markers[i + 1]?.index ?? text.length),
    }));
  }

  function currentReaderHash() {
    const id = encodeURIComponent(state.activeDocId);
    const page = reader.pages[reader.index];
    if (!page) return `#doc/${id}`;
    const useProtocol = page.proto !== null && reader.pages.findIndex(p => p.proto === page.proto) === reader.index;
    return useProtocol ? `#doc/${id}/page/${page.proto}` : `#doc/${id}/pdf/${page.pdf}`;
  }

  function pageItems(page) {
    const mode = state.drawerRawMode ? "rawItems" : "normalizedItems";
    if (!page[mode]) {
      page[mode] = window.COURT_TEXT_NORMALIZER.formatDocumentItems(page.raw, state.drawerRawMode)
        .filter(item => item.type === "line");
    }
    return page[mode];
  }

  function searchableText(text) {
    return standardHyphens(text).toLowerCase().replace(/[׳’]/g, "'").replace(/[״“”]/g, '"');
  }

  function renderReaderPage(updateAddress = true) {
    const page = reader.pages[reader.index];
    if (!page) return;
    const title = page.proto === null ? `עמוד PDF ${page.pdf}` : `עמוד פרוטוקול ${page.proto}`;
    let pageMatch = 0;
    const firstMatch = reader.counts.slice(0, reader.index).reduce((a, b) => a + b, 0);
    const lines = pageItems(page).map(item => {
      const source = item.text;
      let html = "";
      let start = 0;
      if (reader.query) {
        const value = searchableText(source);
        let pos = value.indexOf(reader.query);
        while (pos !== -1) {
          const end = pos + reader.query.length;
          const current = firstMatch + pageMatch === reader.match;
          html += escapeHtml(source.slice(start, pos)) + `<mark${current ? ' class="is-current"' : ""}>${escapeHtml(source.slice(pos, end))}</mark>`;
          pageMatch++;
          start = end;
          pos = value.indexOf(reader.query, end);
        }
      }
      html += escapeHtml(source.slice(start));
      return `<div class="reader-line${item.isPara ? " is-para" : ""}"><span class="reader-line-num" dir="ltr" aria-hidden="true">${escapeHtml(item.num)}</span><p>${html}</p></div>`;
    }).join("");
    els.drawerBody.innerHTML = `<article class="reader-sheet"><h3>${title}</h3>${lines || "<p>בעמוד זה אין טקסט שחולץ. אפשר לעיין בעמוד ב-PDF המקורי.</p>"}</article>`;
    els.drawerBody.scrollTop = 0;
    $("reader-prev-page").disabled = reader.index === 0;
    $("reader-next-page").disabled = reader.index === reader.pages.length - 1;
    $("reader-page-position").textContent = `עמוד ${reader.index + 1} מתוך ${reader.pages.length}`;
    $("reader-copy").disabled = false;
    if (updateAddress) history.replaceState(history.state, "", currentReaderHash());
  }

  function pageForMatch(index) {
    let remaining = index;
    for (let i = 0; i < reader.counts.length; i++) {
      if (remaining < reader.counts[i]) return i;
      remaining -= reader.counts[i];
    }
    return reader.index;
  }

  function jumpReaderMatch(offset) {
    if (!reader.total) return;
    if (reader.match < 0) {
      const preceding = reader.counts.slice(0, reader.index).reduce((a, b) => a + b, 0);
      reader.match = (preceding + (offset < 0 ? -1 : 0) + reader.total) % reader.total;
    } else {
      reader.match = (reader.match + offset + reader.total) % reader.total;
    }
    reader.index = pageForMatch(reader.match);
    renderReaderPage();
    els.drawerBody.querySelector("mark.is-current")?.scrollIntoView({ block: "center", behavior: "instant" });
    els.drawerMatchInfo.textContent = `התאמה ${reader.match + 1} מתוך ${reader.total}`;
  }

  async function searchReader() {
    const token = ++reader.searchGeneration;
    reader.query = searchableText(els.drawerSearchInput.value.trim());
    reader.total = 0;
    reader.match = -1;
    reader.counts = [];
    els.drawerPrevMatch.disabled = els.drawerNextMatch.disabled = true;
    els.drawerMatchInfo.textContent = "";
    if (!reader.query) {
      renderReaderPage(false);
      return;
    }
    els.drawerMatchInfo.textContent = "מחפש בכל העמודים…";
    const counts = [];
    let chunkStart = performance.now();
    for (const page of reader.pages) {
      let count = 0;
      for (const item of pageItems(page)) {
        const value = searchableText(item.text);
        let pos = value.indexOf(reader.query);
        while (pos !== -1) {
          count++;
          pos = value.indexOf(reader.query, pos + reader.query.length);
        }
      }
      counts.push(count);
      if (performance.now() - chunkStart > 18) {
        await new Promise(resolve => setTimeout(resolve, 0));
        if (token !== reader.searchGeneration) return;
        chunkStart = performance.now();
      }
    }
    reader.counts = counts;
    reader.total = counts.reduce((a, b) => a + b, 0);
    if (!reader.total) {
      els.drawerMatchInfo.textContent = "לא נמצאו התאמות במסמך";
      renderReaderPage(false);
      return;
    }
    const preceding = counts.slice(0, reader.index).reduce((a, b) => a + b, 0);
    reader.match = preceding < reader.total ? preceding : 0;
    els.drawerPrevMatch.disabled = els.drawerNextMatch.disabled = reader.total < 2;
    jumpReaderMatch(0);
  }

  function showReaderPanel(panel, show) {
    const isFind = panel === "reader-find";
    const control = $(panel);
    if (show && control.disabled) return;
    const otherControl = $(isFind ? "reader-details" : "reader-find");
    $(control.getAttribute("aria-controls")).hidden = !show;
    control.setAttribute("aria-expanded", String(show));
    if (show) {
      $(otherControl.getAttribute("aria-controls")).hidden = true;
      otherControl.setAttribute("aria-expanded", "false");
      if (isFind) els.drawerSearchInput.focus();
    }
  }

  function showSourceError(message, retry) {
    const text = document.createElement("p");
    text.setAttribute("role", "alert");
    text.textContent = message;
    let action;
    if (retry) {
      action = document.createElement("button");
      action.type = "button";
      action.textContent = "ניסיון חוזר";
      action.addEventListener("click", retry);
    } else {
      action = document.createElement("a");
      action.href = "#archive";
      action.textContent = "חיפוש במאגר המסמכים";
    }
    action.className = "reader-control";
    els.drawerBody.replaceChildren(text, action);
  }

  async function openDocument(docId, updateHash = true, pageTarget = null, kind = "page") {
    const token = ++reader.generation;
    reader.searchGeneration++;
    clearTimeout(reader.timer);
    clearTimeout(reader.copyTimer);
    if (!window.location.hash.startsWith("#doc/")) state.lastNonDocHash = window.location.hash || `#${state.activeView}`;
    state.activeDocId = docId;
    if (updateHash) {
      const suffix = pageTarget ? `/${kind}/${Number(pageTarget)}` : "";
      history.pushState({ openedDocument: true }, "", `#doc/${encodeURIComponent(docId)}${suffix}`);
    }
    reader.pages = [];
    reader.index = 0;
    reader.query = "";
    reader.counts = [];
    reader.total = 0;
    reader.match = -1;
    state.drawerRawMode = false;
    els.drawerRawToggle.setAttribute("aria-pressed", "false");
    els.drawerTitle.textContent = "מסמך מקור";
    $("reader-context").textContent = docId;
    els.docDialog.querySelector(".reader-actions").hidden = true;
    els.docDialog.querySelector(".reader-footer").hidden = true;
    $("reader-find").disabled = true;
    els.drawerRawToggle.disabled = true;
    els.drawerSearchInput.value = els.drawerMatchInfo.textContent = "";
    $("reader-page-position").textContent = "";
    $("reader-copy").textContent = "העתקת קישור";
    $("reader-copy-status").textContent = "";
    $("reader-copy-fallback")?.remove();
    $("reader-copy").disabled = $("reader-prev-page").disabled = $("reader-next-page").disabled = true;
    els.drawerPrevMatch.disabled = els.drawerNextMatch.disabled = true;
    showReaderPanel("reader-find", false);
    showReaderPanel("reader-details", false);
    els.drawerBody.textContent = "מאתר את מסמך המקור…";
    if (!els.docDialog.open) els.docDialog.showModal();
    els.drawerTitle.focus({ preventScroll: true });
    const retry = () => openDocument(docId, false, pageTarget, kind);
    try {
      await ensureCatalog();
    } catch {
      if (token === reader.generation && els.docDialog.open) {
        showSourceError("לא ניתן לפתוח את המקור כעת כי טעינת קטלוג המסמכים נכשלה.", retry);
      }
      return;
    }
    if (token !== reader.generation || !els.docDialog.open) return;
    const doc = state.byId.get(docId);
    if (!doc) {
      showSourceError("המסמך שאליו מפנה הקישור לא נמצא בקטלוג.");
      return;
    }
    els.drawerTitle.textContent = editorialText(doc.display_title || doc.raw_title || doc.doc_id);
    $("reader-context").textContent = `${doc.category_label} · ${formatHeDate(doc.date)}`;
    const facts = [
      ["מזהה", docId], ["עמודי PDF", doc.pages],
      ["עמודי פרוטוקול", doc.proto_page_start != null && `${doc.proto_page_start}-${doc.proto_page_end}`],
      ["מקורות", (doc.sources || []).join(", ")], ["SHA-256", doc.sha256],
    ];
    els.drawerMetaStrip.innerHTML = facts.filter(([, v]) => v).map(([k, v]) =>
      `<div><dt>${k}</dt><dd><bdi>${escapeHtml(v)}</bdi></dd></div>`
    ).join("");
    els.drawerPdfLink.href = window.ARCHIVE_CONFIG.getPdfUrl(doc);
    els.docDialog.querySelector(".reader-actions").hidden = false;
    els.drawerBody.textContent = "טוען את טקסט המסמך…";
    try {
      let text = state.textCache.get(docId);
      if (text === undefined) {
        if (window.ARCHIVE_LOCAL_DATA) {
          text = await window.ARCHIVE_LOCAL_DATA.text(docId);
        } else {
          const response = await fetch(`./data/texts/${encodeURIComponent(docId)}.txt`);
          if (!response.ok) throw new Error(String(response.status));
          text = await response.text();
        }
        state.textCache.set(docId, text);
      }
      if (token !== reader.generation || !els.docDialog.open) return;
      reader.pages = parseReaderPages(text);
      $("reader-find").disabled = false;
      els.drawerRawToggle.disabled = false;
      els.docDialog.querySelector(".reader-footer").hidden = false;
      const key = kind === "pdf" ? "pdf" : "proto";
      const requested = pageTarget === null ? 0 : reader.pages.findIndex(page => page[key] === Number(pageTarget));
      if (requested >= 0) reader.index = requested;
      renderReaderPage(requested < 0);
      if (requested < 0) {
        const notice = document.createElement("p");
        notice.setAttribute("role", "status");
        notice.textContent = `עמוד ${pageTarget} לא אותר בטקסט שחולץ. מוצג העמוד הראשון במסמך.`;
        els.drawerBody.prepend(notice);
      }
      if (els.drawerSearchInput.value.trim()) searchReader();
    } catch {
      if (token !== reader.generation || !els.docDialog.open) return;
      showSourceError("טעינת טקסט המסמך נכשלה. אפשר לנסות שוב או לפתוח את קובץ ה-PDF המקורי.", retry);
    }
  }

  /* ========================================================================
     Routing & Global Events
     ======================================================================== */
  function handleHash(event) {
    const locationHash = window.location.hash || "#home";
    if (locationHash.startsWith("#doc/")) {
      const [, id, kind, page] = locationHash.split("/");
      let docId = id;
      try { docId = decodeURIComponent(id); } catch { /* Display the supplied identifier for a malformed link. */ }
      openDocument(docId, false, /^(page|pdf)$/.test(kind) && /^\d+$/.test(page) ? Number(page) : null, kind);
      return;
    }
    const rawHash = locationHash.startsWith("#archive") ? locationHash : decodeURIComponent(locationHash);
    if (els.docDialog && els.docDialog.open) els.docDialog.close();

    if (rawHash === "#home" || rawHash === "#overview" || rawHash === "") {
      navigateToView("home", { updateHash: false });
      return;
    }

    if (rawHash === "#cases" || rawHash.startsWith("#cases/")) {
      const [, cid, section] = rawHash.split("/");
      if (cid && window.CASES_EXPLORER?.[cid]) state.activeCaseId = cid;
      const showEvidence = section === "evidence";
      navigateToView("cases", {
        updateHash: false,
        hashOverride: rawHash,
        scrollTop: !showEvidence,
        focusHeading: !showEvidence,
        onAfterUpdate: renderActiveCase,
        onTransitionDone: showEvidence ? () => focusReadingHeading(document.getElementById("case-evidence-heading")) : null,
      });
      return;
    }

    if (rawHash === "#timelines" || rawHash.startsWith("#timelines/")) {
      // The modal sits above the live chronology. Keep its open entry and reading position on return.
      if (state.activeView === "timelines" && rawHash === state.lastNonDocHash &&
          event?.oldURL && new URL(event.oldURL).hash.startsWith("#doc/")) return;
      const sub = rawHash.split("/")[1];
      const track = Object.hasOwn(timelineTracks, sub) ? sub : "events";
      if (state.timelineTrack !== track) state.timelineAllExpanded = false;
      state.timelineTrack = track;
      navigateToView("timelines", {
        updateHash: false,
        hashOverride: sub ? `#timelines/${state.timelineTrack}` : "#timelines",
        onAfterUpdate: () => renderHomeTimeline(),
      });
      return;
    }

    if (rawHash === "#figures" || rawHash.startsWith("#figures/")) {
      if (state.activeView === "figures" && rawHash === state.lastNonDocHash &&
          event?.oldURL && new URL(event.oldURL).hash.startsWith("#doc/")) return;
      const [, category, slug] = rawHash.split("/");
      const directory = window.KEY_FIGURES_DATA;
      state.figureFilter = directory.categories.some(item => item.id === category) ? category : "all";
      const profile = state.figureFilter === "judges" && slug &&
        directory.figures.find(person => person.judicialProfile?.slug === slug);
      navigateToView("figures", {
        updateHash: false,
        hashOverride: rawHash,
        scrollTop: !profile,
        focusHeading: !profile,
        onAfterUpdate: () => {
          renderHomeFigures();
          if (profile) $(`profile-${slug}`).open = true;
        },
        onTransitionDone: profile ? () => {
          const card = $(`profile-${slug}`)?.closest(".person-card");
          focusReadingHeading(card?.querySelector(".person-name"));
        } : null,
      });
      return;
    }

    if (["#dual-lens", "#dual-lens/backtest", "#dual-lens/trial"].includes(rawHash)) {
      if (state.activeView === "dual-lens") {
        const tabs = $("methodology-view-tabs");
        const focusWithin = tabs.contains(document.activeElement) ||
          document.activeElement?.closest('#view-dual-lens [role="tabpanel"]');
        const previous = tabs.querySelector('[aria-selected="true"]');
        const selected = selectMethodologyTab(rawHash);
        if (focusWithin && selected !== previous) selected.focus();
        state.lastNonDocHash = rawHash;
        return;
      }
      navigateToView("dual-lens", {
        updateHash: false,
        hashOverride: rawHash,
        onAfterUpdate: () => selectMethodologyTab(rawHash),
        focusHeading: rawHash !== "#dual-lens/backtest",
        onTransitionDone: rawHash === "#dual-lens/backtest"
          ? () => $("backtest-heading").focus({ preventScroll: true })
          : null,
      });
      return;
    }

    if (rawHash === "#verdict" || rawHash.startsWith("#verdict/")) {
      const [, sub, section] = rawHash.split("/");
      const key = ["gezer", "complete"].includes(sub) ? `verdict_${sub}` : "verdict_hakraa";
      const chapter = state.legalContent?.[key]?.toc.find((item) => item.id === section);
      navigateToView("verdict", {
        updateHash: false,
        hashOverride: rawHash,
        scrollTop: !chapter,
        focusHeading: !chapter,
        onAfterUpdate: () => {
          document.querySelector("#view-verdict .toc-mobile-details").open = false;
          renderVerdict(key);
        },
        onTransitionDone: chapter ? () => {
          const heading = els.verdictProse.querySelector(`#${CSS.escape(chapter.id)}`);
          if (heading) {
            heading.classList.add("linked-verdict-chapter");
            heading.setAttribute("aria-describedby", "verdict-heading");
            focusReadingHeading(heading);
          }
        } : null,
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

    if (rawHash === "#archive" || rawHash.startsWith("#archive?") || rawHash.startsWith("#archive/cat/")) {
      showArchiveRoute(rawHash);
      return;
    }

    if (rawHash === "#transparency") {
      navigateToView("transparency", { updateHash: false });
    }
  }

  function setupEventListeners() {
    // View navigation buttons
    document.addEventListener("click", (e) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const navBtn = e.target.closest("[data-nav-view]");
      if (navBtn) {
        e.preventDefault();
        const target = navBtn.getAttribute("data-nav-view");
        if (target === "archive") {
          applyArchiveFilters();
          navigateToView("archive");
        } else if (target === "cases") {
          navigateToView("cases", {
            hashOverride: `#cases/${state.activeCaseId}`,
            onAfterUpdate: () => renderActiveCase(),
          });
        } else if (target === "verdict") {
          navigateToView(target, { onAfterUpdate: () => renderVerdict("verdict_hakraa") });
        } else if (target === "timelines") {
          navigateToView(target, { hashOverride: `#timelines/${state.timelineTrack}`, onAfterUpdate: renderHomeTimeline });
        } else if (target === "figures") {
          state.figureFilter = "all";
          navigateToView(target, { onAfterUpdate: renderHomeFigures });
        } else if (target === "dual-lens") {
          navigateToView(target, { onAfterUpdate: () => selectMethodologyTab("#dual-lens") });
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
        const nextHash = state.figureFilter === "all" ? "#figures" : `#figures/${state.figureFilter}`;
        if (location.hash !== nextHash) history.pushState(null, "", nextHash);
        state.lastNonDocHash = nextHash;
        renderHomeFigures();
        els.figuresFilterBar.querySelector(".is-active")?.focus({ preventScroll: true });
        return;
      }

      const tlTrackBtn = e.target.closest("[data-tl-track]");
      if (tlTrackBtn) {
        e.preventDefault();
        const nextTrack = tlTrackBtn.getAttribute("data-tl-track") || "events";
        const shouldScroll = tlTrackBtn.getAttribute("data-tl-scroll") === "true";
        state.timelineTrack = nextTrack;
        state.timelineAllExpanded = false;
        renderHomeTimeline();
        const nextHash = `#timelines/${nextTrack}`;
        if (location.hash !== nextHash) history.pushState(null, "", nextHash);
        state.lastNonDocHash = nextHash;
        if (shouldScroll) {
          els.timelineTrackBar.querySelector(".is-active")?.focus({ preventScroll: true });
          els.timelineTrackBar.scrollIntoView({ block: "start", behavior: "instant" });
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
        window.location.hash = verdictHash(vKey, secId);
        return;
      }

      const openBtn = e.target.closest("[data-open-doc]");
      if (openBtn) {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
        e.preventDefault();
        const docId = openBtn.getAttribute("data-open-doc");
        if (typeof rememberArchiveOrigin === "function") rememberArchiveOrigin(docId);
        openDocument(docId, true, openBtn.getAttribute("data-proto-page"));
        return;
      }

      const citeLink = e.target.closest("a.cite-chip[data-doc-id]");
      if (citeLink) {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
        e.preventDefault();
        if (citeLink.closest(".v-tl-actions")) citeLink.focus({ preventScroll: true });
        openDocument(citeLink.getAttribute("data-doc-id"), true);
        return;
      }

      const intRoute = e.target.closest("a.internal-route-link");
      if (intRoute) {
        e.preventDefault();
        window.location.hash = intRoute.getAttribute("href");
        return;
      }

      const relCat = e.target.closest("[data-release-cat]");
      if (relCat && relCat.getAttribute("href").startsWith("#archive/cat/")) {
        e.preventDefault();
        window.location.hash = relCat.getAttribute("href");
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

    els.timelineCaseSelect.addEventListener("change", () => {
      state.timelineCaseFilter = els.timelineCaseSelect.value;
      state.timelineAllExpanded = false;
      renderHomeTimeline();
    });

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
    const methodologyTabs = $("methodology-view-tabs");
    methodologyTabs.addEventListener("click", (event) => {
      const tab = event.target.closest('[role="tab"]');
      if (tab?.getAttribute("aria-selected") === "true" && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) event.preventDefault();
    });
    methodologyTabs.addEventListener("keydown", (event) => {
      const tab = event.target.closest('[role="tab"]');
      if (!tab || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      const tabs = Array.from(methodologyTabs.querySelectorAll('[role="tab"]'));
      const index = tabs.indexOf(tab);
      let target;
      switch (event.key) {
        case "ArrowLeft": target = tabs[(index + 1) % tabs.length]; break;
        case "ArrowRight": target = tabs[(index + tabs.length - 1) % tabs.length]; break;
        case "Home": target = tabs[0]; break;
        case "End": target = tabs[tabs.length - 1]; break;
        case " ": target = tab; break;
        default: return;
      }
      event.preventDefault();
      target.focus();
      target.click();
    });

    document.querySelectorAll("[data-lens-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.lensMode = btn.getAttribute("data-lens-mode");
        document.querySelectorAll("[data-lens-mode]").forEach((b) => b.classList.toggle("is-active", b === btn));
        renderDualLens();
      });
    });

    // Verdict subtabs & tools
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
    els.quickJumpForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const submission = ++quickJumpVersion;
      const q = els.quickJumpInput.value.trim();
      if (!q) return;
      const origin = location.href;
      try {
        await ensureCatalog();
      } catch {
        // The archive route below shows the catalog error and its retry action.
      }
      if (submission !== quickJumpVersion || location.href !== origin) return;
      if (state.byId.has(q)) {
        openDocument(q, true);
        return;
      }
      if (state.srcToId.has(q)) {
        openDocument(state.srcToId.get(q), true);
        return;
      }
      const page = protocolPageNumber(normalizeCatalogQuery(q));
      if (page !== null) {
        const matches = state.catalog.filter(doc => containsProtocolPage(doc, page));
        if (matches.length === 1) {
          openDocument(matches[0].doc_id, true, page);
          return;
        }
      }
      const hash = `#archive?q=${encodeURIComponent(q)}`;
      if (window.location.hash === hash) showArchiveRoute(hash);
      else window.location.hash = hash;
    });

    installDialogLightDismissFallback(els.docDialog);
    els.drawerCloseBtn.addEventListener("click", () => els.docDialog.close());
    els.docDialog.addEventListener("close", () => {
      if (els.docDialog.open) return;
      reader.generation++;
      reader.searchGeneration++;
      clearTimeout(reader.timer);
      clearTimeout(reader.copyTimer);
      state.activeDocId = null;
      reader.pages = [];
      if (!window.location.hash.startsWith("#doc/")) return;
      if (history.state?.openedDocument) {
        history.back();
      } else {
        history.replaceState(null, "", state.lastNonDocHash || "#home");
        handleHash();
      }
    });
    ["reader-find", "reader-details"].forEach(id => {
      $(id).addEventListener("click", () => showReaderPanel(id, $(id).getAttribute("aria-expanded") !== "true"));
    });
    els.drawerSearchInput.addEventListener("input", () => {
      clearTimeout(reader.timer);
      reader.searchGeneration++;
      reader.timer = setTimeout(searchReader, 140);
    });
    els.drawerSearchInput.addEventListener("keydown", e => {
      if (e.key !== "Enter") return;
      e.preventDefault();
      if (searchableText(els.drawerSearchInput.value.trim()) !== reader.query) {
        clearTimeout(reader.timer);
        searchReader();
      } else {
        jumpReaderMatch(e.shiftKey ? -1 : 1);
      }
    });
    els.drawerPrevMatch.addEventListener("click", () => jumpReaderMatch(-1));
    els.drawerNextMatch.addEventListener("click", () => jumpReaderMatch(1));
    els.drawerRawToggle.addEventListener("click", () => {
      state.drawerRawMode = !state.drawerRawMode;
      els.drawerRawToggle.setAttribute("aria-pressed", String(state.drawerRawMode));
      searchReader();
    });
    function stepReaderPage(amount) {
      const next = reader.index + amount;
      if (next < 0 || next >= reader.pages.length) return;
      reader.index = next;
      reader.match = -1;
      renderReaderPage();
      if (reader.query && reader.total) {
        els.drawerMatchInfo.textContent = `${reader.counts[next]} התאמות בעמוד · ${reader.total} במסמך`;
      }
    }
    $("reader-prev-page").addEventListener("click", () => stepReaderPage(-1));
    $("reader-next-page").addEventListener("click", () => stepReaderPage(1));
    els.docDialog.addEventListener("keydown", e => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") {
        e.preventDefault();
        showReaderPanel("reader-find", true);
      }
      if (e.altKey && ["ArrowLeft", "ArrowRight"].includes(e.key) && e.target === els.drawerBody) {
        e.preventDefault();
        stepReaderPage(e.key === "ArrowLeft" ? 1 : -1);
      }
    });
    $("reader-copy").addEventListener("click", async () => {
      const address = new URL(window.location.href);
      address.hash = currentReaderHash();
      const text = address.href;
      const token = reader.generation;
      const copyBtn = $("reader-copy");
      let copied = false;
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch {
        // Offline files and restricted browser contexts can use native selection.
        let input = $("reader-copy-fallback");
        if (!input) {
          input = document.createElement("input");
          input.id = "reader-copy-fallback";
          input.className = "reader-copy-fallback";
          input.dir = "ltr";
          input.readOnly = true;
          input.setAttribute("aria-label", "קישור לעמוד להעתקה");
          copyBtn.parentElement.append(input);
        }
        input.value = text;
        input.focus();
        input.select();
        copied = document.execCommand("copy");
        if (copied) {
          input.remove();
          copyBtn.focus();
        }
      }
      if (token !== reader.generation) return;
      const message = copied ? "הקישור הועתק" : "יש להעתיק את הקישור המסומן";
      copyBtn.textContent = message;
      $("reader-copy-status").textContent = message;
      clearTimeout(reader.copyTimer);
      reader.copyTimer = setTimeout(() => { copyBtn.textContent = "העתקת קישור"; }, 2400);
    });

    window.addEventListener("hashchange", event => {
      quickJumpVersion++;
      handleHash(event);
    });
  }

  /* ========================================================================
     Bootstrap
     ======================================================================== */
  async function loadSiteData(name) {
    if (window.ARCHIVE_LOCAL_DATA) return window.ARCHIVE_LOCAL_DATA.json(name);
    const response = await fetch(`./data/${name}.json`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  }

  let catalogRequest;
  function ensureCatalog() {
    if (catalogRequest) return catalogRequest;
    catalogRequest = loadSiteData("catalog_web").then(data => {
      if (!Array.isArray(data.documents)) throw new Error("Invalid catalog");
      state.catalog = data.documents;
      for (const doc of state.catalog) {
        state.byId.set(doc.doc_id, doc);
        for (const source of doc.sources || []) {
          if (!state.srcToId.has(source)) state.srcToId.set(source, doc.doc_id);
        }
      }
      initArchiveControls();
      $("archive-catalog-error")?.remove();
      if (state.activeView === "archive") readArchiveHash(state.lastNonDocHash);
    }).catch(error => {
      catalogRequest = null;
      if (!$("archive-catalog-error")) {
        showDataError("archive", "טעינת קטלוג המסמכים נכשלה.").id = "archive-catalog-error";
      }
      throw error;
    });
    return catalogRequest;
  }

  function showDataError(view, message) {
    const notice = document.createElement("p");
    notice.className = "container data-error";
    notice.setAttribute("role", "alert");
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "btn btn-secondary";
    retry.textContent = "ניסיון חוזר";
    retry.addEventListener("click", () => location.reload());
    notice.append(message + " ", retry);
    $(`view-${view}`).prepend(notice);
    return notice;
  }

  async function boot() {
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
    els.timelineCaseSelect = $("timeline-case-select");
    els.timelineStatus = $("timeline-status");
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
    els.categorySelect = $("archive-category-select");
    els.filterToggle = $("archive-filter-toggle");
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

    setupEventListeners();
    els.footerEnvStatus.textContent = window.ARCHIVE_LOCAL_DATA ? "מהדורה לקריאה מקומית" : "";

    if (location.hash.startsWith("#doc/")) handleHash();
    const [, legal, releases] = await Promise.allSettled([
      ensureCatalog(), loadSiteData("legal_content"), loadSiteData("releases_manifest"),
    ]);
    if (legal.status === "fulfilled") {
      state.legalContent = legal.value;
    } else {
      showDataError("verdict", "טעינת נוסח הסימולציה נכשלה.");
      showDataError("cases", "טעינת מסמכי הניתוח המלאים נכשלה.");
      showDataError("transparency", "טעינת דו״ח החוסרים נכשלה.");
    }
    if (releases.status === "fulfilled") state.releasesManifest = releases.value;
    else showDataError("transparency", "טעינת רשימת חבילות ההורדה נכשלה.");

    if (!els.docDialog.open) handleHash();
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
