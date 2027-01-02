# Knowledge Base – LLM Engineering: Produktspezifikation

## Ziel und Rahmen

Eine auf Kubernetes betreibbare Plattform macht vorhandenes Wissen aus Git-Repositories, lokalen Verzeichnissen und Websites für Recherche, quellengestützte Antworten und die Anpassung von Sprachmodellen nutzbar. Fachpersonen verwenden Open WebUI, Engineering- und Datenverantwortliche JupyterLab; Betreiber konfigurieren und betreiben die Dienste mit Helm. Die Implementierung umfasst die mitgelieferten Notebooks, Python-Bibliotheken, Konfigurationen, Helm-Charts, Prompts und Skills einschliesslich der Velo-MCP-Demonstration.

Diese Spezifikation beschreibt den gewünschten Funktionsumfang als Ausgangslage für eine Neuimplementierung. Ergänzende technische Verträge stehen in [DESIGN.md](DESIGN.md), die lieferbaren Inkremente in [STORIES.md](STORIES.md). Beispiele und mitgelieferte Inhalte sind austauschbar; dokumentierte Standardwerte sind verbindlich, soweit nicht explizit konfiguriert. Das Backlog ist nicht als Nachweis einer bereits erfolgten Abnahme zu verstehen.

## Nutzergruppen und Ziele

- **Wissensnutzende** stellen Fragen, grenzen Quellen ein und öffnen die Originalstellen und Bilder.
- **Knowledge Engineers** synchronisieren und verarbeiten Quellen, verwalten Index und Themen und kontrollieren Datenqualität und Bestand.
- **ML Engineers** erstellen belegte Trainingsdaten, trainieren und evaluieren LoRA-Adapter und vergleichen Modelle.
- **Betreibende** stellen Dienste und Instanzen bereit, konfigurieren Zugriff, Ressourcen, Speicher und Modellprofile.
- **Entwickelnde** nutzen terminalgestützte Arbeit, kuratierte Prompts und Skills sowie eine demonstrative MCP-App.

## Funktionale Anforderungen

### F1 – Konfiguration und Instanzen

Das System führt gemeinsame Einstellungen, Quellendefinitionen, Themen und Modellprofile getrennt. Ein Kubernetes-Namespace bestimmt eine Instanz mit eigenem Projekt-, Quellen-, Ausgabe-, Qdrant- und WebUI-Datenbereich. Das Sprachmodell und der Hugging-Face-Cache dürfen instanzübergreifend genutzt werden. Python und Helm müssen dieselben gemeinsamen Werte und Quellen interpretieren. Fehlerhafte Instanzpfade, Namespace-Abweichungen, ungültige Quellen und doppelte Namen müssen vor der Verarbeitung erkennbar sein.

### F2 – Quellen synchronisieren

Konfigurierbar sind einzelne Git-Repositories, Gruppen von Repositories, bestehende lokale Verzeichnisse, read-only eingebundene externe Verzeichnisse und Websites. Include- und Exclude-Regeln sowie Gruppierung bestimmen den logischen Bestand. Synchronisationen sind wiederholbar und weisen Erfolge, unveränderte Einträge und Fehler aus; Fehler in einer Quelle dürfen gültige bestehende Daten nicht unbemerkt überschreiben. Websites berücksichtigen erlaubte Pfade, Tiefe, Budgets, Dateitypen, robots.txt und Wartezeiten, speichern Herkunft und unterstützen Wiederverwendung unveränderter Inhalte.

### F3 – Wissen aufbereiten

Dokumente, Markdown und Text, Konfigurationen, XML/XSD, Quellcode, Jupyter-Notebooks, Bilder und ausgewählte PDF-Seiten werden in nachvollziehbare Datensätze und Parquet-Artefakte überführt. Text wird in überlappende Abschnitte zerlegt. Strukturmerkmale wie Überschriften, Code-Symbole und Aufrufe, Zellen, Kubernetes-Ressourcen und XML-/XSD-Elemente bleiben durchsuchbar. Bilder erhalten verfügbare Metadaten, Legenden und optional Vision-Beschreibungen sowie Vorschauen. Fachspezifische Extraktoren erweitern den Standardbestand, ohne ihn zu ersetzen. Originalpfad und, falls vorhanden, Original-URL und Seitenangabe bleiben erhalten.

