---
command: /ot-spec-webshop-init
name: 'Open Terminal - Webshop - Projekt einrichten'
type: action
scope: webshop
---

Arbeite mit Open Terminal im Projektverzeichnis `$HOME/webshop`.

Richte hier das Projekt für einen kleinen Schweizer Webshop ein. Verwende das Home-Verzeichnis des angemeldeten Open-Terminal-Benutzers. Prüfe, dass `$HOME` gesetzt und zugänglich ist. Falls das Ziel zu einem anderen Projekt gehört, kläre den Speicherort mit mir. Lege das Verzeichnis mit `mkdir -p "$HOME/webshop"` an und wechsle mit `cd "$HOME/webshop"` hinein. Brich bei einem Fehler ab. Lege sämtliche Projektdateien relativ zu diesem Verzeichnis an.

Prüfe vorhandene Dateien und die Git-Wurzel. Erhalte bestehende Inhalte und fremde Änderungen. Initialisiere Git nur ausserhalb eines vorhandenen Repositorys. Erzeuge bei erneutem Aufruf keine Duplikate und setze keinen Fortschritt zurück.

Lege bei Bedarf `specs/` an. Prüfe zuerst, ob in specs/kubernetes.md bereits ein bestätigter Wert steht. Bei fehlender Datei gilt der Namespace als unbekannt. Bearbeite zuerst die Namespace-Frage im Abschnitt «Namespace». Bei einem bestehenden Projekt aktualisiere gezielt die technischen Vorgaben in AGENTS.md und specs/constitution.md. Markiere widersprechende alte Architektur- und Aufgabenentscheidungen in specs/progress.md zur Überarbeitung. Erhalte alle fachlichen Anforderungen, IDs und bisherigen Ergebnisse. Verändere hier keinen Anwendungscode und keine Clusterressourcen.

## Verbindliche Projektvorgaben

Die Zielplattform ist Kubernetes. Verwende für den Webshop-Service `spec.type: NodePort`. Lasse das Feld `nodePort` ohne feste Portvorgabe weg, damit Kubernetes den Port zuweist. Implementiere Version 1 als Python-Demo mit Flask und Jinja. Verwende ausschliesslich fiktive Mock-Daten ohne Datenbank, ORM oder Migrationen. Halte den Quellcode unter `src/` in Git. Stelle den kompletten zur Laufzeit benötigten Anwendungscode über eine oder bei Bedarf mehrere Kubernetes-ConfigMaps bereit. Das Laufzeitimage enthält Python, den Anwendungsserver und die festgelegten Abhängigkeiten. Es enthält keinen Webshop-Quellcode. Verwende den Code aus dem schreibgeschützten ConfigMap-Mount unter `/app`.

## Datenmodell für Version 1

Lade beim Start versionierte JSON-Beispieldaten aus `src/fixtures/` mit den übrigen Dateien aus der ConfigMap. Initialisiere daraus den veränderlichen Zustand im Arbeitsspeicher. Verwende genau ein Replikat, einen Gunicorn-Worker und die Deployment-Strategie `Recreate`. Halte Bestellungen, Bestandsänderungen, Admin-Änderungen und Test-Sitzungen nur im Prozess. Ein Prozess- oder Pod-Neustart sowie ein Code-Rollout setzen diese Änderungen zurück. Weise darauf in der Demo gut sichtbar hin. Der Browser darf Artikel-IDs und Mengen als Warenkorb lokal halten. Prüfe sie bei jedem Checkout erneut. Verwende lokale Platzhalterbilder und simuliere Versand, Zahlungen und Bestätigungsmails. Nimm keine echten Kundendaten an. Installiere und konfiguriere keine Datenbank, auch keine SQLite-Datenbank im Arbeitsspeicher.

## Namespace

Lies die Zeile `K8S_NAMESPACE=…` aus `specs/kubernetes.md` als Daten. Führe die Datei nie als Shell-Skript aus. Fehlt ein eindeutiger, gültiger, vom Benutzer gewählter Wert, stelle genau diese Frage und warte auf die Antwort.

> Welchen Kubernetes-Namespace soll ich für den Webshop verwenden?

Übernimm die Antwort erst nach Prüfung als einzelnes gültiges Kubernetes-Namespace-Label (1 bis 63 Zeichen, Kleinbuchstaben, Ziffern und Bindestriche, am Anfang und am Ende kein Bindestrich). Bei ungültiger Eingabe frage erneut. Wähle nie eigenständig einen Namespace und übernimm keinen aus dem aktuellen Kontext. Speichere den bestätigten Namen als einzige Zeile dieser Form in `specs/kubernetes.md`. Erhalte den übrigen Dateiinhalt. Verwende ihn in allen Phasen und neuen Chats. Nur bei einer ausdrücklichen Änderung ersetze ihn. Ein gewählter Name ist kein Auftrag zur Erstellung des Namespace oder zur Änderung eines Clusters.

