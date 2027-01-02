# Scrum-Backlog

**Produktziel:** Eine nachvollziehbare, wiederholbar betreibbare Plattform von der Wissensquelle bis zur belegten Antwort und zum optionalen Modelltraining bereitstellen.

**Priorisierung:** P0 = notwendige Grundlage oder Kernfunktion, P1 = Erweiterung für vollständigen Produktumfang, P2 = spezialisierter oder experimenteller Umfang. Abhängigkeiten sind Story-IDs. Die Stories sind für mehrere Inkremente vorgesehen; sie bilden keinen einzelnen Sprint. Alle Checkboxen sind offen. «Erledigt» bedeutet: alle Kriterien nachweislich erfüllt, relevante Tests ausgeführt, Ergebnisse dokumentiert und keine offenen Fehler mit Einfluss auf das Kriterium. GPU- und Live-Integrationstests dürfen nicht durch simulierte Ergebnisse als bestanden ausgewiesen werden.

## Inkrement 1 – Grundlagen und Quellen

**Sprintziel:** Eine isolierte Instanz kann ihre Quellen konfiguriert und nachvollziehbar synchronisieren.

### US-01 · Instanzkonfiguration · P0
- [ ] Als Betreiber möchte ich Namespace und gemeinsame Einstellungen zentral festlegen, damit alle Komponenten dieselbe Instanz verwenden.
- Abhängigkeiten: keine.
- Gegeben `root=/data` und Namespace `team-a`, wenn die Konfiguration geladen wird, dann sind Projekt und KB unter `/data/team-a/project` und `/data/team-a/kb` aufgelöst.
- Gegeben ein abweichender `POD_NAMESPACE` oder Projektpfad, wenn Python die Konfiguration lädt, dann wird mit einem verständlichen Fehler abgebrochen.
- Gegeben dieselbe Konfiguration, wenn Helm und Python Dienst- und Modellwerte auswerten, dann stimmen Collection, Vektornamen und URLs überein.

### US-02 · Instanzdienste · P0
- [ ] Als Betreiber möchte ich JupyterLab und Qdrant je Namespace bereitstellen, damit Daten und Arbeitsumgebung getrennt bleiben.
- Abhängigkeiten: US-01.
- Gegeben zwei Namespaces, wenn Charts gerendert werden, dann zeigen ihre HostPaths und Qdrant-Daten auf getrennte Instanzverzeichnisse.
- Gegeben die Standardwerte, wenn JupyterLab und Qdrant gerendert werden, dann sind Jupyter NodePort 30008 und Qdrant ClusterIP konfiguriert; ein CPU-Profil kann ohne GPU-Anforderung gerendert werden.
- Gegeben vorhandene generierte Zugangsdaten, wenn ein Upgrade ohne neue Werte erfolgt, dann bleiben diese erhalten.

### US-03 · Modelle betreiben · P0
- [ ] Als Betreiber möchte ich ein Modellprofil über vLLM bereitstellen, damit Clients einen OpenAI-kompatiblen Endpunkt nutzen.
- Abhängigkeiten: US-01.
- Gegeben ein gültiges Modellprofil, wenn das Chart gerendert wird, dann enthält das Deployment dessen Modell-ID und Optionen sowie den konfigurierten GPU- und Cache-Zugriff.
- Gegeben ein unterstütztes Profil, wenn `thinking` umgestellt wird, dann ändert sich der Server-Default; Notebook-Aufrufe behalten ihre separate Einstellung.
- Gegeben ein separat betriebenes Modell, wenn die Instanzdienste konfiguriert werden, dann nutzen sie die angegebene `/v1`-URL ohne zusätzliche Modellkopie pro Instanz.

### US-04 · Git und lokale Quellen · P0
- [ ] Als Knowledge Engineer möchte ich Repositories, Gruppen und lokale Quellen verwalten, damit mein Bestand nachvollziehbar synchronisiert wird.
- Abhängigkeiten: US-01.
- Gegeben zwei Repositories in einer Gruppe, wenn synchronisiert wird, dann liegen beide unter derselben logischen Kategorie mit getrennten Unterpfaden.
- Gegeben ein lokales Include und ein ausgeschlossenes Verzeichnis, wenn Quellen eingelesen werden, dann erscheint das Include am konfigurierten logischen Pfad und das Exclude nicht im Aufbereitungsbestand.
- Gegeben eine nicht erreichbare Quelle, wenn synchronisiert wird, dann erscheint der Fehler im Bericht und bestehende gültige Daten werden nicht als erfolgreicher neuer Stand ausgegeben.

