/**
 * Configuration & smart URL resolution for PDF downloads (local preview vs. GitHub Pages + Releases).
 */
(function () {
  const SITE_CONFIG = {
    // Optional explicit override (updated automatically by scripts/publish_to_github.ps1).
    // Leave empty for auto-detection on <owner>.github.io/<repo>/ or localhost preview.
    githubRepo: "victorchina-ops/netanyahu-trial-archive",
    releaseBaseFallback: "",
  };

  function detectGithubRepo() {
    if (SITE_CONFIG.githubRepo && SITE_CONFIG.githubRepo.includes("/")) {
      return SITE_CONFIG.githubRepo.trim();
    }
    const host = (window.location.hostname || "").toLowerCase();
    if (host.endsWith(".github.io")) {
      const owner = host.slice(0, -".github.io".length);
      const parts = window.location.pathname.split("/").filter(Boolean);
      if (owner && parts.length >= 1) {
        return `${owner}/${parts[0]}`;
      }
      if (owner) {
        return `${owner}/${owner}.github.io`;
      }
    }
    return "";
  }

  function isLocalHost() {
    const host = (window.location.hostname || "").toLowerCase();
    return host === "localhost" || host === "127.0.0.1" || host === "::1" || window.location.protocol === "file:";
  }

  function getPdfUrl(doc) {
    if (!doc || !doc.release_tag || !doc.asset_name) return "#";
    if (isLocalHost()) {
      return `/local-releases/${encodeURIComponent(doc.release_tag)}/${encodeURIComponent(doc.asset_name)}`;
    }
    const repo = detectGithubRepo();
    if (repo) {
      return `https://github.com/${repo}/releases/download/${encodeURIComponent(doc.release_tag)}/${encodeURIComponent(doc.asset_name)}`;
    }
    return "#releases-hub";
  }

  function getReleaseTagUrl(tag) {
    if (isLocalHost()) {
      return `#archive/cat/${encodeURIComponent(tag)}`;
    }
    const repo = detectGithubRepo();
    if (repo) {
      return `https://github.com/${repo}/releases/tag/${encodeURIComponent(tag)}`;
    }
    return "#releases-hub";
  }

  function getRepoReleasesRoot() {
    const repo = detectGithubRepo();
    return repo ? `https://github.com/${repo}/releases` : "";
  }

  window.ARCHIVE_CONFIG = {
    config: SITE_CONFIG,
    detectGithubRepo,
    isLocalHost,
    getPdfUrl,
    getReleaseTagUrl,
    getRepoReleasesRoot,
  };
})();
