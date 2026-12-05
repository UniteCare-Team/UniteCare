# UniteCare Android Release Signing & Publishing Guide ($0/month)

UniteCare builds and publishes signed Android release APKs using free GitHub Actions (`ubuntu-latest` with Java 17 + Android SDK + Gradle) and serves the public download page on the existing Cloudflare Workers deployment (`https://unitecare-ngo-portal.hardj1824.workers.dev/download`).

## 1. One-Time Release Keystore Setup (Local Machine Only — Never Commit!)

Generate an Android release keystore locally (keep a secure offline backup; losing this keystore prevents future in-place APK upgrades):

```bash
keytool -genkeypair -v \
  -storetype PKCS12 \
  -keystore unitecare-release.keystore \
  -alias unitecare-release \
  -keyalg RSA \
  -keysize 2048 \
  -validity 10000
```

Encode the keystore to single-line base64 and store the 4 secrets in GitHub Actions:

```bash
base64 -w 0 unitecare-release.keystore | gh secret set ANDROID_KEYSTORE_BASE64 -R UniteCare-Team/UniteCare
gh secret set ANDROID_KEY_ALIAS -R UniteCare-Team/UniteCare --body "unitecare-release"
gh secret set ANDROID_KEYSTORE_PASSWORD -R UniteCare-Team/UniteCare
gh secret set ANDROID_KEY_PASSWORD -R UniteCare-Team/UniteCare
```

Verify repository variable `BACKEND_API_URL` is set to the HTTPS backend (`https://unitecare-backend.onrender.com`):

```bash
gh variable list -R UniteCare-Team/UniteCare
```

## 2. Publish a Signed Release APK

Once `feat/wp7-volunteer-field-mobile` is merged to `main` (or triggered from the branch):

1. Open **GitHub Actions → Build & Publish Android Release APK → Run workflow** (or push a tag `android-v1.0.0`).
2. The workflow validates `BACKEND_API_URL`, runs tests/typechecks, builds `assembleRelease` signed with your keystore, verifies with `apksigner`, and publishes `unitecare-android.apk` + `unitecare-android.apk.sha256` to GitHub Releases.
3. The public download page at `https://unitecare-ngo-portal.hardj1824.workers.dev/download` automatically detects the new GitHub Release and displays the live version, exact file size, SHA-256 link, and direct HTTPS **Download for Android (.apk)** button.

## 3. Public Download Visibility Note

`UniteCare-Team/UniteCare` is currently a **private** GitHub repository. Unauthenticated Android users cannot download GitHub Release assets directly from a private repository (`404 Not Found` without GitHub login). Before sharing the public download link with external Android users, either make the repository public or publish the signed APK asset to a dedicated public release repository (e.g., `UniteCare-Team/unitecare-releases`) and update `GITHUB_REPO_NAME` in `apps/ngo-portal/src/lib/android-release.ts`.

## 4. Production Backend OTP Note

In `render.yaml`, `UNITECARE_OTP_DELIVERY_PROVIDER` is currently set to `unavailable` under the `$0/month` free-tier constraint. Health (`/api/v1/health/live`, `/api/v1/health/ready`) and public NGO discovery (`/api/v1/onboarding/organizations`) are live on `https://unitecare-backend.onrender.com`, while real SMS OTP sign-in requires configuring an SMS delivery provider on the Render backend service.
