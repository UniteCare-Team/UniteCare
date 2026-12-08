import test from 'node:test';
import assert from 'node:assert/strict';
import {
  extractVersionFromTag,
  formatApkSize,
  GITHUB_LATEST_APK_STABLE_URL,
  GITHUB_LATEST_RELEASE_API_URL,
  GITHUB_REPO_NAME,
  parseAndroidReleasePayload,
} from './android-release';
import { isPublicRoute } from './route-policy';

test('Android Release Resolver: targets dedicated public release repository', () => {
  assert.equal(GITHUB_REPO_NAME, 'unitecare-releases');
  assert.equal(
    GITHUB_LATEST_RELEASE_API_URL,
    'https://api.github.com/repos/UniteCare-Team/unitecare-releases/releases/latest'
  );
  assert.equal(
    GITHUB_LATEST_APK_STABLE_URL,
    'https://github.com/UniteCare-Team/unitecare-releases/releases/latest/download/unitecare-android.apk'
  );
});

test('Android Release Resolver: parses valid GitHub Release APK and checksum metadata', () => {
  const result = parseAndroidReleasePayload({
    tag_name: 'android-v1.0.0',
    name: 'UniteCare Field Android v1.0.0',
    published_at: '2026-12-05T19:00:00Z',
    html_url: 'https://github.com/UniteCare-Team/unitecare-releases/releases/tag/android-v1.0.0',
    assets: [
      {
        name: 'unitecare-android.apk',
        size: 38 * 1024 * 1024,
        browser_download_url:
          'https://github.com/UniteCare-Team/unitecare-releases/releases/download/android-v1.0.0/unitecare-android.apk',
      },
      {
        name: 'unitecare-android.apk.sha256',
        size: 86,
        browser_download_url:
          'https://github.com/UniteCare-Team/unitecare-releases/releases/download/android-v1.0.0/unitecare-android.apk.sha256',
      },
    ],
  });

  assert.equal(result.status, 'available');
  if (result.status === 'available') {
    assert.equal(result.version, '1.0.0');
    assert.equal(result.fileSizeFormatted, '38.0 MB');
    assert.equal(result.fileName, 'unitecare-android.apk');
    assert.equal(result.downloadUrl, GITHUB_LATEST_APK_STABLE_URL);
    assert.equal(result.stableDownloadUrl, GITHUB_LATEST_APK_STABLE_URL);
    assert.ok(result.checksumUrl?.endsWith('.sha256'));
  }
});

test('Android Release Resolver: fails closed to pending_release when no APK asset exists, draft, or prerelease', () => {
  const empty = parseAndroidReleasePayload({
    tag_name: 'v0.1.0',
    assets: [],
  });
  assert.equal(empty.status, 'pending_release');

  const draft = parseAndroidReleasePayload({
    tag_name: 'android-v1.0.0',
    draft: true,
    assets: [
      {
        name: 'unitecare-android.apk',
        size: 20_000_000,
        browser_download_url: 'https://example.com/unitecare-android.apk',
      },
    ],
  });
  assert.equal(draft.status, 'pending_release');

  const prerelease = parseAndroidReleasePayload({
    tag_name: 'android-v1.0.2-rc1',
    prerelease: true,
    assets: [
      {
        name: 'unitecare-android.apk',
        size: 20_000_000,
        browser_download_url: 'https://example.com/unitecare-android.apk',
      },
    ],
  });
  assert.equal(prerelease.status, 'pending_release');

  assert.equal(formatApkSize(512 * 1024), '512 KB');
  assert.equal(extractVersionFromTag('android-v1.2.3'), '1.2.3');
});

test('Route Policy: /download is publicly accessible without authentication', () => {
  assert.equal(isPublicRoute('/download'), true);
  assert.equal(isPublicRoute('/'), true);
  assert.equal(isPublicRoute('/overview'), false);
});
