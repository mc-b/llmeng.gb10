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


## Lokale Daten, Fachquellen und PDF-Bilder

```yaml
repositories:
  mykb:
    url: ""  # Daten existieren bereits unter KB_ROOT/mykb

  moba:
    url: ""  # Daten existieren bereits unter KB_ROOT/moba
    include:
      - 01_Fahrzeuge-Sammlung/Fahrzeugdetails: /home/marce/X/MoBa/03_Fahrzeugdetails
      - 11_Medien/Bilder: /home/marce/X/Pics/04_Bilder
    exclude:
      - 08_Buecher/00_Rollmaterialverzeichnis
    pdf_images:
      - 01_Fahrzeuge-Sammlung/Fahrzeugdetails

  moba_git:
    url: https://example.com/moba.git
    include:
      - MoBa: /home/marce/X/MoBa

  fotos:
    url: file:///home/marce/Fotos
```

Die Beispiele sind Platzhalter. Die Optionen stehen auch bei einzelnen
Checkouts unter `groups` zur Verfügung.

* `url: ""` (auch `url: "-"`): vorhandenes Verzeichnis unter `KB_ROOT`
  verwenden. Keine Git-Operationen und kein Anlegen fehlender Originaldaten.
* `url: file:///absoluter/pfad`: Notebook 01 erstellt unter `KB_ROOT/<Name>`
  einen symbolischen Link auf ein bestehendes externes Verzeichnis. Kein Git
  und keine Kopie.
* `include`: Liste mit je einer Zuordnung **relativer Linkpfad im Checkout:
  absolutes Originalverzeichnis** pro Listeneintrag (mit `-`).
  Die linke Seite ist relativ zum Repository (auch
  bei Gruppen); die rechte Seite ist der physische Pfad auf dem Host.
  Notebook 01 legt fehlende Elternverzeichnisse und die symbolischen Links an,
  hier `KB_ROOT/moba/01_Fahrzeuge-Sammlung/Fahrzeugdetails` und
  `KB_ROOT/moba/11_Medien/Bilder`. Der Linkpfad ist immer explizit
  anzugeben (auch bei einem Link direkt im Checkout wie `moba_git/MoBa`).
  Verboten sind absolute oder überlappende Linkpfade, leere oder mit Punkt
  beginnende Pfadbestandteile, `__pycache__` sowie `scripts` und `prompts`
  auf Checkout-Ebene. Bestehende Dateien, Verzeichnisse und anderslautende
  Links werden nicht ersetzt. Elternverzeichnisse der Links dürfen ihrerseits
  keine Symlinks sein. Korrekt konfigurierte, unversionierte Links blockieren
  keinen Git-Pull. Die Links müssen nicht eingecheckt werden. Bei einer reinen
  `file://`-Quelle ist `include` nicht zulässig, weil das externe
  Originalverzeichnis nicht verändert werden soll.
* `exclude`: relative Pfade oder Glob-Muster innerhalb des jeweiligen
  Checkouts, inklusive ihrer Nachkommen. Nur Notebook 02–04 berücksichtigt
  diese Ausschlüsse. Notebook 05 kann die ausgeschlossenen Dateien weiterhin
  verarbeiten. Notebook 06, RAG und Cleanup filtern nicht nach `exclude`.
  Wenn `exclude` explizit angegeben ist (auch `[]`), ersetzt die Liste für
  diesen Checkout die bisherige Standard-/Fach-Zuordnung durch
  `owns_source` bzw. `SPECIAL_GLOBS`. Ohne explizite Liste bleibt die
  bisherige Logik erhalten.
* `pdf_images`: Opt-in-Liste relativer Pfade und Glob-Muster wie bei
  `exclude`. Ohne Angabe oder bei leerer Liste werden keine PDF-Bilder
  verarbeitet. `pdf_images: ["**"]` wählt sämtliche nicht ausgeschlossenen
  PDFs des Checkouts. Muster sind case-sensitive und gelten auch für
  Nachkommen passender Verzeichnisse. Beispiel:
  `01_Fahrzeuge-Sammlung/Fahrzeugdetails` erfasst die PDFs im entsprechend
  eingebundenen Ordner. Es sind immer die logischen Pfade innerhalb des
  Checkouts zu verwenden, nicht die physischen Originalpfade.
  `PDF_EXTRACT_IMAGES = False` in `config/config.py` deaktiviert die
  generische PDF-Bildextraktion zusätzlich global.

