/**
 * Public Android APK Release Metadata Resolver
 *
 * Fetches the latest published Android APK release from the dedicated public
 * GitHub Releases repository (UniteCare-Team/unitecare-releases) so anonymous
 * Android users can download signed APKs while UniteCare-Team/UniteCare stays
 * private. Never invents placeholder URLs or fake builds.
 */

export const GITHUB_REPO_OWNER = 'UniteCare-Team';
export const GITHUB_REPO_NAME = 'unitecare-releases';
export const ANDROID_APPLICATION_ID = 'org.unitecare.mobile';
export const EXPECTED_APK_ASSET_NAME = 'unitecare-android.apk';

export const GITHUB_LATEST_RELEASE_API_URL =
  `https://api.github.com/repos/${GITHUB_REPO_OWNER}/${GITHUB_REPO_NAME}/releases/latest`;
export const GITHUB_RELEASES_PAGE_URL =
  `https://github.com/${GITHUB_REPO_OWNER}/${GITHUB_REPO_NAME}/releases`;
export const GITHUB_LATEST_APK_STABLE_URL =
  `https://github.com/${GITHUB_REPO_OWNER}/${GITHUB_REPO_NAME}/releases/latest/download/${EXPECTED_APK_ASSET_NAME}`;

export interface GitHubReleaseAsset {
  name: string;
  size: number;
  browser_download_url: string;
  content_type?: string;
}

export interface GitHubReleasePayload {
  tag_name?: string;
  name?: string;
  published_at?: string;
  html_url?: string;
  body?: string;
  draft?: boolean;
  prerelease?: boolean;
  assets?: GitHubReleaseAsset[];
}

export type AndroidReleaseResolution =
  | {
      status: 'available';
      version: string;
      tagName: string;
      releaseName: string;
      fileName: string;
      fileSizeBytes: number;
      fileSizeFormatted: string;
      downloadUrl: string;
      stableDownloadUrl: string;
      checksumUrl: string | null;
      releasePageUrl: string;
      publishedAt: string | null;
      releaseNotes: string;
    }
  | {
      status: 'pending_release';
      reason: string;
      releasesPageUrl: string;
    };

export function formatApkSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '—';
  const mb = bytes / (1024 * 1024);
  if (mb >= 1) return `${mb.toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export function extractVersionFromTag(tagName: string): string {
  const cleaned = tagName.trim().replace(/^android-v/i, '').replace(/^v/i, '');
  return cleaned || tagName.trim();
}

export function parseAndroidReleasePayload(
  payload: GitHubReleasePayload | null | undefined
): AndroidReleaseResolution {
  if (!payload || payload.draft || payload.prerelease) {
    return {
      status: 'pending_release',
      reason: 'No signed Android APK release has been published yet.',
      releasesPageUrl: GITHUB_RELEASES_PAGE_URL,
    };
  }

  const assets = Array.isArray(payload.assets) ? payload.assets : [];
  const apkAsset =
    assets.find(
      (a) =>
        a.name === EXPECTED_APK_ASSET_NAME &&
        typeof a.browser_download_url === 'string' &&
        a.browser_download_url.startsWith('https://') &&
        a.size > 0
    ) ??
    assets.find(
      (a) =>
        a.name.toLowerCase().endsWith('.apk') &&
        typeof a.browser_download_url === 'string' &&
        a.browser_download_url.startsWith('https://') &&
        a.size > 0
    );

  if (!apkAsset) {
    return {
      status: 'pending_release',
      reason: 'The latest GitHub Release does not include an installable Android APK yet.',
      releasesPageUrl: payload.html_url || GITHUB_RELEASES_PAGE_URL,
    };
  }

  const checksumAsset = assets.find(
    (a) =>
      a.name.toLowerCase().endsWith('.sha256') &&
      typeof a.browser_download_url === 'string' &&
      a.browser_download_url.startsWith('https://')
  );

  const tagName = (payload.tag_name || 'v1.0.0').trim();
  const downloadUrl =
    apkAsset.name === EXPECTED_APK_ASSET_NAME
      ? GITHUB_LATEST_APK_STABLE_URL
      : apkAsset.browser_download_url;

  return {
    status: 'available',
    version: extractVersionFromTag(tagName),
    tagName,
    releaseName: (payload.name || `UniteCare Android ${tagName}`).trim(),
    fileName: apkAsset.name,
    fileSizeBytes: apkAsset.size,
    fileSizeFormatted: formatApkSize(apkAsset.size),
    downloadUrl,
    stableDownloadUrl: GITHUB_LATEST_APK_STABLE_URL,
    checksumUrl: checksumAsset?.browser_download_url ?? null,
    releasePageUrl: payload.html_url || GITHUB_RELEASES_PAGE_URL,
    publishedAt: payload.published_at ?? null,
    releaseNotes: (payload.body || '').trim(),
  };
}

export async function fetchLatestAndroidRelease(
  fetchImpl: typeof fetch = fetch
): Promise<AndroidReleaseResolution> {
  try {
    const res = await fetchImpl(GITHUB_LATEST_RELEASE_API_URL, {
      headers: {
        Accept: 'application/vnd.github+json',
      },
      cache: 'no-store',
    });

    if (res.status === 404) {
      return {
        status: 'pending_release',
        reason: 'No public Android APK release has been published yet.',
        releasesPageUrl: GITHUB_RELEASES_PAGE_URL,
      };
    }

    if (!res.ok) {
      return {
        status: 'pending_release',
        reason: `Unable to verify the latest Android release right now (HTTP ${res.status}).`,
        releasesPageUrl: GITHUB_RELEASES_PAGE_URL,
      };
    }

    const data = (await res.json()) as GitHubReleasePayload;
    return parseAndroidReleasePayload(data);
  } catch {
    return {
      status: 'pending_release',
      reason: 'Unable to reach GitHub Releases right now. Please try again or use the Web Portal.',
      releasesPageUrl: GITHUB_RELEASES_PAGE_URL,
    };
  }
}
