# UniteCare Android Release Signing & Public Distribution Guide ($0/month)

UniteCare builds signed Android release APKs using free GitHub Actions (`ubuntu-latest` with Java 17 + Android SDK + Gradle), publishes release assets to the dedicated **public** repository `UniteCare-Team/unitecare-releases` (keeping `UniteCare-Team/UniteCare` **private**), and serves the mobile-first public download page on the existing Cloudflare Workers deployment:

- **Public Download Page:** `https://unitecare-ngo-portal.hardj1824.workers.dev/download`
- **Public Releases Repository:** `https://github.com/UniteCare-Team/unitecare-releases`
- **Stable Latest APK URL (active after first release is published):** `https://github.com/UniteCare-Team/unitecare-releases/releases/latest/download/unitecare-android.apk`

---

## 1. One-Time Release Keystore Setup (Local Machine Only — Never Commit!)

Generate an Android release keystore on your local machine and store an encrypted offline backup (losing this keystore prevents future in-place APK upgrades on users' devices).

### Option A — Windows PowerShell (requires JDK 17+ `keytool` and GitHub CLI `gh`)

```powershell
# 1. Generate PKCS12 Android release keystore locally (outside the git repository)
keytool -genkeypair -v `
  -storetype PKCS12 `
  -keystore "$HOME\unitecare-release.keystore" `
  -alias unitecare-release `
  -keyalg RSA `
  -keysize 2048 `
  -validity 10000

# 2. Base64-encode the keystore and upload the 4 signing secrets to UniteCare-Team/UniteCare
$b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes("$HOME\unitecare-release.keystore"))
$b64 | gh secret set ANDROID_KEYSTORE_BASE64 -R UniteCare-Team/UniteCare
gh secret set ANDROID_KEY_ALIAS -R UniteCare-Team/UniteCare --body "unitecare-release"
gh secret set ANDROID_KEYSTORE_PASSWORD -R UniteCare-Team/UniteCare
gh secret set ANDROID_KEY_PASSWORD -R UniteCare-Team/UniteCare
```

### Option B — Linux / macOS Bash

```bash
# 1. Generate PKCS12 Android release keystore locally (outside the git repository)
keytool -genkeypair -v \
  -storetype PKCS12 \
  -keystore "$HOME/unitecare-release.keystore" \
  -alias unitecare-release \
  -keyalg RSA \
  -keysize 2048 \
  -validity 10000

# 2. Base64-encode the keystore and upload the 4 signing secrets to UniteCare-Team/UniteCare
base64 -w 0 "$HOME/unitecare-release.keystore" | gh secret set ANDROID_KEYSTORE_BASE64 -R UniteCare-Team/UniteCare
gh secret set ANDROID_KEY_ALIAS -R UniteCare-Team/UniteCare --body "unitecare-release"
gh secret set ANDROID_KEYSTORE_PASSWORD -R UniteCare-Team/UniteCare
gh secret set ANDROID_KEY_PASSWORD -R UniteCare-Team/UniteCare
```

---

## 2. One-Time Scoped Token for Public Release Publishing (`ANDROID_RELEASES_TOKEN`)

Because `UniteCare-Team/UniteCare` is **private** and `UniteCare-Team/unitecare-releases` is **public**, the workflow needs a narrowly scoped token to publish signed APK assets to `UniteCare-Team/unitecare-releases`:

1. Open **GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Set **Resource owner** to `UniteCare-Team`.
3. Under **Repository access**, select **Only select repositories** → choose **only** `UniteCare-Team/unitecare-releases`.
4. Under **Repository permissions**, grant **only**:
   - **Contents:** `Read and write`
   - Leave all other permissions set to `No access`.
5. Generate the token and store it securely as a secret on `UniteCare-Team/UniteCare` (never commit or paste it into files):

```powershell
# Works identically in Windows PowerShell and Linux/macOS Bash (prompts securely without echoing)
gh secret set ANDROID_RELEASES_TOKEN -R UniteCare-Team/UniteCare
```

Verify the required repository variable (`BACKEND_API_URL=https://unitecare-backend.onrender.com`) and all 5 secrets are present:

```powershell
gh variable list -R UniteCare-Team/UniteCare
gh secret list -R UniteCare-Team/UniteCare
```

---

## 3. Publish and Verify a Signed Release APK

1. Open **GitHub → `UniteCare-Team/UniteCare` → Actions → Build & Publish Android Release APK → Run workflow** (or push a tag `android-v1.0.0`).
2. The workflow automatically:
   - Fails closed if `BACKEND_API_URL`, `ANDROID_RELEASES_TOKEN`, or any of the 4 `ANDROID_KEYSTORE_*` secrets are missing.
   - Runs `@unitecare/api-client` and `@unitecare/android` typechecks and unit tests.
   - Builds `assembleRelease` signed with your keystore and verifies the signature via `apksigner verify --print-certs`.
   - Computes `unitecare-android.apk.sha256`.
   - Publishes `unitecare-android.apk` and `unitecare-android.apk.sha256` to `UniteCare-Team/unitecare-releases` under a versioned tag (`android-v<version>`) and marks it as `latest`.
   - Verifies anonymous (unauthenticated) HTTPS downloads of both the versioned and `/releases/latest/download/unitecare-android.apk` URLs.
   - Deletes the ephemeral keystore from runner temp storage (`if: always()`).
3. Open `https://unitecare-ngo-portal.hardj1824.workers.dev/download` on an Android device — it automatically resolves the latest signed APK from `UniteCare-Team/unitecare-releases` and displays the version, exact file size, SHA-256 link, and direct **Download for Android (.apk)** button.

---

## 4. Production Backend OTP Limitation (Zero-Billing Constraint)

In `render.yaml`, `UNITECARE_OTP_DELIVERY_PROVIDER` is set to `unavailable` under the strict `$0/month` free-tier constraint (`UnavailableSMSDeliveryProvider` fails closed with HTTP `502`).

- **Live today on `https://unitecare-backend.onrender.com`:** Health checks (`/api/v1/health/live`, `/api/v1/health/ready`) and public NGO discovery (`/api/v1/onboarding/organizations`).
- **Not active under `$0/month`:** Real SMS OTP delivery for mobile phone sign-in. UniteCare intentionally does **not** bypass authentication, return OTP codes to clients, create insecure public demo accounts, or enable `MockSMSDeliveryProvider` in production. Real SMS sign-in requires configuring an authorized SMS delivery provider on the Render backend service.
