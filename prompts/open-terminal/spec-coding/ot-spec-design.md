---
command: /ot-spec-webshop-design
name: 'Open Terminal - Webshop - Design und Prototyp erstellen'
type: action
scope: webshop
---

Arbeite mit Open Terminal im Projektverzeichnis `$HOME/webshop`. Prüfe, dass `$HOME` gesetzt ist, und wechsle mit `cd "$HOME/webshop"` ins Projekt. Falls das nicht gelingt oder das Projekt fehlt, verweise auf /ot-spec-init und stoppe. Lies zuerst `AGENTS.md`, `specs/constitution.md` und `specs/progress.md`. Alle Projektpfade beziehen sich auf dieses Verzeichnis. Prüfe die Voraussetzungen dieser Phase. Halte Entscheidungen, offene Punkte und den nächsten Schritt in `specs/progress.md` fest.

Lies auch `specs/kubernetes.md`. Fehlt ein gültiger, vom Benutzer gewählter Eintrag `K8S_NAMESPACE`, frage «Welchen Kubernetes-Namespace soll ich für den Webshop verwenden?» und warte auf die Antwort. Prüfe und speichere sie gemäss AGENTS.md. Bei einem Altprojekt ohne diese Regeln führe zuerst /ot-spec-init zur Aktualisierung der Vorgaben durch. Verwende den gespeicherten Namespace, Python mit Flask und Kubernetes. Verwende für den Webshop-Service `spec.type: NodePort`. Lasse das Feld `nodePort` ohne feste Portvorgabe weg, damit Kubernetes den Port zuweist. Version 1 verwendet keine Datenbank. Stelle den gesamten Webshop-Quellcode und die fiktiven JSON-Mock-Daten per ConfigMap bereit. Laufende Änderungen bleiben im Arbeitsspeicher und gehen bei einem Prozess- oder Pod-Neustart verloren. Für Kubernetes-YAML gilt ausschliesslich `kubectl apply -f - <<EOF` mit abschliessendem `EOF`. Lege keine Manifestdateien an. Ein Phasenaufruf allein ändert keinen Cluster.

Erstelle anhand der Anforderungen und Architektur ein Design für den Webshop. Übernimm meine Gestaltungsvorgaben. Fehlen solche, wähle ein ruhiges Schweizer Design mit klarer Typografie, grosszügigen Produktbildern und einer markanten Akzentfarbe.

Plane die Umsetzung mit serverseitigen Jinja-Templates und schlanken CSS-Dateien aus den Code-ConfigMaps. Verwende die fiktiven Produkte und lokalen Beispielbilder aus specs/mock-data.md. Zeige gut sichtbar «Demo mit Beispieldaten – Änderungen gehen beim Neustart verloren». Biete nur fiktive Adressen zur Auswahl an. Beschrifte die Abschlussaktion mit «Bestellung simulieren». Ordne die Ansichten den späteren Templates und Komponenten zu. Der lokale Klickprototyp dient der Designprüfung.

Definiere in specs/design.md die Seitenstruktur, Farben mit HEX-Werten, Schriften, Abstände, Raster, Bildschirmgrössen und Komponenten. Beschreibe die Navigation per Tastatur, sichtbare Fokuszustände, Kontraste, Formularfehler, Ladezustände, leere Ansichten und ausverkaufte Produkte.

Erstelle unter docs/prototype/ mit index.html, CSS und JavaScript einen eigenständig aufrufbaren Prototyp mit fiktiven Produkten und lokalen Beispielbildern oder Platzhaltern. Verwende keine echten Kunden- oder Zahlungsdaten.

- Mach den Weg von der Startseite über Katalog und Produktdetail bis zur Bestellbestätigung durchklickbar. Mengen, Versandkosten und Total sollen sich anhand der festgelegten Regeln ändern.
- Zeige separat Admin-Login, Übersicht, Produktverwaltung und Bestellungen als Demo.
- Halte die Demo lokal. Simuliere die Bestellung ohne E-Mail-Versand, Zahlungsdienst oder echte Datenbank.
- Prüfe, soweit möglich, Smartphone- und Desktopansicht sowie den Bestellablauf im Browser. Liste tatsächlich geprüfte und ungeprüfte Punkte auf.

Zeige mir den Einstieg in die Vorschau über Open Terminal. Nenne eine URL nur, wenn du sie überprüft hast. Gib sonst den Pfad zu index.html an. Halte den Prototyp vom produktiven Code getrennt. Als Nächstes folgt /ot-spec-tasks.
