# Kanji Renderer

Local Flask web app: upload an image, Gemini detects Japanese Kanji writing and the app renders the characters with
their Katakana reading below. Hovering a Kanji shows its meaning and all of its readings. A chat below the render
answers questions about the image (English or Japanese, image attachments supported).

The same app also runs standalone on Android phones, see [Android Version](#android-version).

## Setup

```bash
cp .env.example .env   # then set GEMINI_API_KEY
uv sync
```

Upgrading from a version before 2026-12-22: rename `GEMINI_MODEL_ANALYSIS` and `REASONING_EFFORT_ANALYSIS` in `.env`
to `GEMINI_MODEL_RECOGNITION` and `REASONING_EFFORT_RECOGNITION` (the app refuses to start with the old names). The
database is migrated automatically on the first start (tables `projects` to `analyses`).

## Run

```bash
uv run kanji-renderer                 # shortcut for: uv run flask --app kanji_renderer run
uv run kanji-renderer --port 5001     # other options: --host, --debug (auto-reload)
```

Open <http://127.0.0.1:5000>. Analyses, images and chat messages are stored in the SQLite file set by `DB_PATH`
(default `data/app.db`).

## Usage

- **Analyses**: "New analysis" in the sidebar. The name is set from the first content until you rename the analysis
  yourself (pencil icon or double click): an image with Kanji names the analysis after its transcribed text (first
  30 characters, e.g. 往人), any other image after the model's description of it, and a first chat message after an
  LLM title that includes the Kanji asked about.
- **Image render**: drag and drop, paste (Ctrl+V outside the chat input) or select an image (PNG, JPEG, WebP).
  Each analysis holds exactly one render; uploading another image replaces it after a confirmation.
- **Determinism**: the recognition runs with temperature 0 and a fixed JSON schema. An analysis stores its render, so
  reopening it always shows the same result; uploading the same image to the same analysis again keeps that render.
  Every new image, and the same image in another analysis, is recognized anew. Images without Japanese Kanji show
  exactly `No Kanji found.`
- **Writing direction**: horizontal text, vertical text (columns top to bottom, right to left) and mixed layouts
  are transcribed in reading order and always displayed as left-to-right lines (one line per row or column).
- **Kanji details (hover box)**: meanings, on'yomi and kun'yomi come from the [Jotoba](https://jotoba.de) dictionary
  (one request per 10 distinct Kanji, at most `DICTIONARY_MAX_KANJI` per render). If Jotoba has no entry or cannot be
  reached, the model's data is shown instead; the hover box always names its source.
- **Chat**: ask about the render in English or Japanese. Paste, drop or attach images (up to 4 per message).
- **Dark mode**: follows the system setting. The sun/moon button next to the app name switches the theme; the choice
  is kept in the browser, and switching back to the system theme follows the system again.
- **Sidebar width**: drag the right edge of the sidebar (200 px to 520 px, at most half the window), or focus it
  with Tab and use the arrow keys. A double click restores the default width. The width is kept in the browser.
- **Phones and touch screens**: narrow windows show the analyses in a drawer (menu button) and everything in one
  column. On touch devices a tap on a Kanji opens its details in a sheet, images come from the camera ("Take photo")
  or the gallery, and Enter in the chat writes a new line (the button sends).
- **Large images** are scaled down in the browser to about 4 megapixels before the upload.

## Development

```bash
uv run pytest                      # unit and integration tests with coverage (fake LLM, no API calls)
RUN_LIVE_TESTS=1 uv run pytest -m live --no-cov   # smoke tests against the real Gemini and Jotoba APIs
uv run pytest -m e2e --no-cov      # browser tests (Playwright, headless Chromium, fake LLM, no API calls)
uv run --with pillow python scripts/make_test_fixtures.py   # regenerate the sample images in tests/fixtures
uv run --with fonttools python scripts/make_android_icon.py --font-dir <dir>   # regenerate the Android app icon and favicon
uv run python scripts/export_android_requirements.py   # update android/requirements.txt (also done by the build)
uv run ruff format && uv run ruff check
uv run mypy src && uv run pylint src && uv run bandit -c pyproject.toml -r src
```

The browser tests need Chromium once: `uv run playwright install chromium`. On a bare Linux/WSL system Chromium
also needs the system library libnss3 (`sudo apt-get install -y libnss3`).
Add `--headed` to watch a run, or `--screenshot on --output <dir>` to keep a screenshot per test.

## Android Version

`android/` builds a standalone APK: the Python package from `src/` runs on the phone, the UI is the same page in a
WebView. Images can also be taken with the camera. Every phone has its own database and needs its own Gemini API key.
Setup, build and installation: [android/README.md](android/README.md).

```bash
scripts/build_android.sh          # signed release APK for phones
scripts/build_android.sh debug    # debug APK, also for the emulator
```

## Two Versions, One Codebase

Desktop and Android use the same Python package and the same frontend. A change in `src/` reaches both apps with
the next build, without changes in `android/`.

1. Features go into `src/kanji_renderer`, never into `android/`.
2. Differences between devices depend on capabilities, not on the platform: media queries in `static/mobile.css` and
   the checks in `static/js/device.js` (window width, `pointer: coarse`, `hover: hover`). Differences in the
   backend come from `Settings` (`access_token`, `settings_url`), which only `mobile.py` sets.
3. `android/` contains only what the browser does on the desktop: start-up, file chooser, settings, back button.
   The page offers the back button through `window.kanjiRenderer.back()` (`static/js/back.js`).
4. After a dependency change, run `scripts/build_android.sh`: it updates `android/requirements.txt` and builds the
   `pydantic-core` wheels for a new version. New runtime dependencies with compiled parts need an Android wheel
   (see the troubleshooting in `android/README.md`).
5. Test changes to the UI with the desktop and the phone browser tests (`tests/e2e/test_mobile_ui.py`, Pixel 7
   emulation): `uv run pytest -m e2e --no-cov`.

## Structure

| Path | Purpose |
| --- | --- |
| `src/kanji_renderer/config.py` | Settings from `.env`, validated at startup |
| `src/kanji_renderer/cli.py` | `kanji-renderer` console command |
| `src/kanji_renderer/mobile.py` | Entry point for the Android app: server with access token |
| `src/kanji_renderer/db.py`, `schema.sql` | SQLite connection, schema, migration of older databases |
| `src/kanji_renderer/repository/` | Data access for analyses, images and renders, chat messages |
| `src/kanji_renderer/images.py` | Upload validation (magic bytes, size) |
| `src/kanji_renderer/kana.py` | Kana and Kanji character helpers |
| `src/kanji_renderer/dictionary/` | Jotoba Kanji dictionary client |
| `src/kanji_renderer/llm/` | Gemini client, prompts, response schemas (fake client: `tests/fakes.py`) |
| `src/kanji_renderer/services/` | Image recognition, dictionary data, title inference, chat |
| `src/kanji_renderer/web/` | Flask blueprints (page, analyses, render, chat) |
| `src/kanji_renderer/templates/`, `static/` | Single page UI (vanilla JavaScript modules) |
| `src/kanji_renderer/static/mobile.css` | Phone layout and touch input |
| `android/` | Android shell (Kotlin, Gradle), see `android/README.md` |
| `android/requirements.txt` | Locked versions for the Android app, generated from `uv.lock` |
| `scripts/build_android.sh`, `build_android_wheels.sh` | Android build, `pydantic-core` wheels for Android |

## Data Sources and Licences

Kanji details are retrieved from [Jotoba](https://jotoba.de) (free, non-commercial; its terms allow "normal use by apps
and scripts at a moderate pace"). The data is KANJIDIC2 of the
[Electronic Dictionary Research and Development Group](https://www.edrdg.org/edrdg/licence.html), used under
CC BY-SA 4.0 in conformance with the group's licence.

The Android app icon and the favicon use glyph outlines of Noto Serif JP and Noto Sans JP
([SIL Open Font License 1.1](https://openfontlicense.org)).