### US-05 · Websites synchronisieren · P0
- [ ] Als Knowledge Engineer möchte ich Websites kontrolliert übernehmen, damit deren Inhalte mit Herkunft verfügbar sind.
- Abhängigkeiten: US-04.
- Gegeben Pfadfilter, Tiefe und Seitenbudget, wenn gecrawlt wird, dann werden nur zulässige Seiten und Dateitypen innerhalb dieser Grenzen übernommen und Herkunftsdaten gespeichert.
- Gegeben ein unveränderter Inhalt mit HTTP 304, wenn erneut synchronisiert wird, dann bleibt die lokale Datei erhalten; 404/410 löscht sie nicht automatisch.
- Gegeben ein zweites HTTP 429 oder `Retry-After` über 60 Sekunden, wenn der Crawler abruft, dann beendet er den Lauf sichtbar statt vorhandene Dateien zu überschreiben.

## Inkrement 2 – Aufbereitung und Index

**Sprintziel:** Ein gemischter Bestand wird nachvollziehbar aufbereitet und inkrementell durchsuchbar.

### US-06 · Dokumente extrahieren · P0
- [ ] Als Knowledge Engineer möchte ich Text und Office-/PDF-Dokumente in Chunks aufbereiten, damit Inhalte indexiert werden können.
- Abhängigkeiten: US-04, US-05.
- Gegeben ein Textdokument, wenn es mit Standardkonfiguration verarbeitet wird, dann entstehen nichtleere Parquet-Chunks mit Pfad, Kategorie, stabiler Dokumentidentität und ungefähr 3400 Zeichen sowie 320 Zeichen Überlappung.
- Gegeben eine unveränderte Datei und gleiche Verarbeitungseinstellungen, wenn erneut aufbereitet wird, dann wird das vorhandene Ergebnis wiederverwendet.
- Gegeben eine defekte Datei neben einer gültigen, wenn verarbeitet wird, dann wird der Fehler dokumentiert und der gültige Bestand bleibt prüfbar.

### US-07 · Strukturierte Inhalte · P0
- [ ] Als Entwicklerin möchte ich Code und Konfigurationen strukturiert erschliessen, damit Symbole und Ressourcen exakt auffindbar sind.
- Abhängigkeiten: US-06.
- Gegeben ein Python-Symbol mit Funktionsaufruf, wenn es extrahiert wird, dann enthalten Datensätze Symbol, Position und Aufrufbeziehung.
- Gegeben Kubernetes-YAML, Notebook-Zellen und ein XSD, wenn sie verarbeitet werden, dann sind entsprechende Ressourcentypen, Zellbezüge und Schemaelemente mit Herkunft abfragbar.
- Gegeben mehrere gleichnamige Symbole, wenn mit Pfad oder Kategorie gefiltert wird, dann wird der gewählte Bereich eingehalten.

### US-08 · Bilder und PDF-Seiten · P1
- [ ] Als Wissensnutzerin möchte ich Bilder und PDF-Seiten anhand ihres Inhalts finden, damit ich die Originale prüfen kann.
- Abhängigkeiten: US-06.
- Gegeben ein Bild mit Legende, wenn es verarbeitet wird, dann enthalten Datensätze Legende und Originalbezug sowie eine Vorschau.
- Gegeben aktivierte Vision und ein erreichbares Modell, wenn das Bild verarbeitet wird, dann ergänzt eine Beschreibung die verfügbaren Metadaten; ein Modellfehler ist sichtbar.
- Gegeben ein für PDF-Bilder aktiviertes Repository, wenn Seiten aufbereitet werden, dann sind Seitennummer und PDF-Ursprung im Ergebnis enthalten.

### US-09 · Fachspezifische Verarbeitung · P1
- [ ] Als Knowledge Engineer möchte ich spezialisierte Extraktionen ergänzen, damit branchenspezifische Daten recherchierbar werden.
- Abhängigkeiten: US-06.
- Gegeben ein konfiguriertes Fachskript, wenn es passende Dateien verarbeitet, dann entstehen `special`-Artefakte mit Bezug auf die Originaldatei.
- Gegeben Standard- und Spezialergebnisse derselben Datei, wenn indexiert wird, dann bleiben beide Artefaktgenerationen unterscheidbar.

