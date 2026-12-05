# Third-party dependency inventory (verify versions/licenses before distribution)
| Component | Use | License (to verify) |
|---|---|---|
| Python standard library | core engine | PSF License |
| Kivy 2.3.0 | UI | MIT |
| Plyer | TTS / notifications | MIT |
| python-for-android / Buildozer | build tooling | MIT |
| Android SDK/NDK | build toolchain | Android SDK License / Apache 2.0 |
Transitive libraries bundled by python-for-android (SDL2, OpenSSL, libffi, etc.) carry their own licenses; generate a full list from the built APK before commercial release. This project's own license is not chosen yet — add a LICENSE file.