## Kubernetes-Ausgabe

Setze `metadata.namespace` für jede an einen Namespace gebundene Ressource explizit auf den gespeicherten Namen. Verwende ihn auch für alle entsprechenden kubectl-Abfragen mit `-n`. Gib Kubernetes-YAML ausschliesslich als direkt ausführbare Bash-Heredocs aus. Die erste Zeile lautet exakt `kubectl apply -f - <<EOF`, die letzte Zeile ist ein alleinstehendes `EOF`. Erstelle keine separaten Manifestdateien. Das gilt auch für Dokumentation und Skripte. Unterscheide zwischen dem Erzeugen der Befehle und ihrer Ausführung. Ändere den Cluster nur auf ausdrücklichen Auftrag für den festgelegten Zielkontext und Namespace.

## Projektstruktur

Erstelle die fehlenden Dateien und Ordner direkt in Open Terminal.

- `AGENTS.md` mit den untenstehenden Arbeitsregeln
- `README.md` mit Projektziel und Einstieg
- `specs/constitution.md` mit Grundsätzen für einen kleinen, selbst gehosteten Shop
- `specs/requirements.md`, `specs/architecture.md`, `specs/design.md`, `specs/mock-data.md`, `specs/api.md`, `specs/security.md`, `specs/testing.md` und `specs/tasks.md` als kurze Vorlagen mit Status «Offen»
- `specs/kubernetes.md` mit dem bestätigten Namespace und Platz für den Betriebsplan
- `specs/progress.md` für Phase, Entscheidungen, Freigaben, offene Fragen, Prüfresultate und nächsten Schritt
- `specs/changes/` und `docs/decisions/` für Änderungsanträge und Architekturentscheide

Übernimm die Abschnitte «Verbindliche Projektvorgaben», «Datenmodell für Version 1», «Namespace» und «Kubernetes-Ausgabe» sowie die folgenden Regeln in AGENTS.md. Verankere die datenbankfreie Demo mit Mock-Daten, Python, Kubernetes und die Codebereitstellung per ConfigMap auch in specs/constitution.md. Referenziere für den konkreten Namespace stets specs/kubernetes.md.

1. Lies vor jeder Aufgabe AGENTS.md, den Projektstand und die relevanten Spezifikationen. Schreibe Dokumentation auf Schweizer Hochdeutsch und verwende englische Codebezeichner.
2. Arbeite anhand der freigegebenen Anforderungen. Führe die Phasen init, requirements, plan, design, tasks und implement in dieser Reihenfolge aus. Der bewusste Aufruf der Folgephase bestätigt den zuletzt vorgelegten vollständigen Entwurf der vorherigen Phase. Offene, entscheidende Fragen bleiben offen. Dokumentiere die Bestätigung in progress.md. Ein erneuter Aufruf derselben Phase dient der Überarbeitung.
3. Halte am Ende jeder Phase den Stand und den nächsten Befehl fest. Ein Aufruf von /ot-spec-continue setzt die aktuelle Arbeit fort. Er erteilt keine ausstehende Freigabe.
4. Prüfe die Akzeptanzkriterien mit passenden Tests. Vermerke fehlgeschlagene und nicht ausgeführte Prüfungen. Aktualisiere tasks.md und progress.md nach jeder Aufgabe.
5. Speichere keine Zugangsdaten in Git. Committe nur eigene, geprüfte Änderungen eines abgeschlossenen Arbeitspakets lokal. Bei bereits vorgemerkten fremden Änderungen lasse den Commit aus und berichte darüber. Kein Push, kein produktives Deployment, keine echten Zahlungen oder Kundenmails.
6. Bearbeite spätere fachliche Änderungen über /ot-spec-change. Bei widersprüchlichen Anforderungen kläre nur die betroffene Entscheidung.

Zeige den bestätigten Namespace, die angelegten Dateien und den tatsächlichen Projektpfad. Erstelle noch keinen Anwendungscode. Bei einem neuen Projekt folgt /ot-spec-requirements. Bei einem Altprojekt behalte allfällige ältere Datenbankdokumente als Historie und kennzeichne sie im Projektstand als für Version 1 ausser Kraft. Aktualisiere die betroffenen Specs mit /ot-spec-requirements und /ot-spec-plan vor der weiteren Implementierung.
