/**
 * Cloudflare Pages Function: /download/windows and /download/android
 *
 * Redirects visitors directly to the latest binary installer (.exe or .apk)
 * without ever showing the GitHub web interface. Zero bandwidth cost,
 * cached at Cloudflare edge for 5 minutes, and auto-updates on every release.
 */

const REPO = "todda98/omniko";
const FALLBACK_RELEASES = `https://github.com/${REPO}/releases/latest`;

async function fetchReleases() {
  const headers = {
    Accept: "application/vnd.github+json",
    "User-Agent": "omniko-space-downloader/3.2",
  };
  const cfCache = { cacheTtl: 300, cacheEverything: true };

  // Prefer the promoted "latest" release first, then scan recent releases (e.g. for APK if packaged separately)
  const [latestRes, listRes] = await Promise.all([
    fetch(`https://api.github.com/repos/${REPO}/releases/latest`, { headers, cf: cfCache }),
    fetch(`https://api.github.com/repos/${REPO}/releases?per_page=8`, { headers, cf: cfCache }),
  ]);

  const releases = [];
  if (latestRes.ok) {
    const latest = await latestRes.json();
    if (latest && Array.isArray(latest.assets)) releases.push(latest);
  }
  if (listRes.ok) {
    const list = await listRes.json();
    if (Array.isArray(list)) {
      for (const rel of list) {
        if (rel && Array.isArray(rel.assets) && !releases.some((r) => r.id === rel.id)) {
          releases.push(rel);
        }
      }
    }
  }
  return releases;
}

export function pickAssetUrl(releases, platform) {
  const p = String(platform || "").toLowerCase();
  for (const rel of releases) {
    const assets = Array.isArray(rel?.assets) ? rel.assets : [];
    if (p === "windows" || p === "win" || p === "exe") {
      // Prefer full Setup .exe installer over raw zip or patch
      const setupExe = assets.find((a) => {
        const name = String(a?.name || "").toLowerCase();
        return name.endsWith(".exe") && name.includes("setup");
      });
      if (setupExe?.browser_download_url) return setupExe.browser_download_url;
      const anyExe = assets.find((a) => String(a?.name || "").toLowerCase().endsWith(".exe"));
      if (anyExe?.browser_download_url) return anyExe.browser_download_url;
    } else if (p === "android" || p === "apk") {
      const apk = assets.find((a) => String(a?.name || "").toLowerCase().endsWith(".apk"));
      if (apk?.browser_download_url) return apk.browser_download_url;
    } else if (p === "msix" || p === "store") {
      const msix = assets.find((a) => String(a?.name || "").toLowerCase().endsWith(".msix"));
      if (msix?.browser_download_url) return msix.browser_download_url;
    }
  }
  return null;
}

export async function onRequestGet(context) {
  const platform = String(context.params?.platform || "").toLowerCase();
  if (!["windows", "win", "exe", "android", "apk", "msix", "store"].includes(platform)) {
    return new Response("Unknown platform. Use /download/windows, /download/android, or /download/msix.", { status: 404 });
  }

  try {
    const releases = await fetchReleases();
    const downloadUrl = pickAssetUrl(releases, platform);
    if (downloadUrl) {
      return new Response(null, {
        status: 302,
        headers: {
          Location: downloadUrl,
          "Cache-Control": "public, max-age=300",
        },
      });
    }
  } catch {
    // Fall through cleanly if GitHub API is temporarily unreachable
  }

  return new Response(null, {
    status: 302,
    headers: {
      Location: FALLBACK_RELEASES,
      "Cache-Control": "no-store",
    },
  });
}
