[app]
title = LIVE Newsroom
package.name = livenewsroom
package.domain = nl.buildaroq
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
version = 7.5.0
requirements = python3==3.11.5,hostpython3==3.11.5,kivy,pyjnius,certifi,openssl,pillow,qrcode,instaloader,requests,urllib3,idna,charset-normalizer
orientation = all
fullscreen = 1
icon.filename = %(source.dir)s/icon.png
android.permissions = INTERNET,WAKE_LOCK
android.api = 35
android.minapi = 26
android.archs = arm64-v8a
android.ndk = 25b
p4a.branch = v2024.01.21
android.accept_sdk_license = True
[buildozer]
log_level = 2
warn_on_root = 1
