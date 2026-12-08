# LIVE Newsroom V7.0 Android — eerste prototype

Pak de ZIP uit. Maak een GitHub-repository aan en plaats alle bestanden inclusief de verborgen map `.github` in de hoofdmap. Open Actions → Bouw Android APK → Run workflow. Na een geslaagde build staat de APK in het artifact LIVE-Newsroom-Android. Pak dat artifact uit en installeer de APK op Android. Sta installatie uit die bron alleen toe als je de APK vertrouwt. Dit is een debug-build, niet bedoeld voor Play Store-publicatie.

Vijf keer binnen vier seconden op de klok tikken opent instellingen. Radio start pas na Radio aan. De app gebruikt internet en houdt het scherm aan zolang de app zichtbaar is.

Dit is een eerste Kivy-port van V6.36. RSS-parser, bronnen en AndroidRadio zijn overgenomen. De interface is opnieuw gemaakt. De financiële ticker bevat voorlopig AEX, NIO, TTWO en S&P 500; het weer toont de huidige temperatuur. Nog niet geïntegreerd: QR, sociale media, vaknieuws, uitgebreid weerscherm, configureerbare mix, nachtmodus en overige geavanceerde instellingen. Geen gegarandeerde achtergrondradio. De APK is nog niet gebouwd of op een telefoon getest. De workflow is eveneens nog niet uitgevoerd.