### F4 – Index und Suche

Die vorbereiteten Artefakte werden inkrementell in einer Qdrant-Collection mit dichten und sparsen Vektoren indexiert. Geänderte Inhalte und relevante Verarbeitungseinstellungen erzeugen eine neue Generation; unveränderte Daten werden wiederverwendet. Suche kombiniert semantische und lexikalische Treffer, unterstützt Kategorien, Themen, Pfad- und Strukturfilter sowie Bildmetadaten und liefert Text, Metadaten und Quellenbezug. Themen sind virtuelle, quellenübergreifende Zuordnungen; ihre Änderung muss mit dem vorhandenen Index abgeglichen werden können.

### F5 – Fragen und Originale

Notebooks und Open WebUI ermöglichen hybride Recherche und quellengestützte Antworten über einen OpenAI-kompatiblen Modellendpunkt. Treffer müssen überprüfbare Links auf berechtigte Originaldateien, passende PDF-Seiten oder Bildvorschauen enthalten. Antworten sollen fehlende Belege und Unsicherheit kenntlich machen; das System darf eine vom Modell erzeugte Aussage nicht als garantierte Tatsache ausgeben. Exakte Strukturfragen und Code-Aufrufbeziehungen sind zusätzlich ohne blosses Raten des LLM abrufbar.

### F6 – Datenverwaltung und Qualitätskontrolle

Verarbeitungs- und Indexierungsberichte zeigen Fehler, Fortschritt, Bestände und Abweichungen zwischen Quellen, Parquet-Artefakten und Qdrant. Eine Detailansicht ermöglicht die Prüfung einzelner Datensätze. Export und Import unterstützen vollständige und bereichsbezogene Übertragung des Index mit Vorprüfung von Umfang, Format und Schema. KB-Dateien sind separat exportierbar. Bereinigung verwaister Artefakte und Punkte zeigt zuerst die betroffenen Objekte und führt Löschungen nur nach expliziter Bestätigung aus.

### F7 – Open WebUI, Terminal und MCP

Ein wiederholbarer Bootstrap richtet Modellverbindung, Embeddings, Wissenszugriff, MCP-Verbindungen, Modellprofile, Prompts, Skills und die Open-Terminal-Machine ein. Bestehende Machine-Berechtigungen bleiben bei erneutem Bootstrap erhalten. Die Profile 01–03 kombinieren Basis-LLM, RAG bzw. KB-MCP mit Terminal; Profil 04 kombiniert KB-MCP und Velo-MCP ohne Terminal; Profile 05–08 repräsentieren verfügbare LoRA-Adapter. Open Terminal bietet einen persistenten Arbeitsbereich und read-only Zugriff auf eingebundene KB-Dateien. Der KB-MCP stellt gefilterte Suche, Quellensuche, Scroll und Zählung bereit.

### F8 – Prompts und Skills

Markdown-Prompts besitzen eindeutige Commands und Metadaten wie Typ und Scope. Sie sind prüfbar, exportierbar und in Open WebUI wiederverwendbar; für Trainingsdaten geeignete Fachfragen sind nach Scope auswählbar. Mitgelieferte Skills decken allgemeine Aufgaben, Infrastruktur und KB-Fachaufgaben ab und werden über den Bootstrap bereitgestellt. Import und Wiederholung dürfen fremde Inhalte nicht unbemerkt überschreiben.

### F9 – LoRA und Modellvergleich

Aus ausgewählten Fachfragen und indexierten Quellen werden Referenzantworten und belegte Trainings-/Testdaten erstellt, validiert und versioniert. Training unterstützt einen kurzen Smoke-Test, vollständige Läufe und gespeicherte Adapter; Evaluation vergleicht Basis und Adapter anhand derselben Testfragen. Ein Autoshop-Beispiel visualisiert Veränderungen über Trainingsepochen. Benchmarks erfassen Modellantworten, Latenz und Durchsatz bei definierten Lasten; das Ergebnis enthält Testbedingungen und ist kein allgemeingültiges Leistungsversprechen. LoRA und spezialisierte Benchmarks sind als Alpha-Umfang zu behandeln.

