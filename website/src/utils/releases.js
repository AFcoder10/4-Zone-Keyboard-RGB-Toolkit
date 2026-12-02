const REPO_API_BASE = 'https://api.github.com/repos/AFcoder10/4-Zone-Keyboard-RGB-Toolkit';

function parseTagParts(tagName) {
  if (typeof tagName !== 'string') return [];
  return tagName
    .replace(/^v/i, '')
    .split(/[^0-9]+/)
    .filter(Boolean)
    .map(Number);
}

function compareReleasesDesc(a, b) {
  const timeA = Date.parse(a.published_at || a.created_at || '') || 0;
  const timeB = Date.parse(b.published_at || b.created_at || '') || 0;
  if (timeA !== timeB) return timeB - timeA;

  const partsA = parseTagParts(a.tag_name);
  const partsB = parseTagParts(b.tag_name);
  const len = Math.max(partsA.length, partsB.length);
  for (let i = 0; i < len; i += 1) {
    const diff = (partsB[i] || 0) - (partsA[i] || 0);
    if (diff !== 0) return diff;
  }
  return 0;
}

async function fetchJsonOrNull(url, signal) {
  const res = await fetch(url, { cache: 'no-store', signal });
  if (!res.ok) return null;
  return res.json();
}

/**
 * Fetches `/releases/latest` and `/releases?per_page=100` in parallel,
 * merges and deduplicates non-draft releases newest-first, and prefers
 * GitHub's `/releases/latest` payload for the primary release.
 */
export async function fetchLatestAndReleases(signal) {
  const [latestSettled, listSettled] = await Promise.allSettled([
    fetchJsonOrNull(`${REPO_API_BASE}/releases/latest`, signal),
    fetchJsonOrNull(`${REPO_API_BASE}/releases?per_page=100`, signal),
  ]);

  if (signal?.aborted) {
    throw new DOMException('Aborted', 'AbortError');
  }

  const latestData = latestSettled.status === 'fulfilled' ? latestSettled.value : null;
  const listData = listSettled.status === 'fulfilled' ? listSettled.value : null;

  const validLatest =
    latestData && typeof latestData === 'object' && !latestData.message && latestData.tag_name && !latestData.draft
      ? latestData
      : null;

  const validList = Array.isArray(listData) ? listData : [];

  const mergedByKey = new Map();
  const addRelease = (rel) => {
    if (!rel || typeof rel !== 'object' || rel.draft) return;
    const key = rel.tag_name || (rel.id != null ? String(rel.id) : '');
    if (!key || mergedByKey.has(key)) return;
    mergedByKey.set(key, rel);
  };

  addRelease(validLatest);
  for (const rel of validList) {
    addRelease(rel);
  }

  const releases = Array.from(mergedByKey.values()).sort(compareReleasesDesc);
  const latestRelease = validLatest || releases[0] || null;

  return { latestRelease, releases };
}