### US-10 · Inkrementelle Indexierung · P0
- [ ] Als Knowledge Engineer möchte ich Parquet in Qdrant indexieren, damit Hybridrecherche möglich wird.
- Abhängigkeiten: US-06, US-07.
- Gegeben vorbereitete Chunks, wenn indexiert wird, dann enthält `kb_chunks` Payloads und die benannten Vektoren `dense` und `bm25`.
- Gegeben unveränderte Artefakte und Einstellungen, wenn erneut indexiert wird, dann werden sie nicht unnötig neu eingebettet.
- Gegeben eine geänderte Quelle und ein fehlgeschlagener Upsert, wenn der Lauf abbricht, dann darf die letzte gültige Generation nicht als erfolgreich ersetzt gelten.

### US-11 · Themenbereiche · P1
- [ ] Als Wissensnutzer möchte ich mehrere Quellen unter einem Thema zusammenfassen, damit ich sie gemeinsam durchsuchen kann.
- Abhängigkeiten: US-10.
- Gegeben das Thema `cloud` mit mehreren Quellenpräfixen, wenn Themen synchronisiert werden, dann erhalten nur passende Punkte die Themenzuordnung.
- Gegeben eine geänderte Themenkonfiguration, wenn der Abgleich erneut läuft, dann entsprechen Zuordnungen dem neuen Soll und andere Quelldaten bleiben erhalten.

### US-12 · Suche und Antworten · P0
- [ ] Als Wissensnutzerin möchte ich hybride Suche und belegte Antworten, damit ich Aussagen an Quellen kontrollieren kann.
- Abhängigkeiten: US-10.
- Gegeben indexierte Inhalte mit einem eindeutigen Fachbegriff, wenn hybrid gesucht wird, dann liefern Treffer Text und Quellenmetadaten; Kategorie- und Themenfilter begrenzen den Bestand.
- Gegeben eine Frage und ein erreichbares Modell, wenn eine Antwort angefordert wird, dann erhält das Modell gefundene Inhalte als Kontext und die Oberfläche zeigt Quellenlinks.
- Gegeben eine exakte Ressourcenanzahl, wenn eine Strukturabfrage ausgeführt wird, dann basiert das Ergebnis auf indexierten Strukturdaten und nicht auf einer blossen Modellschätzung.

## Inkrement 3 – Zugriff und Verwaltung

**Sprintziel:** Teams können sicher auf Wissen zugreifen und den Datenbestand kontrolliert verwalten.

### US-13 · Dateizugriff · P0
- [ ] Als Wissensnutzer möchte ich Originale und Bildvorschauen öffnen, damit ich Treffer überprüfen kann.
- Abhängigkeiten: US-12.
- Gegeben ein authentifizierter Benutzer mit KB-Leserecht, wenn er einen zulässigen indexierten Dateilink öffnet, dann erhält er die richtige Datei oder PDF-Seite.
- Gegeben fehlende Berechtigung, Pfad-Traversal oder ein Symlink ausserhalb des erlaubten Bereichs, wenn eine Datei angefordert wird, dann erfolgt keine Dateiausgabe.
- Gegeben eine private Dateiantwort, wenn sie ausgeliefert wird, dann sind Cache- und Content-Type-Schutzheader gesetzt.

### US-14 · Open WebUI und Bootstrap · P0
- [ ] Als Nutzerin möchte ich vorkonfigurierte Modellprofile und Wissenszugriff, damit ich direkt Fragen stellen kann.
- Abhängigkeiten: US-03, US-10, US-13.
- Gegeben erreichbare Dienste, wenn Bootstrap läuft, dann sind Modellverbindung, Embeddings, KB-Zugriff und Profile 01–04 eingerichtet.
- Gegeben ein zweiter Bootstrap-Lauf, wenn bereits konfigurierte Verbindungen und Machine-Berechtigungen existieren, dann werden diese nicht dupliziert und Machine-Berechtigungen bleiben erhalten.
- Gegeben ein nicht erreichbarer Pflichtdienst, wenn Bootstrap prüft, dann ist der Fehler sichtbar statt einen erfolgreichen Vollausbau zu behaupten.

