# Konfiguration

## Git-Repositories

In `config/sources.yaml` lassen sich beliebige Git-Server mischen und unter `groups` zu einer gemeinsamen RAG-Kategorie bündeln:

```yaml
repositories:
  aws:
    url: https://gitlab.com/ch-tbz-wb/Stud/aws-base.git

# Gruppen von Repositories, welche logisch eine Einheit bilden
groups:
  autoshop-ms:
    shop:
      url: https://gitlab.com/ch-mc-b/autoshop-ms/app/shop.git
    backoffice:
      url: https://gitlab.com/ch-mc-b/autoshop-ms/app/backoffice.git
      
  tbz-hf:
    iaca:
      url: https://github.com/mc-b/terra
    cna:
      url: https://gitlab.com/ch-tbz-wb/Stud/CnA  
```

* `autoshop-ms` bildet die gemeinsame RAG-Kategorie und den LoRA-Scope, während die Unterordner eigene Git-Checkouts sind.
* Unterbereiche lassen sich über `scope` einzeln abfragen.
* Prompts liegen unter `prompts/` in den Repositories und werden beim Export pro Kategorie zusammengefasst.
* Aufbau und Parameter der Prompt-Dateien: [prompts/README.md](prompts/README.md).


## Virtuelle Themenbereiche (Topics)

`config/topics.yaml` verbindet Dokumente unterschiedlicher Quellen ohne
Duplikate oder neue Collections. Beispiel:

```yaml
topics:
  m114:
    sources:
      - tbz-it/m114
      - tbz-wissen/m114
      - modulbaukasten/module/m114
```

* Die Namen sind unabhängig von Organisationen. Ein Dokument darf mehreren Topics angehören.
* `sources` sind relative Pfade/Verzeichnispräfixe unter `KB_ROOT`, keine Git-URLs.
  Der letzte Pfadbestandteil muss genau passen (`m114` trifft nicht `m1140`).
  Für eine Webseite kann auch der Original-URL-Pfad ab Quellenname angegeben
  werden, z. B. `modulbaukasten/module/m114`, unabhängig von den gehashten
  Crawler-Dateinamen. URL-Query-Parameter werden nicht als Verzeichnis behandelt.
  Die Quellen müssen vorher in `config/sources.yaml` eingerichtet und importiert sein.
  Passe die Beispiele an deine tatsächlichen Quellenbezeichnungen und Pfade an.
* `05-special`, Abschnitt 4, validiert die Konfiguration und zeigt erwartete
  Parquet-Zuordnungen an. Die bestehenden Fachskripte bleiben unverändert.
* `06-index`, Abschnitt 3, ergänzt die tatsächlichen Qdrant-Payloads um
  `areas: [..., "topics/m114"]`. Der Abgleich liest nur Metadaten und aktualisiert
  ausschliesslich geänderte Bereiche. Er entfernt auch gelöschte Topics.
  Keine Embeddings werden neu berechnet; Parquet und Originalpfade bleiben unberührt.
  Für eine reine Topic-Änderung nur Abschnitt 1 und 3 von 06 ausführen.
  `topics: {}` oder eine fehlende Datei entfernt alle virtuellen Bereiche beim
  nächsten Abgleich; der Präfix `topics/` ist reserviert.
  Nicht gleichzeitig mit Indexierung oder Cleanup derselben Collection ausführen.
* Notebook 07 und das KB-MCP (`03 – Base + MCP` in Open WebUI) erkennen
  Themen automatisch, auch `Modul 114` für `m114`.
  Explizite Filter haben Vorrang. Mehrere erkannte Topics werden gemeinsam
  durchsucht. Übersichtsfragen berücksichtigen nach Möglichkeit mindestens
  einen Treffer je vorhandener Quellenkategorie, sofern genügend Trefferplätze
  vorhanden sind. Eine Top-K-Suche ist nicht vollständig.
* Das native Open-WebUI-RAG-Profil (`02 – Base + Qdrant (RAG)`) verwendet
  dieselbe Collection, aber nicht die eigene Topic-Suchlogik.
  Nach Aktualisierung der Python-Dateien den Jupyter-Kernel neu starten.
  Nach Aktualisierung der MCP-Dateien das Open-WebUI-Helm-Release wie gewohnt
  aktualisieren, damit der MCP-Server die neue Suchlogik erhält.
  MCP-Facet-Caches können Topic-Änderungen bis zu fünf Minuten verzögern.

