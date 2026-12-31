---
command: /ot-spec-webshop-tasks
name: 'Open Terminal - Webshop - Arbeitspakete erstellen'
type: action
scope: webshop
---

Arbeite mit Open Terminal im Projektverzeichnis `$HOME/webshop`. Prüfe, dass `$HOME` gesetzt ist, und wechsle mit `cd "$HOME/webshop"` ins Projekt. Falls das nicht gelingt oder das Projekt fehlt, verweise auf /ot-spec-init und stoppe. Lies zuerst `AGENTS.md`, `specs/constitution.md` und `specs/progress.md`. Alle Projektpfade beziehen sich auf dieses Verzeichnis. Prüfe die Voraussetzungen dieser Phase. Halte Entscheidungen, offene Punkte und den nächsten Schritt in `specs/progress.md` fest.

Lies auch `specs/kubernetes.md`. Fehlt ein gültiger, vom Benutzer gewählter Eintrag `K8S_NAMESPACE`, frage «Welchen Kubernetes-Namespace soll ich für den Webshop verwenden?» und warte auf die Antwort. Prüfe und speichere sie gemäss AGENTS.md. Bei einem Altprojekt ohne diese Regeln führe zuerst /ot-spec-init zur Aktualisierung der Vorgaben durch. Verwende den gespeicherten Namespace, Python mit Flask und Kubernetes. Verwende für den Webshop-Service `spec.type: NodePort`. Lasse das Feld `nodePort` ohne feste Portvorgabe weg, damit Kubernetes den Port zuweist. Version 1 verwendet keine Datenbank. Stelle den gesamten Webshop-Quellcode und die fiktiven JSON-Mock-Daten per ConfigMap bereit. Laufende Änderungen bleiben im Arbeitsspeicher und gehen bei einem Prozess- oder Pod-Neustart verloren. Für Kubernetes-YAML gilt ausschliesslich `kubectl apply -f - <<EOF` mit abschliessendem `EOF`. Lege keine Manifestdateien an. Ein Phasenaufruf allein ändert keinen Cluster.

Erstelle aus den vollständigen Specs und dem akzeptierten Prototyp einen umsetzbaren Plan in specs/tasks.md. Übernimm bestehende IDs und erledigte Aufgaben. Ordne den ersten Lieferumfang in kleine, in sich prüfbare Meilensteine. Verschiebe optionale Erweiterungen in einen separaten Abschnitt.

Verwende folgende Reihenfolge, soweit die Abhängigkeiten es erlauben.

1. Python-Grundgerüst, Laufzeitimage, JSON-Fixtures, In-Memory-Zustand und erste Kubernetes-Bereitstellung als ausführbare Befehle mit Code-ConfigMap, Deployment, Probes und NodePort-Service
2. Designsystem, Navigation, Katalog, Suche und Produktdetails
3. Warenkorb und Preisberechnung
4. Simulierter Checkout, flüchtige Lagerbestände und Bestellungen sowie lokale Mailvorschau
5. Geschützte Administration, Produktpflege und Bestellverwaltung
6. Durchgängige Tests, Kubernetes-Rollout, Reset der Mock-Daten, Rollback, Dokumentation und Abnahme

Plane eigene Tasks für die Namespace-Prüfung, den HTTP-Aufruf des Shops über Node-IP und zugewiesenen NodePort, den Python-Generator, die Grössenprüfung und Pfadzuordnung der ConfigMaps, die Validierung der JSON-Fixtures und die Secret-Referenzen für den Demo-Zugang. Prüfe jede Codeänderung gegen die erzeugten ConfigMaps. Plane einen Test für das Versionsupdate ohne Image-Neubau, ungültige Fixtures, den Reset nach Prozess- oder Pod-Neustart und ein Rollback. Trenne lokale Abnahmekriterien von Prüfungen im Zielcluster.

Plane keine Datenbank, auch nicht für Tests oder Sitzungen. Prüfe, dass ein Neustart die Ausgangsdaten unverändert lädt, während der Warenkorb im Browser neu validiert wird.

Plane Berechtigungen, Validierung und Tests direkt bei den jeweiligen Funktionen ein. Vergib stabile IDs wie M01 und TASK-001. Verwende pro Aufgabe eine echte Markdown-Checkbox nach dem Muster `- [ ] TASK-001 – Projekt lokal starten`. Ergänze Ziel, REQ-IDs, Abhängigkeiten, Komponenten, Akzeptanzkriterien, konkrete Prüfungen und Erledigungsbedingungen.

Prüfe, ob jede MUSS-Anforderung mindestens einer Aufgabe und einer Prüfung zugeordnet ist. Erstelle eine Tabelle mit REQ-ID, Task-ID und Testfall. Suche nach Widersprüchen und zyklischen Abhängigkeiten. Bereinige planerische Lücken und benenne fachlich offene Punkte.

Zeige Umfang und überprüfbares Ergebnis jedes Meilensteins. Beginne noch nicht mit der Umsetzung. Der Aufruf von /ot-spec-implement startet den ersten Meilenstein.
