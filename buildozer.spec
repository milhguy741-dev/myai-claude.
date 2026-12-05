
[app]
title = MyAI
package.name = myai
# CHANGE package.domain to a domain you own before publishing (the org.example default is a placeholder).
package.domain = org.example
source.dir = .
source.include_exts = py,png,json
source.exclude_dirs = tests,docs,.github,bin,.buildozer
version = 0.1.0

requirements = python3==3.11.5,hostpython3==3.11.5,kivy==2.3.0,plyer

icon.filename = %(source.dir)s/icon.png
orientation = portrait
fullscreen = 0

android.permissions = INTERNET,ACCESS_NETWORK_STATE,POST_NOTIFICATIONS,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE
android.minapi = 28
android.api = 33
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.allow_backup = False

p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1

