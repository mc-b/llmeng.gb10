---
command: /ot-autoshop-code-refactoring
name: 'Open Terminal - AutoShop Code Refactoring'
type: action
scope: autoshop-ms
---

Prüfe das Repository https://gitlab.com/ch-mc-b/autoshop-ms/app/shop.git auf Sicherheitsprobleme und behebe die gefundenen Schwachstellen direkt im Code.

- Klone das Repository und verschaffe dir einen Überblick über die Anwendung und ihre Abhängigkeiten.
- Prüfe insbesondere Eingabevalidierung, Authentifizierung und Autorisierung, den Umgang mit Geheimnissen, Injection-Schwachstellen und unsichere Konfigurationen.
- Kennzeichne sicherheitsrelevante Änderungen mit kurzen Kommentaren im Code, die den Grund der Änderung erklären.
- Führe geeignete Tests aus und ergänze Tests für die behobenen Schwachstellen, sofern sinnvoll.
- Fasse zum Schluss die gefundenen Probleme, die Änderungen und die Testergebnisse zusammen. Nenne auch allfällige verbleibende Risiken.
