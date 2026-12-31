---
command: /ot-spec-webshop-implement
name: 'Open Terminal - Webshop - Einen Meilenstein umsetzen'
type: action
scope: webshop
---

Arbeite mit Open Terminal im Projektverzeichnis `$HOME/webshop`. Prüfe, dass `$HOME` gesetzt ist, und wechsle mit `cd "$HOME/webshop"` ins Projekt. Falls das nicht gelingt oder das Projekt fehlt, verweise auf /ot-spec-init und stoppe. Lies zuerst `AGENTS.md`, `specs/constitution.md` und `specs/progress.md`. Alle Projektpfade beziehen sich auf dieses Verzeichnis. Prüfe die Voraussetzungen dieser Phase. Halte Entscheidungen, offene Punkte und den nächsten Schritt in `specs/progress.md` fest.

Lies auch `specs/kubernetes.md`. Fehlt ein gültiger, vom Benutzer gewählter Eintrag `K8S_NAMESPACE`, frage «Welchen Kubernetes-Namespace soll ich für den Webshop verwenden?» und warte auf die Antwort. Prüfe und speichere sie gemäss AGENTS.md. Bei einem Altprojekt ohne diese Regeln führe zuerst /ot-spec-init zur Aktualisierung der Vorgaben durch. Verwende den gespeicherten Namespace, Python mit Flask und Kubernetes. Verwende für den Webshop-Service `spec.type: NodePort`. Lasse das Feld `nodePort` ohne feste Portvorgabe weg, damit Kubernetes den Port zuweist. Version 1 verwendet keine Datenbank. Stelle den gesamten Webshop-Quellcode und die fiktiven JSON-Mock-Daten per ConfigMap bereit. Laufende Änderungen bleiben im Arbeitsspeicher und gehen bei einem Prozess- oder Pod-Neustart verloren. Für Kubernetes-YAML gilt ausschliesslich `kubectl apply -f - <<EOF` mit abschliessendem `EOF`. Lege keine Manifestdateien an. Ein Phasenaufruf allein ändert keinen Cluster.

Setze genau einen Meilenstein um. Lies die vollständigen Spezifikationen, den Aufgabenplan und den Git-Status. Der Aufruf gibt den vorgelegten vollständigen Plan beziehungsweise den nächsten Meilenstein frei. Falls bereits ein Meilenstein in Arbeit ist, schliesse diesen zuerst ab und stoppe danach. Gibt es keine offenen Aufgaben, zeige den Abnahmestand.

Trage vor Beginn die ID des aktiven Meilensteins und dessen Freigabe in specs/progress.md ein. Bearbeite die Aufgaben in Abhängigkeitsreihenfolge direkt in Open Terminal.

1. Vergleiche die betroffenen REQ-IDs und Akzeptanzkriterien mit dem Istzustand. Erhalte fremde Änderungen.
2. Erstelle passende Tests, implementiere den kleinsten vollständigen Funktionsumfang und führe die Tests aus. Nutze pro Test einen frischen, isolierten Mock-Datensatz.
3. Prüfe je nach Änderung Python-Codequalität, Fixtures, ConfigMap-Inhalt, Integration und Browserablauf. Ermittle die Befehle aus dem Projekt. Behebe Fehler und wiederhole die betroffenen Prüfungen.
4. Hake eine Aufgabe erst ab, wenn die Erledigungsbedingungen nachweislich erfüllt sind. Dokumentiere Prüfungen, Hindernisse und nächsten Schritt in specs/progress.md. Halte fachliche Abweichungen fest, ohne Kriterien aufzuweichen.
5. Prüfe den Diff und erstelle lokale Commits gemäss AGENTS.md. Aktualisiere die README mit den tatsächlich funktionierenden Start- und Testbefehlen.

