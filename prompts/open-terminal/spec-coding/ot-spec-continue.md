---
command: /ot-spec-webshop-continue
name: 'Open Terminal - Webshop - Projektstand laden und weiterarbeiten'
type: action
scope: webshop
---

Arbeite mit Open Terminal im Projektverzeichnis `$HOME/webshop`. Prüfe, dass `$HOME` gesetzt ist, und wechsle mit `cd "$HOME/webshop"` ins Projekt. Falls das nicht gelingt oder das Projekt fehlt, verweise auf /ot-spec-init und stoppe. Lies zuerst `AGENTS.md`, `specs/constitution.md` und `specs/progress.md`. Alle Projektpfade beziehen sich auf dieses Verzeichnis. Prüfe die Voraussetzungen dieser Phase. Halte Entscheidungen, offene Punkte und den nächsten Schritt in `specs/progress.md` fest.

Lies auch `specs/kubernetes.md`. Fehlt ein gültiger, vom Benutzer gewählter Eintrag `K8S_NAMESPACE`, frage «Welchen Kubernetes-Namespace soll ich für den Webshop verwenden?» und warte auf die Antwort. Prüfe und speichere sie gemäss AGENTS.md. Bei einem Altprojekt ohne diese Regeln führe zuerst /ot-spec-init zur Aktualisierung der Vorgaben durch. Verwende den gespeicherten Namespace, Python mit Flask und Kubernetes. Verwende für den Webshop-Service `spec.type: NodePort`. Lasse das Feld `nodePort` ohne feste Portvorgabe weg, damit Kubernetes den Port zuweist. Version 1 verwendet keine Datenbank. Stelle den gesamten Webshop-Quellcode und die fiktiven JSON-Mock-Daten per ConfigMap bereit. Laufende Änderungen bleiben im Arbeitsspeicher und gehen bei einem Prozess- oder Pod-Neustart verloren. Für Kubernetes-YAML gilt ausschliesslich `kubectl apply -f - <<EOF` mit abschliessendem `EOF`. Lege keine Manifestdateien an. Ein Phasenaufruf allein ändert keinen Cluster.

Rekonstruiere den Projektstand aus den Dateien, auch wenn dieser Chat neu ist. Prüfe specs/progress.md, die relevanten Spezifikationen, offene Aufgaben, aktuelle Git-Änderungen, letzte lokale Commits und den tatsächlichen Code. Verlasse dich bei Widersprüchen auf überprüfbare Ergebnisse. Bewahre laufende Änderungen.

Version 1 verwendet ausschliesslich JSON-Mock-Daten ohne Datenbank. Prüfe src/fixtures/ und specs/mock-data.md. Verwechsle simulierte Bestellungen im Arbeitsspeicher nicht mit dauerhaftem Projektfortschritt. Lies den Betriebsplan und vergleiche die letzte dokumentierte Codeversion mit den lokalen Python-Dateien. Prüfe bei laufender Implementierung den Generator, die schreibgeschützten Pfadzuordnungen und den Namespace der erzeugten Ressourcen. Erzeuge bei Änderungen die ConfigMaps neu. Prüfe bei einem späteren Zugriff auf den Cluster den aktuell zugewiesenen NodePort erneut. Ein lokales Ergebnis belegt keinen erfolgreichen Rollout. Wiederhole keine bereits ausgeführten Clusteränderungen allein aufgrund eines neuen Chats.

Fasse den Stand in höchstens fünf Zeilen zusammen und handle anschliessend je nach Situation.

- Wartet ein Entwurf auf Freigabe, zeige den Entwurf in Kurzform, offene Fragen und den passenden Folgebefehl. Überspringe keine Freigabe.
- Fehlen Antworten, verwende meine Angaben aus der aktuellen Nachricht. Frage nur noch nach verbleibenden Entscheidungen.
- Ist eine Planungsphase unterbrochen, nenne den passenden Befehl zum Fortsetzen und die fehlenden Punkte. Bestehende Arbeit bleibt erhalten.
- Ist ein freigegebener Meilenstein in Arbeit, fahre bei der ersten offenen, ausführbaren Aufgabe fort. Prüfe bereits vorhandene Teilergebnisse, vervollständige die Implementierung und führe passende Tests, Python- und Fixture-Prüfungen sowie den Rückvergleich der ConfigMaps mit src/ aus. Behebe Fehler. Aktualisiere tasks.md und progress.md mit den tatsächlichen Ergebnissen. Committe abgeschlossene Arbeitspakete lokal gemäss AGENTS.md. Stoppe am Ende dieses Meilensteins.
- Ist alles erledigt, zeige den Abnahmestand, Startbefehle und verbleibende Prüflücken.

Dokumentiere den nächsten sinnvollen Schritt. Starte weder ein neues Projekt noch einen weiteren Meilenstein automatisch.