Notebook 04 extrahiert eingebettete Rasterbilder aus ausgewählten PDFs mit
PyMuPDF (inkl. Inline-Bilder), filtert nach `PDF_MIN_IMAGE_AREA`, erzeugt
JPEG-Dateien unter `kb-output/images/pdf` und Thumbnails und verwendet dieselbe
Vision-Pipeline wie bei einzelnen Bilddateien. `PDF_IMAGE_MAX_SIZE` begrenzt
die gespeicherte Bildgrösse. Der Treffer verweist auf Original-PDF samt
1-basierter Seitennummer. Keine Bildextraktion aus PowerPoint, Word oder Excel,
keine Rasterisierung rein vektorbasierter Zeichnungen. Bei ganzseitigen Scans
ist das eingebettete Bild die ganze Seite, nicht automatisch jedes Foto darin.

Der Text bleibt in `rag/chunks`, PDF-Bilddaten liegen unabhängig unter
`rag/pdf-images`. Unter Notebook 05 ausgeführte Fachskripte, die das gemeinsame
`parquet_path()` bzw. `rag_media.write_records()` verwenden, schreiben für
nicht ausgeschlossene Dateien eines Checkouts mit explizitem `exclude` in
`rag/special`. So können die Bücher sowohl Standardtext als auch zusätzliche
Fachtabellen enthalten. Die Fachskripte müssen die gewünschten Bücher selbst
auswählen und dürfen die Standard-Parquet-Dateien nicht direkt überschreiben.
Notebook 06 indexiert alle drei Ablagen mit getrennten Dokument-IDs und
Indexmarkern, aber demselben Originalpfad. Vorhandene Daten bleiben auch bei
geänderten Extraktionsfiltern erhalten; diese Filter löschen keine
Parquet-Dateien oder Punkte. Notebook 09 berücksichtigt alle Ablagen bei der
Bereinigung tatsächlich fehlender Originale.

### Externe Verzeichnisse in Kubernetes

Die externen Verzeichnisse müssen auf dem Kubernetes-Node existieren und für
die Container lesbar sein. Beim Installieren/Aktualisieren der beiden Charts
zusätzlich `-f config/sources.yaml` übergeben:

```bash
helm upgrade --install jupyterlab ./helm/jupyterlab -n "$NS" \
  -f config/config.yaml -f config/sources.yaml --wait --timeout 120m
helm upgrade --install open-webui ./helm/open-webui -n "$NS" \
  -f config/config.yaml -f config/sources.yaml --wait --timeout 30m
```

Die Charts mounten nur die explizit konfigurierten externen Verzeichnisse
read-only: in JupyterLab am Originalpfad, in Open WebUI an separaten
freigegebenen Mounts. Der Dateiendpunkt löst ausschliesslich die konfigurierten
logischen Präfixe auf, nicht beliebige symbolische Links; Login, KB-Leserecht
und die Prüfung des indexierten Dateipfads bleiben erforderlich. Keine
Systemverzeichnisse, Secrets oder überlappende Container-Mounts als Quelle
angeben. Bei neuen/geänderten externen Verzeichnissen oder Linkpfaden beide Charts erneut
aktualisieren und erst danach Notebook 01 ausführen.

### Bestehende Include-Links umordnen

Bei einer Änderung des logischen Linkpfades bleiben alte Links absichtlich
erhalten. Sie müssen vor der erneuten Extraktion geprüft und gegebenenfalls
manuell entfernt werden, sonst werden die Dateien unter mehreren logischen
Pfaden verarbeitet. Im JupyterLab-Terminal beispielsweise:

```bash
KB="/data/$POD_NAMESPACE/kb/moba"
ls -ld "$KB/03_Fahrzeugdetails" "$KB/04_Bilder"
# Nur wenn diese Pfade tatsächlich die bisherigen symbolischen Links sind:
test -L "$KB/03_Fahrzeugdetails" && unlink "$KB/03_Fahrzeugdetails"
test -L "$KB/04_Bilder" && unlink "$KB/04_Bilder"
```

Kein Originalverzeichnis entfernen. Die neuen Linkpfade mit Notebook 01
erstellen und kontrollieren. Danach die betroffenen Quellen erneut aufbereiten
und indexieren (Notebook 02–04 und 06). Qdrant und Parquet enthalten logische
Quellpfade, daher entstehen bei einer Umordnung neue Einträge. Die alten
Pfade werden erst nach Prüfung und expliziter Bereinigung in Notebook 09
entfernt. Solange die alten Links noch vorhanden sind, gelten deren Quellen
nicht als verwaist.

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
