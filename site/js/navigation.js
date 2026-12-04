(() => {
  const nav = document.getElementById("primary-nav");
  const more = document.getElementById("nav-more");
  const extra = document.getElementById("nav-extra");
  const compact = window.matchMedia("(max-width: 850px)");

  function setOpen(open) {
    more.setAttribute("aria-expanded", String(open));
  }

  more.addEventListener("click", () => setOpen(more.getAttribute("aria-expanded") !== "true"));
  nav.addEventListener("focusout", (event) => {
    if (!nav.contains(event.relatedTarget)) setOpen(false);
  });
  document.addEventListener("click", (event) => {
    if (!nav.contains(event.target) || extra.contains(event.target)) setOpen(false);
  });
  compact.addEventListener("change", () => setOpen(false));

  nav.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && more.getAttribute("aria-expanded") === "true") {
      setOpen(false);
      more.focus();
      event.preventDefault();
      return;
    }
    if (compact.matches && event.target === more && event.key === "ArrowDown") {
      setOpen(true);
      extra.querySelector("a").focus();
      event.preventDefault();
      return;
    }
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    const visible = [...nav.querySelectorAll("a,button")].filter((item) => item.getClientRects().length);
    const index = visible.indexOf(event.target);
    if (index < 0) return;
    const step = event.key === "ArrowLeft" ? 1 : -1;
    visible[(index + step + visible.length) % visible.length].focus();
    event.preventDefault();
  });

  // Fragment routes describe archive views. A skip link should only move focus.
  document.querySelector(".editorial-skip").addEventListener("click", (event) => {
    event.preventDefault();
    const heading = document.querySelector(".view-panel.is-active .view-heading-focus");
    if (heading) heading.focus();
  });
})();
