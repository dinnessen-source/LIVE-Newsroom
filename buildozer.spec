[app]
title = LIVE Newsroom
package.name = livenewsroom
package.domain = nl.buildaroq
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
version = 7.0.0
requirements = python3,kivy,pyjnius,certifi,openssl
orientation = all
fullscreen = 1
icon.filename = %(source.dir)s/icon.png
android.permissions = INTERNET,WAKE_LOCK
android.api = 35
android.minapi = 23
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
[buildozer]
log_level = 2
warn_on_root = 1
android.build_tools_version = 35.0.0