Explizite Abfrage in Notebook 07:

```python
result = answer_question(config,
    "Gib mir alle Informationen zum Modul M114",
    scope="topics/m114")
display_answer(config, result)
```

MCP: `find_sources(query="m114")` liefert bevorzugt `topics/m114`;
`search(query="Lernziele", filters={"areas":"topics/m114"})` durchsucht
alle zugeordneten Quellen. Für vollständige Datensatzlisten `scroll`
mit dem exakten Topic-Filter und Pagination verwenden.

Offline-Regressionstests: `python -m unittest discover -s tests -v`
(keine laufende Qdrant-Instanz oder Modellgewichte erforderlich).

## Webseiten

```yaml
websites:
  bahnbilder:
    url: https://bahnbilder.ch
    only_once: true
    images_only: true
    depth: 3
    max_pages: 1000
    max_files: 1000
```

* **Verhalten:** Nach dem ersten erfolgreichen Lauf überspringt Notebook 01 diese Quelle komplett (inkl. `robots.txt`, Sitemap und HTTP-Checks). Lokale Extraktion und Indexierung laufen normal weiter. Mit `only_once: false` (Standard) prüft der Crawler weiterhin auf Updates.
* **Abschlussstatus:** Der Zeitstempel steht unter `completed_at` in `.crawler/manifest.json`. Erreichte Seiten- oder Dateilimits gelten als regulärer Abschluss (für spätere Limit-/Filteränderungen muss ein erneuter Lauf erlaubt werden).
* **Fehlerbehandlung:** Bei Abbrüchen, Fehlern oder Läufen ohne gespeicherte Inhalte bleibt ein neuer Versuch möglich. Einzelne gezielt geladene URLs markieren die Quelle nicht als abgeschlossen. (Ältere Manifeste vor Version 5 gelten als abgeschlossen, wenn Startseite und mindestens eine Datei bzw. ein Bild existieren.)

## Spezialfälle: Bahnbilder und Haribu

* **Bahnbilder (`images_only: true`):** Der Crawler folgt nur RhB-Übersichten und Fotodetails. Er lädt pro Foto die grösste verfügbare `srcset`-Variante (mit Fallback auf kleinere) nach `KB_ROOT/bahnbilder/images/`. Markdown, Dokumente und Sitemap entfallen.
* **Haribu:** Inhaltsseiten und Dokumente bleiben erhalten. Aus Coppermine-Detailseiten lädt der Crawler das Hauptfoto (`.display_media`) ab den neuesten Aufnahmen und dedupliziert über die Bild-ID. Icons und Thumbnails werden ignoriert. (`images_only: true` ist ebenfalls möglich).
* **Migration & Limits:** Ältere Manifeste werden beim ersten Abruf neu ausgewertet; alte Galerie-Markdowns werden künftig ignoriert (bestehende Qdrant-Punkte bleiben aber). `max_pages` zählt Übersichten und Detailseiten, `max_files` Bilder und Dokumente gemeinsam.

**Einzelnes Haribu-Foto aktualisieren (nach Abschnitt 1):**

```python
from websites import sync_website

sync_website(
    'haribu', config.WEBSITES['haribu'], config.KB_ROOT,
    start_url='https://haribu.ch',
)
```

## XSD und XML von eCH

In `documents` sind `xsd` und `xml` einzeln wählbar. Über `/sites/default/files/**` lädt der Crawler Beilagen und über `/xmlns/**` verlinkte Schemas.

**Gezielt einen einzelnen Standard abrufen (nach Abschnitt 1):**

```python
from websites import sync_website

sync_website(
    'ech',
    {**config.WEBSITES['ech'], 'depth': 0, 'documents': ['xsd', 'xml']},
    config.KB_ROOT,
    start_url='https://ech.ch',
)
```

