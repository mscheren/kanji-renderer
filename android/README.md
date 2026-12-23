# Kanji Renderer for Android

Standalone Android app (sideloaded APK) with the same features as the desktop app, plus photos from the camera. The
APK contains the Python package from `../src` ([Chaquopy](https://chaquo.com/chaquopy/)), which runs a local server
on `127.0.0.1`. The app shows its pages in a WebView. This folder contains only the Android shell: start-up, file
chooser, settings and the back button.

Requirements: Android 8.0 (API 26) or later, a Gemini API key, internet access.

## Toolchain (Linux or WSL, once)

All tools go to the home directory, no root needed.

| Tool | Version | Location |
| --- | --- | --- |
| JDK (Temurin) | 17 | `~/.local/jdk-17` |
| Android command-line tools | latest | `~/Android/Sdk/cmdline-tools/latest` |
| Android SDK: platform-tools, platform 35, build-tools 35.0.0 | | `~/Android/Sdk` |
| Android NDK | 28.2.13676358 | `~/Android/Sdk/ndk` |
| Rust with the targets `aarch64-linux-android` and `x86_64-linux-android` | stable | `~/.cargo`, `~/.rustup` |
| maturin | 1.x | `uv tool install maturin` |

1. JDK: unpack the Linux x64 archive from [Adoptium](https://adoptium.net/temurin/releases/?version=17) to
   `~/.local/jdk-17` (`tar xzf <archive> -C ~/.local/jdk-17 --strip-components=1`).
2. Android SDK: unpack the "Command line tools only" archive from
   [developer.android.com](https://developer.android.com/studio#command-line-tools-only) so that its `cmdline-tools`
   folder becomes `~/Android/Sdk/cmdline-tools/latest`, then:

   ```bash
   export JAVA_HOME=~/.local/jdk-17
   ~/Android/Sdk/cmdline-tools/latest/bin/android sdk --sdk=$HOME/Android/Sdk install \
     platform-tools platforms/android-35 build-tools/35.0.0 ndk/28.2.13676358
   ```

3. Rust and maturin (`pydantic-core` has no Android wheels and is compiled from source):

   ```bash
   curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --no-modify-path --profile minimal \
     -t aarch64-linux-android -t x86_64-linux-android
   uv tool install maturin
   ```

4. Python: `uv sync` in the repository root. The build uses `.venv/bin/python` (must be Python 3.12, as the app).

Gradle and the Chaquopy plugin are downloaded by `gradlew` on the first build.

## Signing Key (once)

Release APKs are signed with your own key. Keep the key file and its password outside the repository and back them
up: an update can only be installed over an app signed with the same key, and uninstalling deletes the app data.

```bash
umask 077
~/.local/jdk-17/bin/keytool -genkeypair -keystore ~/.android/kanji-renderer-release.jks -storetype PKCS12 \
  -alias kanji-renderer -keyalg RSA -keysize 4096 -validity 10950 -dname "CN=Kanji Renderer"
```

Then add to `~/.gradle/gradle.properties` (file mode 600):

```properties
kanjiRendererKeystore=/home/<user>/.android/kanji-renderer-release.jks
kanjiRendererKeyAlias=kanji-renderer
kanjiRendererKeystorePassword=<password>
```

## Build

```bash
scripts/build_android.sh          # signed release APK for phones (arm64-v8a)
scripts/build_android.sh debug    # debug APK for phones and the emulator (arm64-v8a and x86_64)
```

The script updates `android/requirements.txt` from `uv.lock`, compiles the `pydantic-core` wheels if they are missing
for the locked version (about 3 minutes, result in `android/wheels/`), runs Gradle and prints the APK path. The first
build takes about 5 minutes. The debug app (`dev.kanjirenderer.app.debug`) installs next to the release app.

The version name and code come from `version` in `pyproject.toml` (1.2.3 becomes version code 10203).

## Install

- **Phone without a cable:** copy the APK to the phone (for example from
  `\\wsl.localhost\<distribution>\<path>\android\app\build\outputs\apk\release\app-release.apk`), open it and allow
  the installation from this source.
- **Phone or emulator with adb:** `~/Android/Sdk/platform-tools/adb install -r <apk>`

On the first start the app asks for the Gemini API key. The settings (key, model, reasoning effort for images) are
reachable later through "Settings" at the bottom of the analysis drawer. The first start after an install or update
takes about 15 seconds.

## Emulator (optional)

Needs `/dev/kvm` access (user in group `kvm`). One-time setup:

```bash
export JAVA_HOME=~/.local/jdk-17 ANDROID_HOME=~/Android/Sdk
~/Android/Sdk/cmdline-tools/latest/bin/android sdk --sdk=$ANDROID_HOME install emulator \
  system-images/android-35/google_apis/x86_64
echo no | ~/Android/Sdk/cmdline-tools/latest/bin/avdmanager create avd -n kanji -d pixel_7 \
  -k 'system-images;android-35;google_apis;x86_64'
```

Start: `~/Android/Sdk/emulator/emulator -avd kanji -camera-back emulated` (add `-no-window -gpu swiftshader_indirect`
without a display). The emulator needs about 4 GiB RAM. Do not build while it runs: a Gradle build needs about 3 GiB
more, which exceeds the memory of a default WSL VM (half of the host RAM). `scripts/build_android.sh` stops the
Gradle daemon after each build.

## Security

- The local server accepts only requests with a random token per start (cookie `kr_token`). Other apps on the phone
  can reach `127.0.0.1`, but cannot use the server or the API key without it.
- The API key is encrypted with AES-GCM and a key in the Android Keystore. It is never logged, never shown again
  and excluded from backups.
- The WebView loads only pages from the local server. Plain HTTP is allowed only for `127.0.0.1`.
- Photos are taken by the camera app (no camera permission) and deleted from the app cache on the next start. The
  uploaded copies are stored in the app database.

## Troubleshooting

- **Release build: "No signing key configured"**: set up the signing key, see above.
- **`No matching distribution found for <package>`**: Chaquopy installs only wheels. For a compiled package, look up
  the available version on [chaquo.com/pypi-13.1](https://chaquo.com/pypi-13.1/) and add it to `OVERRIDES` in
  `scripts/export_android_requirements.py`.
- **`pydantic-core` wheel missing after a dependency update**: run `scripts/build_android.sh` again, it builds the
  wheels for the new version.
- **"The app could not start" with a Python error**: the full log is in `adb logcat -s python.stderr`.
- **`CERTIFICATE_VERIFY_FAILED`**: `kanji_renderer.mobile.start()` sets `SSL_CERT_FILE` to the CA bundle of
  Chaquopy. Check that the file named in the error exists.
- **WSL restarts during a build or with the emulator**: out of memory, see "Emulator". More memory: `memory=` in
  `%UserProfile%\.wslconfig`, then `wsl --shutdown`.
- **"Unable to strip the following libraries" during the build**: harmless, the libraries are packed unstripped.
