# MyAI — local-first personal assistant for Android

Python core (`myai/core`, stdlib only) + Kivy UI (`main.py`), packaged with Buildozer. Indonesian-first, works offline; Gemini is optional (bring your own API key).

## Layout
- `myai/core/` nlu, learning, memory, tools (sandboxed), engine, providers, settings, actions
- `main.py` Kivy UI (chat, activity, memory & patterns, settings)
- `tests/` unittest suite · `buildozer.spec` · `.github/workflows/build-apk.yml` · `docs/`

## Run tests (Termux or any Python 3.9+)
`python -m unittest discover -s tests -v`

## Build the APK without a computer
1. Create a free GitHub repo, upload this folder's contents (the web uploader works from a phone browser; make sure `.github/workflows/` is included).
2. Actions → "Build MyAI APK" → Run workflow. Download `myai-debug-apk` when finished.
3. Install the APK (allow "install unknown apps"). Release signing: see `docs/RELEASE.md`.
The workflow has NOT been run yet; first-run build errors are likely and need to be fixed from its log.

## Migrating from ~/myai
Existing modules were not available when this was written, so the core is self-contained. `learning.import_legacy(path, learned)` imports an old `learned_patterns.json` (format guessed, tolerant). Port any extra logic from your old `agent.py`/`tool_manager.py` into `myai/core/tools.py`.