### US-15 · KB-MCP · P1
- [ ] Als Entwickler möchte ich den Wissensbestand über MCP abfragen, damit Modelle strukturierte Werkzeuge nutzen können.
- Abhängigkeiten: US-10.
- Gegeben eine laufende KB-MCP-Verbindung, wenn `schema`, `find_sources`, `search`, `scroll` und `count` aufgerufen werden, dann liefern sie ihre jeweiligen Metadaten, Treffer oder Zählwerte.
- Gegeben Filter und ein Limit, wenn Suche oder Scroll ausgeführt wird, dann sind Ergebnisse auf diesen Bereich und die angeforderte Anzahl begrenzt.

### US-16 · Open Terminal · P1
- [ ] Als Entwicklerin möchte ich einen persistenten Terminalarbeitsplatz, damit ich mit Tools und KB-Dateien arbeiten kann.
- Abhängigkeiten: US-14.
- Gegeben ein Neustart des Terminal-Pods, wenn eine zuvor im Workspace gespeicherte Datei gelesen wird, dann ist sie weiterhin vorhanden.
- Gegeben eine eingebundene KB oder externe Quelle, wenn der Terminalbenutzer dort zu schreiben versucht, dann wird der Schreibzugriff verweigert.
- Gegeben eine Neuinstallation und ein Upgrade, wenn der Terminal-API-Key generiert wurde, dann bleibt er beim Upgrade erhalten und die Machine nutzt das konfigurierte Secret.

### US-17 · Prompts und Skills · P1
- [ ] Als Fachperson möchte ich Prompts und Skills wiederverwenden, damit wiederkehrende Aufgaben konsistent bearbeitet werden.
- Abhängigkeiten: US-14.
- Gegeben gültige Markdown-Prompts mit eindeutigen Commands und Scopes, wenn sie geprüft und importiert werden, dann sind sie in Open WebUI verfügbar.
- Gegeben doppelte Commands oder ungültige Scopes, wenn geprüft wird, dann werden die Konflikte sichtbar und kein stillschweigendes Überschreiben behauptet.
- Gegeben mitgelieferte allgemeine, Infrastruktur- und KB-Skills, wenn Bootstrap läuft, dann werden die verwalteten Skills bereitgestellt.

### US-18 · Statistik und Bestandsvergleich · P1
- [ ] Als Knowledge Engineer möchte ich Quellen, Parquet und Index vergleichen, damit ich Lücken und Verarbeitungsfehler finde.
- Abhängigkeiten: US-10, US-11.
- Gegeben fehlende oder veraltete Artefakte und Punkte, wenn der Bestandsbericht erstellt wird, dann zeigt er die Abweichungen je Quelle und Typ.
- Gegeben ein konkreter Eintrag, wenn die Detailansicht geöffnet wird, dann sind Dateilink sowie Parquet-Zeilen und Qdrant-Payload prüfbar.

### US-19 · Export und Import · P1
- [ ] Als Betreiber möchte ich einen KB-Bereich übertragen, damit ich ihn auf einer anderen Instanz nutzen kann.
- Abhängigkeiten: US-10.
- Gegeben ein ausgewählter Bereich, wenn exportiert wird, dann enthält das Archiv Manifest und die zugehörigen Daten; KB-Dateien können separat exportiert werden.
- Gegeben ein beschädigtes Archiv oder inkompatibles Zielschema, wenn die Importvorprüfung läuft, dann wird der Import mit Fehler abgewiesen.
- Gegeben ein gültiger Export und explizite Bestätigung, wenn in eine isolierte Zielinstanz importiert wird, dann sind die gewählten Punkte samt Payload abfragbar.

### US-20 · Verwaiste Daten bereinigen · P1
- [ ] Als Betreiberin möchte ich verwaiste Artefakte und Punkte kontrolliert entfernen, damit der Index aktuell bleibt.
- Abhängigkeiten: US-18.
- Gegeben eine entfernte Quelle und intakte andere Quellen, wenn die Vorschau läuft, dann zeigt sie nur die betroffenen Löschkandidaten und verändert nichts.
- Gegeben keine Bestätigung, wenn Bereinigung angefordert wird, dann werden keine Daten gelöscht; nach expliziter Bestätigung werden nur die angezeigten gültigen Kandidaten entfernt.

## Inkrement 4 – Modellanpassung und Demonstration

**Sprintziel:** Fachwissen kann für überprüfbare Experimente verwendet werden; die interaktive MCP-Demo funktioniert isoliert.

