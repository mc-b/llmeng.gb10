---
command: /ot-spec-webshop-plan
name: 'Open Terminal - Webshop - Architektur und Tests planen'
type: action
scope: webshop
---

Arbeite mit Open Terminal im Projektverzeichnis `$HOME/webshop`. Prüfe, dass `$HOME` gesetzt ist, und wechsle mit `cd "$HOME/webshop"` ins Projekt. Falls das nicht gelingt oder das Projekt fehlt, verweise auf /ot-spec-init und stoppe. Lies zuerst `AGENTS.md`, `specs/constitution.md` und `specs/progress.md`. Alle Projektpfade beziehen sich auf dieses Verzeichnis. Prüfe die Voraussetzungen dieser Phase. Halte Entscheidungen, offene Punkte und den nächsten Schritt in `specs/progress.md` fest.

Lies auch `specs/kubernetes.md`. Fehlt ein gültiger, vom Benutzer gewählter Eintrag `K8S_NAMESPACE`, frage «Welchen Kubernetes-Namespace soll ich für den Webshop verwenden?» und warte auf die Antwort. Prüfe und speichere sie gemäss AGENTS.md. Bei einem Altprojekt ohne diese Regeln führe zuerst /ot-spec-init zur Aktualisierung der Vorgaben durch. Verwende den gespeicherten Namespace, Python mit Flask und Kubernetes. Verwende für den Webshop-Service `spec.type: NodePort`. Lasse das Feld `nodePort` ohne feste Portvorgabe weg, damit Kubernetes den Port zuweist. Version 1 verwendet keine Datenbank. Stelle den gesamten Webshop-Quellcode und die fiktiven JSON-Mock-Daten per ConfigMap bereit. Laufende Änderungen bleiben im Arbeitsspeicher und gehen bei einem Prozess- oder Pod-Neustart verloren. Für Kubernetes-YAML gilt ausschliesslich `kubectl apply -f - <<EOF` mit abschliessendem `EOF`. Lege keine Manifestdateien an. Ein Phasenaufruf allein ändert keinen Cluster.

Erstelle auf Basis von specs/requirements.md eine umsetzbare technische Planung. Prüfe die verfügbare Laufzeitumgebung, bestehende Projektvorgaben und die Kompatibilität der vorgesehenen Versionen. Weise auf nicht überprüfbare Annahmen hin.

Entwirf einen kleinen Python-Monolithen mit Flask, Jinja, Gunicorn, pytest, Ruff und bei Bedarf Playwright für Python. Version 1 läuft ausschliesslich mit Mock-Daten. Trenne Zugriff auf die Testdaten und Geschäftslogik über eine einfache Python-Schnittstelle. Plane keine Datenbankdienste, ORM-Pakete, Migrationen, persistenten Volumes oder externen Maildienste ein.

Ergänze specs/kubernetes.md unter Beibehaltung des gewählten Namespace um den Betriebsplan.

- Lege Python-Module, Templates, CSS, kleine SVG-Beispielbilder und JSON-Fixtures unter src/ ab. Das Laufzeitimage enthält die festgelegten Abhängigkeiten und den Anwendungsserver. Kein Nachladen beim Pod-Start.
- Plane einen Python-Generator für unveränderliche Code-ConfigMaps mit Versionskennung aus relativen Pfaden und Dateiinhalten. Verwende eindeutige, flache Schlüssel. Bilde mit `items[].key` und `items[].path` den originalen Verzeichnisbaum in einem schreibgeschützten Volume unter /app ab. Fasse bei Bedarf mehrere ConfigMaps in einem projected Volume zusammen. Prüfe das Datenvolumen pro ConfigMap gegen 1 MiB, teile frühzeitig nach Dateien auf und melde übergrosse Einzeldateien. Schliesse Secrets, .env, Caches, virtuelle Umgebungen und Uploads aus.
- Verwende ein Deployment mit einem Replikat, Strategie Recreate und einem synchronen Gunicorn-Worker mit einem Thread, damit alle Anfragen denselben flüchtigen Zustand nutzen. Verwende /app als Arbeitsverzeichnis und `PYTHONDONTWRITEBYTECODE=1`. Prüfe die JSON-Dateien beim Start. Bei ungültigen Fixtures darf die Anwendung nicht bereit werden.
- Plane einen Service vom Typ NodePort mit einem HTTP-Port, Probes, Ressourcen, Betrieb ohne Root-Rechte und Secret-Referenzen für Admin-Zugang und Sitzungsschlüssel. Speichere keine Zugangsdaten in Fixtures oder ConfigMaps. Verwende für Testläufe fiktive Werte. Stimme den Service-Selektor auf die Pod-Labels und targetPort auf den Gunicorn-Listener ab. Dokumentiere den Zugriff über `http://<Node-IP>:<NodePort>/` mit einer vom Client erreichbaren Node-IP und dem tatsächlich zugewiesenen Port.
- Prüfe vor einem beauftragten Test-Rollout Kontext, Namespace, Berechtigungen und Secret-Referenzen. Stelle zuerst die ConfigMaps bereit und aktualisiere dann deren Referenzen im Pod-Template. Prüfe Rollout, geladene Version und Demo-Ablauf. Beschreibe die kurze Unterbrechung und das Zurücksetzen der Demo. Behalte die vorherige Codeversion samt Fixtures für Rollbacks. Ein Rollback stellt keine flüchtigen Änderungen wieder her.
- Trenne lokale Prüfungen und Tests im Cluster. Die Planung selbst führt keine Clusteränderung aus.

Bearbeite die folgenden Dateien direkt im Projekt.

- specs/architecture.md mit Komponenten, Verzeichnisstruktur, Datenfluss vom Warenkorb zur Bestellung, Mermaid-Diagramm, Konfiguration, Betrieb, Sicherung und Wiederherstellung
- specs/mock-data.md mit den JSON-Strukturen, fiktiven Beispielen, stabilen IDs, Beziehungen, Gültigkeitsregeln und dem Lebenszyklus des Demo-Zustands
- specs/api.md mit Schnittstellen, Eingaben, Antworten, Fehlern, Rollen und Verhalten bei wiederholten Anfragen
- specs/security.md mit Authentifizierung, serverseitigen Zugriffsprüfungen, Sessions, Eingabevalidierung, Datei-Uploads, Schutz von Kundendaten und Secrets
- specs/testing.md mit Zuordnung von REQ-IDs zu Unit-, Integrations- und Browser-Tests, Testdaten und isolierter Testumgebung

Berechne CHF-Beträge in ganzen Rappen oder mit exakten Dezimalwerten. Plane die serverseitige Neuberechnung der Bestellsumme, die atomare Bestandsprüfung und das Verhindern doppelter Bestellungen. Simuliere die Bestätigungsmail durch eine Vorschau. Plane Tests mit einem frischen Datensatz je Testfall für Bestellwiederholungen, Bestand eins, unzulässige Mengen, getrennte Sitzungen und den Reset nach einem Neustart.

Dokumentiere wesentliche Entscheidungen unter docs/decisions/. Zeige mir die Architektur, offene Entscheidungen und mögliche Vereinfachungen. Installiere noch keine Projektabhängigkeiten und schreibe keinen Anwendungscode. Als Nächstes folgt /ot-spec-design.
