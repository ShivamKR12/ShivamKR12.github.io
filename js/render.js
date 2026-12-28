// js/render.js
(function () {
  "use strict";

  const PAGE_SIZE = 10;

  const LANG_COLORS = {
    Python: "#3572A5", C: "#555555", "C++": "#f34b7d", GDScript: "#355570",
    JavaScript: "#f1e05a", TypeScript: "#3178c6", Kotlin: "#A97BFF",
    "Jupyter Notebook": "#DA5B0B", HTML: "#e34c26", CSS: "#563d7c", Other: "#8b949e"
  };

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function safeUrl(value) {
    if (typeof value !== "string") return null;
    const trimmed = value.trim();
    if (/^https?:\/\//i.test(trimmed)) return trimmed;
    if (/^assets\/posts\/[A-Za-z0-9._-]+$/i.test(trimmed)) return trimmed;
    return null;
  }

  function initials(title) {
    const stop = /^(with|and|the|of|for|in|to|a|an|on|using|your)$/i;
    const words = String(title || "")
      .replace(/[^A-Za-z0-9 ]+/g, " ")
      .split(/\s+/)
      .filter((w) => w && !stop.test(w));
    return (words.slice(0, 2).map((w) => w[0]).join("") || "?").toUpperCase();
  }

  function setupPager(wrapId, btnId, onShowMore) {
    const wrap = document.getElementById(wrapId);
    const btn = document.getElementById(btnId);
    if (btn) btn.addEventListener("click", onShowMore);
    return function update(shownCount, totalCount) {
      if (!wrap || !btn) return;
      const remaining = totalCount - shownCount;
      if (remaining <= 0) {
        wrap.hidden = true;
        return;
      }
      const nextCount = Math.min(PAGE_SIZE, remaining);
      btn.textContent = `Show ${nextCount} more (${remaining} remaining)`;
      wrap.hidden = false;
    };
  }

  /* ==================== CODE PAGE ==================== */
  function initCodePage() {
    const grid = document.getElementById("repoGrid");
    const data = window.PORTFOLIO_REPOS;
    if (!grid || !data || !Array.isArray(data.repos)) return;

    const countEl = document.getElementById("repoCountLabel");
    const searchEl = document.getElementById("repoSearchInput");
    const statsGrid = document.getElementById("ghStatsGrid");
    let activeCat = "top";
    let query = "";
    let visibleCount = PAGE_SIZE;
    const updatePager = setupPager("repoLoadMoreWrap", "repoLoadMoreBtn", () => {
      visibleCount += PAGE_SIZE;
      render();
    });

    if (statsGrid) {
      statsGrid.addEventListener("error", (e) => {
        if (!e.target.classList.contains("gh-stat-img")) return;
        const item = e.target.closest(".gh-stat-item");
        if (item) item.style.display = "none";
        if (!statsGrid.querySelector(".gh-stat-item:not([style*='display: none'])")) {
          const block = document.getElementById("ghActivityBlock");
          if (block) block.style.display = "none";
        }
      }, true);
    }

    function render() {
      const q = query.trim().toLowerCase();
      let list = data.repos.filter((r) => {
        if (activeCat === "top") return r.stars >= 3 || r.has_pages;
        if (activeCat === "pages") return r.has_pages;
        if (activeCat === "original") return !r.fork;
        return true;
      });
      if (q) {
        list = list.filter((r) =>
          (r.name + " " + r.desc + " " + r.lang + " " + (r.topics || []).join(" ")).toLowerCase().includes(q)
        );
      }

      const shown = list.slice(0, visibleCount);
      if (countEl) {
        countEl.textContent = list.length === data.repos.length
          ? `Showing ${shown.length} of ${list.length} repositories`
          : `Showing ${shown.length} of ${list.length} matching repositories (${data.repos.length} total)`;
      }
      updatePager(shown.length, list.length);
      if (!shown.length) {
        grid.innerHTML = `<div class="empty-state">No repositories match "${esc(query)}".</div>`;
        return;
      }

      grid.innerHTML = shown.map((r) => {
        const dot = LANG_COLORS[r.lang] || LANG_COLORS.Other;
        const topics = (r.topics || []).slice(0, 4).map((t) => `<span class="tag mono">${esc(t)}</span>`).join("");
        const repoUrl = safeUrl(r.url);
        const pagesUrl = safeUrl(r.pages_url);
        const pages = pagesUrl
          ? `<a class="demo-link" href="${esc(pagesUrl)}" target="_blank" rel="noopener noreferrer">Live Pages</a>`
          : "";
        const titleHtml = repoUrl
          ? `<a class="project-name mono" href="${esc(repoUrl)}" target="_blank" rel="noopener noreferrer">${esc(r.name)}</a>`
          : `<span class="project-name mono">${esc(r.name)}</span>`;
        return `
          <article class="project-card">
            <div>
              <div class="project-card-top">
                ${titleHtml}
                ${r.has_pages ? '<span class="project-badge pr">Pages</span>' : ""}
              </div>
              <p class="project-desc">${esc(r.desc || "No description provided.")}</p>
              ${topics ? `<div class="repo-topics">${topics}</div>` : ""}
            </div>
            <div class="project-footer">
              <span class="lang-dot-wrap"><span class="lang-dot" style="background-color:${dot};"></span>${esc(r.lang)}</span>
              <span class="repo-meta-right">
                <span>&#9733; ${r.stars}</span>
                ${r.forks ? `<span>${r.forks} ${r.forks === 1 ? "fork" : "forks"}</span>` : ""}
                ${pages}
              </span>
            </div>
          </article>`;
      }).join("");
    }

    document.querySelectorAll("#repoFilterPills .filter-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeCat = btn.getAttribute("data-repo-cat");
        visibleCount = PAGE_SIZE;
        document.querySelectorAll("#repoFilterPills .filter-pill").forEach((b) => {
          const on = b === btn;
          b.classList.toggle("active", on);
          b.setAttribute("aria-pressed", String(on));
        });
        render();
      });
    });

    if (searchEl) searchEl.addEventListener("input", (e) => { query = e.target.value; visibleCount = PAGE_SIZE; render(); });
    render();
  }

  /* ==================== GAMES PAGE ==================== */
  function initGamesPage() {
    const grid = document.getElementById("gamesGrid");
    const data = window.PORTFOLIO_GAMES;
    if (!grid || !data || !Array.isArray(data.games)) return;

    const countEl = document.getElementById("gameCountLabel");
    const searchEl = document.getElementById("gameSearchInput");
    const allPill = document.querySelector('#gameFilterPills [data-game-filter="all"]');
    if (allPill) allPill.textContent = `All (${data.games.length})`;
    let filter = "all";
    let query = "";
    let visibleCount = PAGE_SIZE;
    const updatePager = setupPager("gameLoadMoreWrap", "gameLoadMoreBtn", () => {
      visibleCount += PAGE_SIZE;
      render();
    });

    grid.addEventListener("error", (e) => {
      if (e.target.classList.contains("game-thumb-img")) {
        const wrap = e.target.closest(".game-thumb-wrap");
        if (!wrap) return;
        wrap.classList.add("game-thumb-empty");
        const fallback = document.createElement("span");
        fallback.className = "game-thumb-fallback mono";
        fallback.textContent = e.target.getAttribute("data-initials") || "?";
        const note = document.createElement("span");
        note.className = "game-thumb-note";
        note.textContent = "No screenshot";
        wrap.replaceChildren(fallback, note);
      }
    }, true);

    function render() {
      const q = query.trim().toLowerCase();
      let list = data.games.filter((g) => {
        if (filter === "browser") return g.type === "html" || g.platforms.includes("HTML5");
        if (filter === "desktop") return g.platforms.some((p) => ["Windows", "macOS", "Linux"].includes(p));
        if (filter === "android") return g.platforms.includes("Android");
        return true;
      });
      if (q) {
        list = list.filter((g) => {
          const platforms = g.platforms || [];
          const haystack = [
            g.title,
            g.short_text,
            g.classification,
            platforms.join(" "),
            g.type === "html" ? "browser playable html5" : "",
            platforms.some((p) => ["Windows", "macOS", "Linux"].includes(p)) ? "desktop" : ""
          ].filter(Boolean).join(" ").toLowerCase();
          return haystack.includes(q);
        });
      }

      const shown = list.slice(0, visibleCount);
      if (countEl) {
        const total = data.games.length;
        const isFiltered = Boolean(q) || filter !== "all";
        const noun = list.length === 1 ? "game" : "games";
        if (isFiltered) {
          countEl.textContent = list.length === 0
            ? `No matching games (${total} total)`
            : shown.length < list.length
              ? `Showing ${shown.length} of ${list.length} matching ${noun} (${total} total)`
              : `Showing ${list.length} matching ${noun} (${total} total)`;
        } else {
          countEl.textContent = shown.length < list.length
            ? `Showing ${shown.length} of ${list.length} games`
            : `Showing ${list.length} ${noun}`;
        }
      }
      updatePager(shown.length, list.length);
      if (!shown.length) {
        grid.innerHTML = query.trim()
          ? `<div class="empty-state">No games match "${esc(query)}".</div>`
          : '<div class="empty-state">No games match this filter.</div>';
        return;
      }

      grid.innerHTML = shown.map((g) => {
        const mono = initials(g.title);
        const coverSrc = safeUrl(g.cover_url);
        const gameUrl = safeUrl(g.url);
        const thumb = coverSrc
          ? `<div class="game-thumb-wrap"><img class="game-thumb-img" src="${esc(coverSrc)}" alt="${esc(g.title)} cover" data-initials="${esc(mono)}" loading="lazy" decoding="async" referrerpolicy="no-referrer"></div>`
          : `<div class="game-thumb-wrap game-thumb-empty"><span class="game-thumb-fallback mono">${esc(mono)}</span><span class="game-thumb-note">No screenshot</span></div>`;
        const tags = (g.platforms || []).map((p) => `<span class="tag">${esc(p)}</span>`).join("");
        const cta = g.type === "html" ? "Play on itch.io" : "View on itch.io";
        const ctaLink = gameUrl
          ? `<a class="itch-btn" href="${esc(gameUrl)}" target="_blank" rel="noopener noreferrer">${cta}</a>`
          : "";
        return `
          <article class="game-card">
            ${thumb}
            <div class="game-body">
              <div>
                <div class="game-title-row">
                  <h3 class="game-title">${esc(g.title)}</h3>
                  <span class="game-genre">${esc(g.classification)}</span>
                </div>
                <p class="game-desc">${esc(g.short_text || "Free indie release on itch.io.")}</p>
              </div>
              <div>
                <div class="game-tags">${tags}</div>
                <div class="game-cta-row">
                  <span class="game-stats">${g.views} views · ${g.downloads} downloads</span>
                  <div class="game-actions-bar">
                    <span></span>
                    ${ctaLink}
                  </div>
                </div>
              </div>
            </div>
          </article>`;
      }).join("");
    }

    document.querySelectorAll("#gameFilterPills .filter-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        filter = btn.getAttribute("data-game-filter");
        visibleCount = PAGE_SIZE;
        document.querySelectorAll("#gameFilterPills .filter-pill").forEach((b) => {
          const on = b === btn;
          b.classList.toggle("active", on);
          b.setAttribute("aria-pressed", String(on));
        });
        render();
      });
    });
    if (searchEl) searchEl.addEventListener("input", (e) => { query = e.target.value; visibleCount = PAGE_SIZE; render(); });
    render();
  }

  /* ==================== COMMUNITY / HALL OF FAME ==================== */
  function initCommunityPage() {
    const grid = document.getElementById("credentialsGrid");
    const data = window.PORTFOLIO_ACHIEVEMENTS;
    if (!grid || !data || !data.hall_of_fame) return;

    const hof = data.hall_of_fame;
    const skillsEl = document.getElementById("topSkillsStrip");
    const countEl = document.getElementById("commCountLabel");
    const searchEl = document.getElementById("commSearchInput");
    const archivedEl = document.getElementById("commArchivedToggle");
    const pillBtns = document.querySelectorAll("#communityFilterPills .filter-pill");
    let group = "cloud";
    let query = "";
    let showArchived = false;
    let visibleCount = PAGE_SIZE;
    const updatePager = setupPager("commLoadMoreWrap", "commLoadMoreBtn", () => {
      visibleCount += PAGE_SIZE;
      render();
    });

    if (skillsEl && Array.isArray(hof.skill_highlights)) {
      skillsEl.innerHTML = hof.skill_highlights.slice(0, 12)
        .map((s) => `<span class="tag">${esc(s.name)} <strong style="color:var(--accent);">×${s.count}</strong></span>`)
        .join("");
    }

    grid.addEventListener("error", (e) => {
      const img = e.target;
      if (!img || img.tagName !== "IMG") return;
      const wrap = img.closest(".hof-media");
      if (!wrap) return;
      const mono = document.createElement("span");
      mono.className = "hof-monogram";
      mono.setAttribute("aria-hidden", "true");
      mono.textContent = img.getAttribute("data-initials") || "?";
      wrap.replaceChildren(mono);
    }, true);

    function render() {
      const universe = (hof.items || []).filter((item) => showArchived || !item.archived);
      pillBtns.forEach((btn) => {
        const key = btn.getAttribute("data-comm-filter");
        const label = btn.getAttribute("data-label") || key;
        const n = key === "all"
          ? universe.length
          : universe.filter((item) => item.group === key).length;
        btn.textContent = `${label} (${n})`;
      });

      const q = query.trim().toLowerCase();
      const list = universe.filter((item) => {
        if (group !== "all" && item.group !== group) return false;
        if (!q) return true;
        return (item.title + " " + item.issuer + " " + (item.skills || []).join(" ")).toLowerCase().includes(q);
      });

      const shown = list.slice(0, visibleCount);
      if (countEl) {
        countEl.textContent = shown.length < list.length
          ? `Showing ${shown.length} of ${list.length} matching badges (${universe.length}${showArchived ? " total" : " active"})`
          : `Showing ${list.length} of ${universe.length}${showArchived ? " achievements" : " active achievements"}`;
      }
      updatePager(shown.length, list.length);
      if (!shown.length) {
        grid.innerHTML = `<div class="empty-state">No badges match the current filter and search.</div>`;
        return;
      }

      grid.innerHTML = shown.map((item) => {
        const accent = item.group === "cloud" ? "accent-blue" : item.group === "gdev" ? "accent-green" : "accent-yellow";
        const imgSrc = safeUrl(item.image);
        const primaryUrl = safeUrl(item.primary_url);
        const secondaryUrl = safeUrl(item.secondary_url);
        const monoText = esc(initials(item.title));
        const media = imgSrc
          ? `<div class="hof-media"><img src="${esc(imgSrc)}" data-initials="${monoText}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer"></div>`
          : `<div class="hof-media"><span class="hof-monogram" aria-hidden="true">${monoText}</span></div>`;
        const skills = (item.skills || []).slice(0, 3).map((s) => `<span class="tag">${esc(s)}</span>`).join("");
        const archivedPill = item.archived ? '<span class="tag">Archived</span>' : "";
        return `
          <article class="credential-card ${accent}">
            <div>
              <div class="hof-head">
                ${media}
                <div>
                  <div class="credential-issuer">${esc(item.issuer)}</div>
                  <h3 class="credential-title">${esc(item.title)}</h3>
                </div>
              </div>
              <div style="margin-top:10px; display:flex; flex-wrap:wrap; gap:6px;">
                ${item.verified ? '<span class="pill-verified">Credly verified</span>' : ""}
                ${archivedPill}
                ${skills}
              </div>
            </div>
            <div class="credential-footer">
              <span class="mono" style="color:var(--muted); font-size:12px;">${esc(item.issued)}</span>
              <span style="display:inline-flex; gap:10px;">
                ${secondaryUrl ? `<a href="${esc(secondaryUrl)}" target="_blank" rel="noopener noreferrer" style="color:var(--muted);">${esc(item.secondary_label)}</a>` : ""}
                ${primaryUrl ? `<a href="${esc(primaryUrl)}" target="_blank" rel="noopener noreferrer" style="font-weight:600;">${esc(item.primary_label)}</a>` : ""}
              </span>
            </div>
          </article>`;
      }).join("");
    }

    pillBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        group = btn.getAttribute("data-comm-filter");
        visibleCount = PAGE_SIZE;
        pillBtns.forEach((b) => {
          const on = b === btn;
          b.classList.toggle("active", on);
          b.setAttribute("aria-pressed", String(on));
        });
        render();
      });
    });
    if (searchEl) searchEl.addEventListener("input", (e) => { query = e.target.value; visibleCount = PAGE_SIZE; render(); });
    if (archivedEl) archivedEl.addEventListener("change", (e) => { showArchived = e.target.checked; visibleCount = PAGE_SIZE; render(); });
    render();
  }

  /* ==================== POSTS PAGE (LINKEDIN) ==================== */
  function initPostsPage() {
    const grid = document.getElementById("linkedinPostsGrid");
    const data = window.PORTFOLIO_POSTS;
    if (!grid || !data || !Array.isArray(data.posts)) return;

    const pillsEl = document.getElementById("postTagPills");
    const searchEl = document.getElementById("postSearchInput");
    const countEl = document.getElementById("postCountLabel");

    const tagCounts = {};
    data.posts.forEach((p) => (p.tags || []).forEach((t) => {
      tagCounts[t] = (tagCounts[t] || 0) + 1;
    }));
    const topTags = Object.entries(tagCounts)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 6)
      .map(([t]) => t);

    let activeTag = "all";
    let query = "";
    let visibleCount = PAGE_SIZE;
    const updatePager = setupPager("postLoadMoreWrap", "postLoadMoreBtn", () => {
      visibleCount += PAGE_SIZE;
      render();
    });

    const probeVideo = document.createElement("video");
    const canPlayHls = Boolean(
      probeVideo &&
      typeof probeVideo.canPlayType === "function" &&
      probeVideo.canPlayType("application/vnd.apple.mpegurl")
    );

    grid.addEventListener("error", (e) => {
      const target = e.target;
      if (!target || (!target.classList.contains("post-media-img") && !target.classList.contains("post-media-video"))) {
        return;
      }
      const wrap = target.closest(".post-media-wrap");
      if (wrap) wrap.remove();
    }, true);

    if (pillsEl) {
      const pills = [{ key: "all", label: `All (${data.posts.length})` }]
        .concat(topTags.map((t) => ({ key: t, label: `#${t}` })));
      pillsEl.innerHTML = pills.map((p, i) =>
        `<button type="button" class="filter-pill${i === 0 ? " active" : ""}" aria-pressed="${i === 0}" data-post-tag="${esc(p.key)}">${esc(p.label)}</button>`
      ).join("");

      pillsEl.querySelectorAll("[data-post-tag]").forEach((btn) => {
        btn.addEventListener("click", () => {
          activeTag = btn.getAttribute("data-post-tag");
          visibleCount = PAGE_SIZE;
          pillsEl.querySelectorAll(".filter-pill").forEach((b) => {
            const on = b === btn;
            b.classList.toggle("active", on);
            b.setAttribute("aria-pressed", String(on));
          });
          render();
        });
      });
    }

    function renderMedia(p, postUrl) {
      const mtype = p.media_type || "image";
      if (mtype === "video_fallback") {
        const watchUrl = postUrl || safeUrl(p.shared_url) || "#";
        return `
          <div class="post-media-wrap">
            <div class="post-media-video-fallback">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>
              <span style="font-size:12.5px; color:#d4d4d8;">LinkedIn video clip</span>
              <a href="${esc(watchUrl)}" target="_blank" rel="noopener noreferrer">Watch on LinkedIn</a>
            </div>
          </div>`;
      }
      const mediaUrl = safeUrl(p.media_url);
      if (!mediaUrl) return "";
      const extraCount = p.media_count && p.media_count > 1
        ? `<span class="post-media-badge mono">+${p.media_count - 1} more</span>`
        : "";

      if (mtype === "video") {
        const isHls = /\.m3u8(\?|$)/i.test(mediaUrl) || mediaUrl.includes("/playlist/vid/");
        if (!isHls || canPlayHls) {
          return `
            <div class="post-media-wrap">
              <video class="post-media-video" controls playsinline preload="metadata" src="${esc(mediaUrl)}"></video>
              <span class="post-media-badge mono">Video</span>
            </div>`;
        }
        const watchUrl = postUrl || mediaUrl;
        return `
          <div class="post-media-wrap">
            <div class="post-media-video-fallback">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>
              <span style="font-size:12.5px; color:#d4d4d8;">LinkedIn video clip</span>
              <a href="${esc(watchUrl)}" target="_blank" rel="noopener noreferrer">Watch on LinkedIn</a>
            </div>
          </div>`;
      }

      if (mtype === "badge") {
        return `
          <div class="post-media-wrap is-badge">
            <img class="post-media-img" src="${esc(mediaUrl)}" alt="${esc(p.attachment_title || p.title)} badge" loading="lazy" decoding="async" referrerpolicy="no-referrer">
          </div>`;
      }

      const typeBadge = mtype === "gif"
        ? '<span class="post-media-badge mono">GIF</span>'
        : extraCount;
      return `
        <div class="post-media-wrap">
          <img class="post-media-img" src="${esc(mediaUrl)}" alt="${esc(p.title)} media" loading="lazy" decoding="async" referrerpolicy="no-referrer">
          ${typeBadge}
        </div>`;
    }

    function renderAttachment(p) {
      const sharedUrl = safeUrl(p.shared_url);
      if (!sharedUrl) return "";
      let host = "Link";
      try {
        host = new URL(sharedUrl).hostname.replace(/^www\./, "");
      } catch (_err) {
        host = "Link";
      }
      const label = p.attachment_title || host;
      return `
        <a class="post-attachment" href="${esc(sharedUrl)}" target="_blank" rel="noopener noreferrer">
          <span class="post-attachment-title">${esc(label)}</span>
          <span class="post-attachment-host mono">${esc(host)} ↗</span>
        </a>`;
    }

    function render() {
      const q = query.trim().toLowerCase();
      const list = data.posts.filter((p) => {
        const tagOk = activeTag === "all" || (p.tags || []).includes(activeTag);
        if (!tagOk) return false;
        if (!q) return true;
        return (p.title + " " + p.excerpt + " " + (p.attachment_title || "") + " " + (p.tags || []).join(" ")).toLowerCase().includes(q);
      });

      const shown = list.slice(0, visibleCount);
      if (countEl) {
        countEl.textContent = shown.length < list.length
          ? `Showing ${shown.length} of ${list.length} posts`
          : `Showing ${list.length} of ${data.posts.length} ${data.posts.length === 1 ? "post" : "posts"}`;
      }
      updatePager(shown.length, list.length);

      if (!data.posts.length) {
        grid.innerHTML = '<div class="empty-state">No LinkedIn posts published yet. Import your LinkedIn export or add a post with <code class="mono">tools/linkedin_posts.py</code>.</div>';
        return;
      }
      if (!shown.length) {
        grid.innerHTML = `<div class="empty-state">No posts match "${esc(query)}".</div>`;
        return;
      }

      grid.innerHTML = shown.map((p) => {
        const tags = (p.tags || []).slice(0, 3).map((t) => `<span class="tag">#${esc(t)}</span>`).join("");
        const postUrl = safeUrl(p.url);
        const mediaHtml = renderMedia(p, postUrl);
        const attachmentHtml = renderAttachment(p);
        const liLink = postUrl
          ? `<a class="li-btn" href="${esc(postUrl)}" target="_blank" rel="noopener noreferrer"><svg class="platform-icon" aria-hidden="true"><use href="#ico-linkedin"/></svg><span>View on LinkedIn</span></a>`
          : "";
        const footerLeft = p.featured
          ? '<span class="project-badge" style="border-color:#0a66c2; color:#0a66c2;">Pinned</span>'
          : (p.media_type === "video" ? '<span class="mono">Video</span>' : (p.media_type === "gif" ? '<span class="mono">GIF</span>' : (p.has_media ? '<span class="mono">Media</span>' : "")));
        return `
          <article class="post-card">
            ${mediaHtml}
            <div class="post-body">
              <div>
                <div class="project-card-top">
                  <h3 class="post-title">${esc(p.title)}</h3>
                  <span class="mono" style="font-size:12px; color:var(--muted); white-space:nowrap;">${esc(p.date)}</span>
                </div>
                <p class="post-excerpt">${esc(p.excerpt)}</p>
                ${attachmentHtml}
                ${tags ? `<div class="repo-topics">${tags}</div>` : ""}
              </div>
              <div class="project-footer">
                <span>${footerLeft}</span>
                <span class="repo-meta-right">
                  ${liLink}
                </span>
              </div>
            </div>
          </article>`;
      }).join("");
    }

    if (searchEl) searchEl.addEventListener("input", (e) => { query = e.target.value; visibleCount = PAGE_SIZE; render(); });
    render();
  }

  initCodePage();
  initGamesPage();
  initCommunityPage();
  initPostsPage();
})();