### US-21 · Trainingsdataset · P2
- [ ] Als ML Engineer möchte ich aus Fachfragen belegte Trainings- und Testdaten erzeugen, damit ich Modellanpassungen vergleichen kann.
- Abhängigkeiten: US-12, US-17.
- Gegeben ausgewählte Scopes und vorhandene Quellen, wenn Referenzantworten und Fakten erzeugt werden, dann speichern Datensätze ihre Belege und Laufversion.
- Gegeben ungültige oder zwischen Training und Test überschneidende Beispiele, wenn validiert wird, dann ist eine Veröffentlichung nicht erfolgreich.

### US-22 · LoRA-Training · P2
- [ ] Als ML Engineer möchte ich einen LoRA-Adapter trainieren, damit ich ein Basismodell fachlich anpassen kann.
- Abhängigkeiten: US-21, US-03.
- Gegeben ein gültiges Dataset und geeignete GPU, wenn der Smoke-Test läuft, dann führt er drei Optimierungsschritte aus und meldet das Resultat.
- Gegeben einen freigegebenen Trainingslauf, wenn Training abgeschlossen wird, dann sind Konfiguration und Adapterartefakte gespeichert und überprüfbar.
- Gegeben unzureichende Hardware oder fehlende Modellrechte, wenn der Lauf vorbereitet wird, dann wird die Voraussetzung als Fehler ausgewiesen und kein Erfolg behauptet.

### US-23 · Evaluation und Benchmark · P2
- [ ] Als ML Engineer möchte ich Basis und Adapter unter gleichen Bedingungen vergleichen, damit Qualität und Leistung beurteilbar sind.
- Abhängigkeiten: US-22.
- Gegeben identische Testfragen und verfügbare Endpunkte, wenn Basis und Adapter evaluiert werden, dann enthält der Bericht beide Antworten und die Laufparameter.
- Gegeben definierte Modelle und Laststufen, wenn der Benchmark ausgeführt wird, dann werden Latenz, Durchsatz, Fehler und Messbedingungen gespeichert.

### US-24 · Autoshop-Beispiel · P2
- [ ] Als ML Engineer möchte ich ein nachvollziehbares Fachbeispiel trainieren, damit ich Antwortänderungen zwischen Epochen untersuchen kann.
- Abhängigkeiten: US-22, US-23.
- Gegeben die vorgesehenen Fachfragen und einen verfügbaren Fachindex, wenn das Beispiel läuft, dann erzeugt es belegte Sollantworten und speichert den Trainingsverlauf.
- Gegeben zwei gespeicherte Epochen, wenn der Vergleich angezeigt wird, dann sind veränderte Antworten und zugehörige Epochen erkennbar.

### US-25 · Velo-MCP-App · P1
- [ ] Als Nutzerin möchte ich einen Veloplatz im simulierten Wagenplan auswählen, damit ich MCP-Apps interaktiv ausprobieren kann.
- Abhängigkeiten: US-14.
- Gegeben morgen ab 08:00 in Europe/Zurich, wenn `veloplaetze` aufgerufen wird, dann erscheinen vier Verbindungen abwechselnd um :05 und :33 mit Wagen 3 und 7 und je sechs Plätzen.
- Gegeben ein freier Platz, wenn er reserviert wird, dann liefert die App eine `DEMO-`-Referenz; ein zweiter Versuch oder ein vorbesetzter Platz wird abgewiesen.
- Gegeben ein Serverneustart, wenn dieselbe freie Demo-Platzwahl erneut erfolgt, dann ist die zuvor nur im RAM gespeicherte Reservation zurückgesetzt.

### US-26 · Gesamtbetrieb und Isolation · P1
- [ ] Als Betreiber möchte ich die wesentlichen Abläufe integriert prüfen, damit ich die Einsatzbereitschaft beurteilen kann.
- Abhängigkeiten: US-02, US-12, US-14, US-19, US-20.
- Gegeben ein isolierter Test-Namespace mit gemischten Fixtures, wenn die Kette Synchronisation bis WebUI-Frage läuft, dann sind passende Treffer und berechtigte Originale erreichbar.
- Gegeben zwei Instanzen mit unterschiedlichen Quellen, wenn jede ihren Index abfragt, dann erscheinen keine Daten der jeweils anderen Instanz.
- Gegeben eingeschränkte oder fehlende GPU-/Live-Dienste, wenn der Abnahmebericht erstellt wird, dann sind nicht ausgeführte Prüfungen explizit offen und nicht als bestanden markiert.
