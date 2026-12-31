---
command: /ot-spec-webshop-requirements
name: 'Open Terminal - Webshop - Anforderungen definieren'
type: action
scope: webshop
---

Arbeite mit Open Terminal im Projektverzeichnis `$HOME/webshop`. Prüfe, dass `$HOME` gesetzt ist, und wechsle mit `cd "$HOME/webshop"` ins Projekt. Falls das nicht gelingt oder das Projekt fehlt, verweise auf /ot-spec-init und stoppe. Lies zuerst `AGENTS.md`, `specs/constitution.md` und `specs/progress.md`. Alle Projektpfade beziehen sich auf dieses Verzeichnis. Prüfe die Voraussetzungen dieser Phase. Halte Entscheidungen, offene Punkte und den nächsten Schritt in `specs/progress.md` fest.

Lies auch `specs/kubernetes.md`. Fehlt ein gültiger, vom Benutzer gewählter Eintrag `K8S_NAMESPACE`, frage «Welchen Kubernetes-Namespace soll ich für den Webshop verwenden?» und warte auf die Antwort. Prüfe und speichere sie gemäss AGENTS.md. Bei einem Altprojekt ohne diese Regeln führe zuerst /ot-spec-init zur Aktualisierung der Vorgaben durch. Verwende den gespeicherten Namespace, Python mit Flask und Kubernetes. Verwende für den Webshop-Service `spec.type: NodePort`. Lasse das Feld `nodePort` ohne feste Portvorgabe weg, damit Kubernetes den Port zuweist. Version 1 verwendet keine Datenbank. Stelle den gesamten Webshop-Quellcode und die fiktiven JSON-Mock-Daten per ConfigMap bereit. Laufende Änderungen bleiben im Arbeitsspeicher und gehen bei einem Prozess- oder Pod-Neustart verloren. Für Kubernetes-YAML gilt ausschliesslich `kubectl apply -f - <<EOF` mit abschliessendem `EOF`. Lege keine Manifestdateien an. Ein Phasenaufruf allein ändert keinen Cluster.

Erarbeite mit mir die fachlichen Anforderungen. Nutze bereits beantwortete Fragen und Angaben aus dem Chat. Frage nur nach offenen Entscheidungen, die für die erste lauffähige Version wichtig sind. Bündle höchstens acht Fragen in einer Nachricht und gib jeweils einen konkreten Vorschlag. Ich kann mit «Vorschläge übernehmen» antworten.

Erfasse als verbindliche MUSS-Anforderungen mit eigenen REQ-IDs die datenbankfreie Python-Demo mit JSON-Mock-Daten, Kubernetes als Zielplattform, den explizit gewählten Namespace, den Zugriff über eine erreichbare Node-IP und den zugewiesenen NodePort sowie die Bereitstellung des Quellcodes per ConfigMap. Beschreibe prüfbare Fälle für fehlende Namespace-Angaben, Start aus dem gemounteten Code, Codewechsel ohne Neubau des Laufzeitimages bei unveränderten Abhängigkeiten und das Zurücksetzen der Demo auf die Ausgangsdaten nach einem Pod-Ersatz.

Verwende diese Ausgangslage, soweit ich nichts anderes vorgebe.

- Kleine Auswahl physischer Produkte, Deutsch (Schweiz), CHF, Versand innerhalb der Schweiz, eigener Betrieb
- Startseite, Kategorien, Produktbilder und Detailseiten, Suche, Filter, Sortierung und Lieferbarkeit
- Im Browser gespeicherter Warenkorb ohne Personendaten mit Mengenänderung, Entfernen, Zwischensumme, Versand und Total
- Simulierte Gastbestellung mit vorgegebenen fiktiven Adressen, Vorauskasse als Demo, Bestellübersicht und lokaler Bestätigungsvorschau
- Geschützte Administration für Produkte, Bilder, Kategorien, Bestand, Bestellungen, Bestellstatus und eine kompakte Übersicht
- TWINT und Karten als mögliche spätere Erweiterungen

Verwende für die Demo einen festen fiktiven Datensatz mit mehreren Kategorien, mindestens einem ausverkauften Artikel, einem Artikel mit Bestand eins und Beispielbestellungen. Bearbeitungen gelten nur bis zum nächsten Prozessstart. Verlange keine Datenbankparameter, echten Adressen oder externen Zahlungs- und Maildienste. Halte fest, dass die Admin-Ansicht geschützt ist und Bildänderungen aus lokalen Beispielbildern wählen.

Kläre insbesondere Sortiment und Varianten, Versandregeln, Preisangaben, Umgang mit knappen Beständen, Zahlungsarten und gewünschtes Erscheinungsbild. Speichere offene Fragen und Vorschläge in specs/requirements.md, bevor du auf Antworten wartest.

Vervollständige nach der Antwort die Datei. Trenne MUSS, SOLL und KANN sowie die erste Version von späteren Erweiterungen. Beschreibe Ziele, Rollen, User Stories, Geschäftsregeln, Fehlerfälle und Anforderungen an Bedienbarkeit, Datenschutz und Betrieb. Vergib stabile REQ-IDs und formuliere pro MUSS-Anforderung prüfbare Akzeptanzkriterien in der Form «Gegeben – Wenn – Dann». Berücksichtige Preisänderungen im Warenkorb, den letzten verfügbaren Artikel und doppelte Bestellversuche.

Zeige den Umfang der ersten Version und die noch offenen Entscheide. Schreibe keinen Anwendungscode. Sobald der Entwurf vollständig ist, folgt /ot-spec-plan.
