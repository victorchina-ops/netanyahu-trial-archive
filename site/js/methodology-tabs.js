// The report remains a continuous, linkable document when JavaScript is off.
(() => {
  const tabList = document.querySelector(".methodology-tabs");
  const tabs = Array.from(tabList.querySelectorAll(".methodology-tab"));
  const summaryLink = document.querySelector("[data-methodology-summary]");
  const panels = tabs.map(tab => document.getElementById(tab.hash.slice(1)));

  tabList.setAttribute("role", "tablist");
  tabs.forEach((tab, index) => {
    const panel = panels[index];
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-controls", panel.id);
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", tab.id);
    panel.tabIndex = 0;
  });

  function showPanel(panel) {
    summaryLink.hash = panel === panels[0] ? "dual-lens/backtest" : "dual-lens/trial";
    tabs.forEach((tab, index) => {
      const active = panels[index] === panel;
      panels[index].hidden = !active;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
    });
  }

  function followFragment() {
    let fragment;
    try {
      fragment = decodeURIComponent(location.hash.slice(1));
    } catch {
      return;
    }
    const target = document.getElementById(fragment);
    const panel = target?.closest(".methodology-panel");
    if (!panel) {
      if (!target) showPanel(panels[0]);
      return;
    }
    showPanel(panel);
    if (target === panel) {
      tabs[panels.indexOf(panel)].focus({ preventScroll: true });
    } else {
      if (!target.hasAttribute("tabindex")) target.tabIndex = -1;
      target.focus({ preventScroll: true });
    }
    target.scrollIntoView({ block: "start" });
  }

  function chooseTab(tab) {
    const panel = panels[tabs.indexOf(tab)];
    if (location.hash !== tab.hash) history.pushState(null, "", tab.hash);
    showPanel(panel);
    tab.focus({ preventScroll: true });
    if (panel.getBoundingClientRect().top < tabList.getBoundingClientRect().bottom) {
      panel.scrollIntoView({ block: "start" });
    }
  }

  tabList.addEventListener("click", event => {
    const tab = event.target.closest(".methodology-tab");
    if (!tab || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    chooseTab(tab);
  });
  tabList.addEventListener("keydown", event => {
    const index = tabs.indexOf(event.target);
    if (index < 0 || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    let nextIndex;
    switch (event.key) {
      case "ArrowLeft": nextIndex = (index + 1) % tabs.length; break;
      case "ArrowRight": nextIndex = (index - 1 + tabs.length) % tabs.length; break;
      case "Home": nextIndex = 0; break;
      case "End": nextIndex = tabs.length - 1; break;
      case " ": nextIndex = index; break;
      default: return;
    }
    event.preventDefault();
    chooseTab(tabs[nextIndex]);
  });

  showPanel(panels[0]);
  followFragment();
  window.addEventListener("hashchange", followFragment);
})();
