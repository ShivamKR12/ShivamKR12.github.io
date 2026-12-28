// js/shell.js
(function () {
  "use strict";

  const SVG_SPRITE = `
    <svg xmlns="http://www.w3.org/2000/svg" style="display:none" aria-hidden="true">
      <symbol id="ico-github" viewBox="0 0 24 24" fill="currentColor">
        <path d="M12 2C6.48 2 2 6.58 2 12.26c0 4.53 2.87 8.37 6.84 9.73.5.09.68-.22.68-.49 0-.24-.01-.88-.01-1.72-2.78.62-3.37-1.37-3.37-1.37-.45-1.18-1.11-1.49-1.11-1.49-.91-.64.07-.63.07-.63 1 .07 1.53 1.06 1.53 1.06.9 1.57 2.35 1.12 2.92.86.09-.67.35-1.12.64-1.38-2.22-.26-4.56-1.14-4.56-5.08 0-1.12.39-2.04 1.03-2.76-.1-.26-.45-1.31.1-2.72 0 0 .84-.27 2.75 1.05A9.35 9.35 0 0 1 12 6.84c.85 0 1.71.12 2.51.35 1.91-1.32 2.75-1.05 2.75-1.05.55 1.41.2 2.46.1 2.72.64.72 1.03 1.64 1.03 2.76 0 3.95-2.34 4.82-4.57 5.07.36.32.68.94.68 1.9 0 1.37-.01 2.48-.01 2.82 0 .27.18.59.69.49A10.26 10.26 0 0 0 22 12.26C22 6.58 17.52 2 12 2z"/>
      </symbol>
      <symbol id="ico-itch" viewBox="0 0 24 24" fill="currentColor">
        <path d="M4.2 3.5 2 6.8v1.7c0 1.5 1.2 2.7 2.6 2.7 1.1 0 2-.7 2.4-1.7.4 1 1.3 1.7 2.4 1.7s2-.7 2.6-1.7c.6 1 1.5 1.7 2.6 1.7s2-.7 2.4-1.7c.4 1 1.3 1.7 2.4 1.7 1.4 0 2.6-1.2 2.6-2.7V6.8l-2.2-3.3H4.2zm.3 9.3V19c0 1.1.9 2 2 2h11c1.1 0 2-.9 2-2v-6.2c-.6.2-1.2.3-1.8.3-1 0-1.9-.3-2.6-.9-.7.6-1.6.9-2.6.9h-1c-1 0-1.9-.3-2.6-.9-.7.6-1.6.9-2.6.9-.6 0-1.2-.1-1.8-.3zm3.5 1.7h2v1.5h1.5v2H10v1.5H8V18H6.5v-2H8v-1.5zm7.5.5a1.1 1.1 0 1 1 0 2.2 1.1 1.1 0 0 1 0-2.2zm2.5 2a1.1 1.1 0 1 1 0 2.2 1.1 1.1 0 0 1 0-2.2z"/>
      </symbol>
      <symbol id="ico-google" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="8 6 2 12 8 18"/><polyline points="16 6 22 12 16 18"/><line x1="13.5" y1="4.5" x2="10.5" y2="19.5"/>
      </symbol>
      <symbol id="ico-linkedin" viewBox="0 0 24 24" fill="currentColor">
        <path d="M19 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2zM8.3 18.2H5.8v-8h2.5v8zM7.05 9.1a1.45 1.45 0 1 1 0-2.9 1.45 1.45 0 0 1 0 2.9zM18.2 18.2h-2.5v-4.1c0-1-.02-2.2-1.35-2.2-1.35 0-1.55 1.05-1.55 2.13v4.17h-2.5v-8h2.4v1.1h.03c.34-.64 1.16-1.31 2.38-1.31 2.54 0 3.09 1.67 3.09 3.84v4.37z"/>
      </symbol>
      <symbol id="ico-leetcode" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
        <path d="M14.5 4.5 7 12l7.5 7.5"/><path d="M11 16.5h6.5a2.5 2.5 0 0 0 0-5H12"/><line x1="11" y1="8.5" x2="15" y2="4.5"/>
      </symbol>
      <symbol id="ico-hackerrank" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round">
        <polygon points="12 2.2 20.5 7.1 20.5 16.9 12 21.8 3.5 16.9 3.5 7.1"/><path d="M9 8v8M15 8v8M9 12h6" stroke-linecap="round"/>
      </symbol>
      <symbol id="ico-kaggle" viewBox="0 0 24 24" fill="currentColor">
        <path d="M6.5 3.5h2.6v9.1l6.1-5.8h3.4l-6.4 6 6.8 7.7h-3.4l-5.3-6.1-1.2 1.1v5H6.5V3.5z"/>
      </symbol>
    </svg>`;

  if (!document.getElementById("ico-github")) {
    document.body.insertAdjacentHTML("afterbegin", SVG_SPRITE);
  }

  const header = document.querySelector(".site-header");
  const menuBtn = document.getElementById("mobileMenuBtn");
  const mobileNav = document.getElementById("mobileNav");

  function setMenuOpen(open, restoreFocus) {
    if (!menuBtn || !mobileNav) return;
    mobileNav.classList.toggle("open", open);
    menuBtn.setAttribute("aria-expanded", String(open));
    if (!open && restoreFocus) menuBtn.focus();
  }

  if (menuBtn && mobileNav) {
    menuBtn.addEventListener("click", () => {
      setMenuOpen(!mobileNav.classList.contains("open"), false);
    });

    mobileNav.addEventListener("click", (e) => {
      if (e.target.closest("a.nav-btn")) {
        setMenuOpen(false, false);
      }
    });

    document.addEventListener("click", (e) => {
      if (mobileNav.classList.contains("open") && header && !header.contains(e.target)) {
        setMenuOpen(false, false);
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && mobileNav.classList.contains("open")) {
        setMenuOpen(false, true);
      }
    });

    if (typeof window.matchMedia === "function") {
      const desktopMq = window.matchMedia("(min-width: 761px)");
      const onMediaChange = (e) => {
        if (e.matches && mobileNav.classList.contains("open")) {
          setMenuOpen(false, false);
        }
      };
      if (typeof desktopMq.addEventListener === "function") {
        desktopMq.addEventListener("change", onMediaChange);
      } else if (typeof desktopMq.addListener === "function") {
        desktopMq.addListener(onMediaChange);
      }
    }
  }

  /* Hydrate live counters on any page via data-stat="..." */
  const R = window.PORTFOLIO_REPOS && window.PORTFOLIO_REPOS.totals;
  const G = window.PORTFOLIO_GAMES && window.PORTFOLIO_GAMES.totals;
  const A = window.PORTFOLIO_ACHIEVEMENTS;
  const gs = A && A.google_skills;
  const hofTotals = A && A.hall_of_fame && A.hall_of_fame.totals;

  const statMap = {
    "gh-repos": R && R.public_repos,
    "gh-stars": R && R.stars,
    "gh-forks": R && R.forks,
    "gh-pages": R && R.pages_demos,
    "itch-games": G && G.games,
    "itch-views": G && G.views,
    "itch-downloads": G && G.downloads,
    "itch-embeds": G && G.browser_embeds,
    "skills-badges": gs && gs.totals && gs.totals.earned,
    "skills-active": gs && gs.totals && gs.totals.active,
    "skills-ai-bites": gs && gs.totals && gs.totals.ai_boost_bites,
    "skills-points": gs && gs.profile && gs.profile.points != null
      ? gs.profile.points.toLocaleString("en-US")
      : undefined,
    "skills-league": gs && gs.profile && gs.profile.league,
    "credly-badges": hofTotals && hofTotals.google_cloud_verified_on_credly,
    "gdev-badges": hofTotals && hofTotals.developer_program_badges,
    "hof-total": hofTotals && hofTotals.distinct_achievements,
    "hof-active": hofTotals && hofTotals.active
  };
  document.querySelectorAll("[data-stat]").forEach((el) => {
    const val = statMap[el.getAttribute("data-stat")];
    if (val !== undefined && val !== null) el.textContent = String(val);
  });
})();