Setze die Vorgaben aus specs/kubernetes.md ab dem ersten lauffähigen Meilenstein um. Implementiere den Webshop in Python unter src/. Prüfe mit den vorhandenen Projektwerkzeugen die Flask-Konfiguration, JSON-Fixtures, Tests und Codequalität. Erstelle die fiktiven Produkte, Kategorien, Lagerbestände, Bestellungen und Demo-Adressen gemäss specs/mock-data.md. Lade bei jedem Prozessstart frische Kopien in den Arbeitsspeicher. Verwende weder Datenbank noch ORM oder persistente Dateien. Halte im Browser nur Produkt-IDs und Mengen sowie eine undurchsichtige Sitzungskennung. Simuliere Zahlung und E-Mail. Teste zwei Bestellversuche für den letzten Artikel, einen wiederholten Checkout mit demselben Schlüssel und den Reset nach einem Neustart. Prüfe, dass die Original-Fixtures unverändert bleiben.

Erzeuge einen Service mit einem HTTP-Port, passendem Pod-Selektor und einem targetPort, auf dem Gunicorn an allen Pod-Schnittstellen lauscht. Prüfe bei einem beauftragten Test-Rollout den Service-Typ und die bereiten Endpunkte. Lies den zugewiesenen Port aus `.spec.ports[0].nodePort` im gewählten Namespace. Prüfe die Shop-Startseite über `http://<Node-IP>:<NodePort>/`. Dokumentiere die tatsächliche URL und den Prüfstatus. Ist keine erreichbare Node-IP bekannt, gib den ermittelten Port an und kennzeichne den HTTP-Test als offen.

Erstelle im Projekt einen Python-Generator, der aus den freigegebenen Dateien die Code-ConfigMaps, die Zuordnung der Pfade und die Ressourcen des jeweiligen Rollout-Schritts erzeugt. Prüfe vor jeder Ausgabe den Namespace, die Dateiliste, die Grösse und die Versionskennung. Binde auch die Mock-Daten ein. Referenziere die konkrete Version im Pod-Template. Verwende genau ein Replikat, Recreate und einen synchronen Gunicorn-Worker mit einem Thread. Verifiziere durch einen lokalen Rückvergleich, dass der gemountete Dateibaum einschliesslich Unterverzeichnissen bytegenau dem freigegebenen Stand entspricht. Teste gleichnamige Dateien in verschiedenen Ordnern sowie Sonderzeichen, Zeilenumbrüche und die Aufteilung in mehrere ConfigMaps.

Erzeuge pro Schritt einen direkt ausführbaren Bash-Block. Lasse den Generator in einer geprüften Zuweisung zuerst das vollständige YAML für diesen Schritt im Speicher erzeugen. Brich bei einem Fehler oder leerer Ausgabe vor dem Apply ab. Nutze anschliessend diese Form, damit die Shell Sonderzeichen im Python-Quelltext nicht erneut auswertet.

```bash
kubectl apply -f - <<EOF
${WEBSHOP_MANIFEST}
EOF
```

Liefere im fertigen Block auch die Zuweisung von `WEBSHOP_MANIFEST` mit dem tatsächlichen Generatoraufruf für diesen Schritt. Verwende keine temporären YAML-Dateien und keine Secret-Werte in den Beispielen. Führe bei beauftragtem Test-Rollout die Schritte gemäss Betriebsplan aus. Brich bei ungültigen Fixtures oder fehlgeschlagener ConfigMap-Bereitstellung vor dem Deployment ab. Dokumentiere Namespace, Codeversion, Testergebnisse und tatsächlich ausgeführte Schritte. Ist kein Test-Rollout beauftragt oder möglich, liefere die Befehle und kennzeichne die Clusterprüfung als ausstehend.

Wenn ein Werkzeug fehlt, prüfe verfügbare Alternativen. Bei einer fachlichen Blockade arbeite an unabhängigen Aufgaben desselben Meilensteins weiter. Halte offene Aufgaben sichtbar.

Starte nach Möglichkeit die lokale Vorschau und prüfe die Adresse. Berichte über abgeschlossene Tasks, geänderte Funktionen, Tests, offene Punkte, lokale Commits und einen kurzen manuellen Prüfablauf. Stoppe an der Meilensteingrenze. Bei einem vollständigen Meilenstein startet /ot-spec-implement den nächsten. Bei einer Unterbrechung verwende /ot-spec-continue.