### F10 – Velo-MCP-App

Eine ausdrücklich fiktive App zeigt vier kommende Verbindungen Zürich HB–Lugano mit Wagenplan, Wagen und sechs Plätzen je Wagen. Die Abfahrten erfolgen stündlich um :05 und :33; Datum und Zeit gelten in Europe/Zurich. Eine verfügbare Platzwahl erzeugt eine Demo-Referenz, eine doppelte oder vorbesetzte Wahl wird abgewiesen. Der Zustand liegt im Arbeitsspeicher eines Prozesses und geht beim Neustart verloren. Es gibt keine echte Reservation oder Zahlung.

## Nichtfunktionale Anforderungen

- **Betrieb:** Helm-Charts für LLM/vLLM, Qdrant, JupyterLab, Open WebUI mit KB-MCP, Open Terminal und Velo-MCP; Diensttypen, Ingress, Ressourcen und Node-Zuordnung sind konfigurierbar. LLM und Jupyter können GPU benötigen; eine CPU-Konfiguration für Jupyter ist möglich.
- **Persistenz:** Instanzdaten und Workspace über HostPath, Modellcache gemeinsam. HostPath ist node-lokal; Scheduler und Mounts müssen zum Datenstandort passen. Reproduzierbarkeit setzt verfügbare Images, Pakete, Modelle und Quellen voraus.
- **Sicherheit:** Zugangsdaten über Secrets bzw. Umgebungsvariablen; generierte Secrets bei Upgrades beibehalten. Originaldateien nur nach Authentifizierung und KB-Leseberechtigung bereitstellen, Pfadmanipulation und unzulässige Symlinks abweisen. Terminalzugriff ist mächtig und erhält keinen automatischen Clusterzugriff. Beispiel-Zugangsdaten und offenes HTTP sind keine produktive Sicherheitskonfiguration. Namespace-Trennung und privilegierte GPU-Pods sind keine harte Mandantengrenze.
- **Fehler und Wiederholbarkeit:** Fehler je Quelle/Datei sichtbar protokollieren; laufende oder partielle Verarbeitung darf intakte Bestände nicht unbemerkt als erfolgreich ausgeben. Import und destruktive Wartung benötigen Vorprüfung und Bestätigung.
- **Bedienung:** Notebooks bilden die Arbeitsabläufe mit prüfbaren Ergebnissen ab; WebUI stellt Profile und Quellen verständlich dar. Deutschsprachige fachliche Ausgaben verwenden Schweizer Hochdeutsch.

## Abnahme des Gesamtsystems

Ein Testbestand mit mindestens Git-Quelle, Dokument, Code, Bild und Website wird synchronisiert, verarbeitet und indexiert. Eine Fachfrage liefert in Notebook und WebUI Treffer mit passenden Originalen; Bereichsfilter und exakte Strukturabfrage begrenzen die Ergebnisse. Ein erneuter unveränderter Lauf produziert keine unnötigen neuen Generationen. Export/Import und bestätigte Bereinigung werden mit isolierten Testdaten überprüft. Ein LoRA-Testlauf wird nur bei geeigneter GPU und verfügbaren Modellen abgenommen; andernfalls bleibt der entsprechende Nachweis offen. Separat werden Bootstrap-Wiederholung, Zugriffskontrolle, Instanztrennung und die Velo-Simulation geprüft.

## Abgrenzung und offene Entscheidungen

Keine produktive Fahrplan- oder Reservationsanbindung, keine Garantie für Richtigkeit generierter Antworten und keine harte Isolation nicht vertrauenswürdiger Mandanten. Modellverfügbarkeit, Hardware und externe Quellen sind Betriebsabhängigkeiten. Das vorliegende Projekt enthält widersprüchliche oder veraltete Hinweise zu Modellnamen, Ports und einzelnen Skriptverweisen; massgebend für die Implementierung sind die tatsächlich gewählten Konfigurations- und Chartwerte, nicht daraus abgeleitete fixe URLs. Multiuser- und Alpha-LoRA-Abläufe benötigen echte Integrationstests. Lizenz- und Nutzungsbedingungen der Modelle und Quelldaten sind im jeweiligen Einsatz zu beachten.