* **Ablauf:** Speichert nur die angegebene Seite als Markdown (`03-sourcecode`) und lädt deren XML/XSD-Beilagen ohne Sitemap-Suche nach `KB_ROOT/ech/documents/` (inkl. Hash im Dateinamen).
* **Abhängigkeiten:** Verlinkte Schemas (`schemaLocation` in `xs:import`, `xs:include`, `xs:redefine`, `xs:override`) auf demselben Host und unter erlaubten Pfaden werden rekursiv geladen (HTTP-Links werden bei HTTPS-Quellen auf HTTPS umgestellt).
* **Extraktion:** `02-documents` extrahiert XML-Elemente, Attribute und XSD-Komponenten (inkl. Typen, Namespaces und Importen) mit Verweis auf die Original-URL.

## Konfiguration

```yaml
websites:
  bahnbilder:
    url: https://bahnbilder.ch
    depth: 3
    images_only: true
    max_pages: 1000
    max_files: 1000
  ech:
    url: https://ech.ch
    depth: 3
    include: [/de/**, /sites/default/files/**, /xmlns/**]
    exclude: [/de/user/**, /de/search/**]
    documents: [pdf, docx, xlsx, pptx, zip, xsd, xml]
  haribu:
    url: https://haribu.ch
    depth: 5
    images: true
    max_pages: 1000
    max_files: 1000
```

Nur `url` ist Pflicht. Jeder Key bildet eine eigene RAG-Kategorie (darf nicht mit Git-Kategorien kollidieren; `out` und `project` sind reserviert). Die Start-URL pro Key ist fix.

| Einstellung | Vorgabe | Wirkung |
|---|---|---|
| `depth` | `3` | Startseite = Ebene 0. Direkt verlinkte Dateien auf der letzten Ebene werden noch geladen. |
| `include` | `[/**]` | Erlaubte URL-Pfade (fnmatch-Muster auf dekodiertem Pfad ohne Query/Fragment). Startseite ist immer erlaubt. |
| `exclude` | `[]` | Ausgeschlossene Pfade (haben Vorrang vor `include`). |
| `documents` | `[pdf, docx, xlsx, pptx]` | Zusätzlich `xsd`, `xml`, `zip` (ungeöffnet). `[]` deaktiviert Dokumente. |
| `only_once` | `false` | Quelle nach erfolgreichem Erstlauf komplett überspringen. |
| `images_only` | `false` | Nur Bilder und Manifest speichern; deaktiviert Dokumente und Sitemap. |
| `images` | `false` | Inhaltsbilder laden (filtert Icons, Logos und Bilder < 80 px aus). |
| `external` | `false` | Bleibt auf demselben Host/Port (mit `true` auch externe öffentliche Hosts). |
| `delay` | `1` | Wartezeit in Sekunden zwischen Requests (`Crawl-delay` in `robots.txt` hat Vorrang). |
| `sitemap` | `true` | Sitemaps auswerten (Seiten zählen als Tiefe 1). |
| `max_pages` | `1000` | Seitenbudget pro Lauf (inkl. bereits bekannter Seiten). |
| `max_files` | `1000` | Gemeinsames Budget für Dokumente und Bilder pro Lauf. |
| `render` | `false` | Statisches HTML ohne JavaScript-Ausführung. |

## Dateien und Aktualisierung

* **Ablage:** Pro Quelle entstehen unter `KB_ROOT/<name>/` die Ordner `pages/`, `documents/`, `images/` sowie `.crawler/manifest.json`. Dateinamen erhalten zur Kollisionsvermeidung einen URL-Hash; Markdown-Links zeigen auf Original-URLs. Scripts in Webverzeichnissen werden nicht ausgeführt.
* **Caching & Metadaten:** Der Crawler nutzt HTTP-Validatoren (304 Not Modified) und lässt unveränderte Dateien unangetastet. YAML-Frontmatter im Markdown wird bei der Extraktion entfernt und in Metadatenfelder (`source`, `source_url`, `content_hash`, `retrieved_at` etc.) überführt.
* **Limits & Fehler:** Der Client beachtet `robots.txt`, begrenzt Downloads auf 64 MiB und bricht bei HTTP 429 ab, falls `Retry-After` > 60s liegt oder ein zweites 429 folgt. Fehlerhafte Abrufe überschreiben keine lokalen Dateien. Entfernte Seiten (404/410) werden nicht automatisch gelöscht.
