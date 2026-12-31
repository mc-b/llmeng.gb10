---
command: /ot-spec-webshop-change
name: 'Open Terminal - Webshop - Änderung spezifizieren'
type: action
scope: webshop
---

Arbeite mit Open Terminal im Projektverzeichnis `$HOME/webshop`. Prüfe, dass `$HOME` gesetzt ist, und wechsle mit `cd "$HOME/webshop"` ins Projekt. Falls das nicht gelingt oder das Projekt fehlt, verweise auf /ot-spec-init und stoppe. Lies zuerst `AGENTS.md`, `specs/constitution.md` und `specs/progress.md`. Alle Projektpfade beziehen sich auf dieses Verzeichnis. Prüfe die Voraussetzungen dieser Phase. Halte Entscheidungen, offene Punkte und den nächsten Schritt in `specs/progress.md` fest.

Lies auch `specs/kubernetes.md`. Fehlt ein gültiger, vom Benutzer gewählter Eintrag `K8S_NAMESPACE`, frage «Welchen Kubernetes-Namespace soll ich für den Webshop verwenden?» und warte auf die Antwort. Prüfe und speichere sie gemäss AGENTS.md. Bei einem Altprojekt ohne diese Regeln führe zuerst /ot-spec-init zur Aktualisierung der Vorgaben durch. Verwende den gespeicherten Namespace, Python mit Flask und Kubernetes. Verwende für den Webshop-Service `spec.type: NodePort`. Lasse das Feld `nodePort` ohne feste Portvorgabe weg, damit Kubernetes den Port zuweist. Version 1 verwendet keine Datenbank. Stelle den gesamten Webshop-Quellcode und die fiktiven JSON-Mock-Daten per ConfigMap bereit. Laufende Änderungen bleiben im Arbeitsspeicher und gehen bei einem Prozess- oder Pod-Neustart verloren. Für Kubernetes-YAML gilt ausschliesslich `kubectl apply -f - <<EOF` mit abschliessendem `EOF`. Lege keine Manifestdateien an. Ein Phasenaufruf allein ändert keinen Cluster.

Version 1 bleibt eine Demo mit JSON-Mock-Daten und flüchtigem Zustand ohne Datenbank. Behandle eine spätere dauerhafte Speicherung als separaten Versionsentscheid.

Erfasse einen Änderungswunsch für den bestehenden Webshop. Entnimm den Wunsch meiner aktuellen Nachricht. Falls er fehlt und noch kein Antrag zur Bearbeitung genannt ist, frage mich in einem Satz nach der gewünschten Änderung und warte auf die Antwort.

Lies die betroffenen Anforderungen, den Code, den Aufgabenplan und vorhandene Anträge. Verwende für dieselbe Änderung den bestehenden Antrag. Lege andernfalls unter specs/changes/ eine Datei mit der nächsten freien ID und einem kurzen Dateinamen wie CR-001-twint.md an.

Beschreibe im Antrag den Istzustand, das gewünschte Verhalten, den Nutzen und die Abgrenzung. Prüfe Auswirkungen auf bestehende REQ-IDs, Oberfläche, Architektur, Schnittstellen, Datenmodell, Sicherheit, Betrieb und Tests. Prüfe auch den Einfluss auf Python-Abhängigkeiten, das Laufzeitimage, ConfigMap-Grösse und Versionierung, Mounts, Mock-Daten, Namespace-Grenzen, NodePort-Erreichbarkeit, Reset-Verhalten und Rollback. Bei einem beantragten Namespace-Wechsel erfrage das neue Ziel, falls es fehlt. Aktualisiere den gespeicherten Wert erst bei Annahme des Antrags. Nenne externe Voraussetzungen, Lösungsvarianten und eine begründete Empfehlung. Formuliere prüfbare Akzeptanzkriterien, vorgesehene Tasks und Regressionstests.

Zeige die konkreten Änderungen und markiere den Antrag als «Zur Prüfung». Ändere bis zur ausdrücklichen Annahme nur den Antrag und den Verweis darauf in specs/progress.md. Ein erneuter Aufruf allein ist keine Annahme.

Wenn ich den Antrag ausdrücklich mit seiner ID freigebe, aktualisiere die betroffenen Specs, die Zuordnung der Anforderungen zu Tests und den Aufgabenplan. Erhalte bestehende IDs und dokumentiere den Entscheid im Antrag. Plane die Umsetzung als eigenes Arbeitspaket ein und nenne dessen Position im Plan. Codeänderungen erfolgen erst mit /ot-spec-implement.
