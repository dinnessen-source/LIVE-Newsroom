[app]
title = LIVE Newsroom
package.name = livenewsroom
package.domain = nl.buildaroq
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
version = 7.0.0

requirements = python3==3.11.5,hostpython3==3.11.5,kivy,pyjnius,certifi,openssl

orientation = all
fullscreen = 1
icon.filename = %(source.dir)s/icon.png

android.permissions = INTERNET,WAKE_LOCK
android.api = 35
android.minapi = 26
android.ndk = 25b
android.archs = arm64-v8a
android.accept_sdk_license = True

p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1

