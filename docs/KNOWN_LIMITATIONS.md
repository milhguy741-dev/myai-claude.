# Status and known limitations
**Implemented & tested (24 unit tests, desktop Python):** NLU incl. Indonesian polite forms, ambiguity/unknown handling, learning (confirm-to-learn, conflicts, unsafe/builtin rejection, corrupted data recovery), memory persistence/deletion, sandboxed file tools, backups, destructive confirmation, permissions, log redaction, external-AI failure modes (offline/quota/auth/limits) with mocked transport, restart persistence.
**Implemented, NOT tested:** Kivy UI (`main.py`), Android TTS/notifications via plyer, permission request, buildozer.spec, CI workflow, real Gemini calls (model name `gemini-2.0-flash` unverified; configurable), APK build.
**Not implemented:** microphone/speech-to-text, SAF folder picker (file tools work in app-private `files/` only), Android background tasks, true dark/light live switching (needs restart), encrypted key storage (Android Keystore), Kotlin/Gradle native app (design uses Kivy).
**Platform limits:** Android 10+ scoped storage blocks arbitrary external paths; no APK was compiled in this environment (no network/SDK).
**Learning:** exact-phrase matching only (no parameterised patterns).
