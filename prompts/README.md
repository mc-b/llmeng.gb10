# Prompts

Die Markdown-Dateien enthalten Prompts für Open WebUI. Notebook `02-rag/10-prompts.ipynb` liest sie rekursiv aus diesem Verzeichnis und aus den `prompts/`-Verzeichnissen der KB-Checkouts, exportiert sie als JSON und importiert sie nach Open WebUI. `README.md` wird dabei unabhängig von der Gross-/Kleinschreibung des Dateinamens übersprungen. Die Unterordner dienen der Organisation; sie bestimmen den Scope nicht automatisch.

## Aufbau

```markdown
---
command: /autoshop-aufgaben
name: 'Autoshop: Aufgaben der Microservices'
type: knowledge
scope: autoshop-ms
tags: [autoshop, microservices]
---

Welche Aufgaben haben die Microservices im Autoshop-Projekt?
```

Der YAML-Block zwischen den `---` ist das Frontmatter. Danach folgt der nicht leere Prompttext. Jede Datei liefert einen Prompt; mehrere Sätze oder Fragen im Text werden nicht automatisch in einzelne Datensätze aufgeteilt.

| Feld | Bedeutung |
| --- | --- |
| `command` | Pflichtfeld. Eindeutiger Open-WebUI-Command, beginnt mit `/` und enthält keine Leerzeichen. |
| `name` | Pflichtfeld. Anzeigename in Open WebUI. |
| `type` | Für Notebook 11 muss der Wert `knowledge` sein. Fehlt das Feld, wird beim Export zwar das Tag `knowledge` ergänzt, aber nicht das Metadatenfeld `type`; der Prompt wird dann nicht für das Dataset ausgewählt. |
| `scope` | Ein Bereich als Text oder mehrere Bereiche als YAML-Liste. Jeder Bereich muss zu einem konfigurierten LoRA-Scope gehören. Für die Zuordnung des Prompts zur KB wird bei einer Liste der erste Bereich verwendet; bei KB-Checkouts muss mindestens ein Bereich zur Kategorie des Checkouts passen. |
| `tags` | Optionale Liste von Tags für Open WebUI. Der Export ergänzt unter anderem `kb`, die Kategorie und den Typ als Tags. |
| `filters` | Optionales YAML-Mapping zusätzlicher Suchfilter für die RAG-Abfrage in Notebook 11; ohne Angabe gilt `{}`. Es müssen von der RAG-Suche unterstützte Parameter sein. |
| `question` | Optional. Fachfrage für die RAG-Suche; ohne Angabe wird der gesamte Prompttext verwendet. |
| `training_prompt` | Optional. Nutzereingabe im Trainingsdialog; ohne Angabe wird `question` beziehungsweise der Prompttext verwendet. |
| `question_id` | Optionale stabile Kennung einer Frage. Ohne Angabe wird eine Kennung aus Command, Scope, Frage und Filtern berechnet. |
| `topic`, `cell` | Optionale Herkunftsinformationen für Dataset und Berichte. Ohne Angabe dienen Command beziehungsweise `1` als Standard. |
| `original_content_sha256` | Optionaler Prüfsummenwert für generierte Prompts. Ändert sich der Prompttext gegenüber diesem Wert, verwirft der Export `question_id`, `question`, `training_prompt` und die ursprüngliche Prüfsumme, damit keine veralteten Angaben weiterverwendet werden. Normalerweise nicht von Hand setzen. |

## Mehrere Bereiche

Ein Prompt kann Quellen aus mehreren Bereichen gemeinsam durchsuchen:

```yaml
scope:
  - bahnbilder
  - haribu
```

Alle angegebenen Kategorien müssen in `config/sources.yaml` konfiguriert und für die Suche indexiert sein. `haribu` ist nur ein Beispiel und muss bei Bedarf zuerst eingerichtet werden. Ein einfacher String wie `scope: bahnbilder` funktioniert weiterhin. Die Frage wird einmal beantwortet; Quellen aus allen angegebenen Bereichen sind zulässig.

## Übernahme ins Trainingsdataset

Notebook `03-lora/11-dataset.ipynb` liest die synchronisierten Prompts aus Open WebUI, nicht direkt aus diesem Verzeichnis. Es übernimmt nur Prompts mit `type: knowledge` und ausschliesslich passenden `scope`-Einträgen. Das frühere Feld `dataset` wird nicht mehr ausgewertet; vorhandene Angaben in anderen KB-Checkouts werden beim Export ignoriert. Identische Kombinationen aus Scope, Frage und Filtern werden nur einmal berücksichtigt. Anschliessend erzeugt es Antworten und Varianten; Fragen ohne geeigneten Kontext oder Beleg können dabei entfallen und werden im Manifest unter `skipped_questions` aufgeführt.

Nach Änderungen an Markdown-Dateien in Notebook 10 zuerst den Export und danach den Import erneut ausführen. Anschliessend in Notebook 11 die Fragen neu abrufen und bei Bedarf das Dataset neu erstellen. Bereits erstellte Datasets ändern sich nicht von selbst. Der Import aktualisiert vorhandene Commands, löscht aber keine Commands, die nicht mehr im Export enthalten sind.

Die wählbaren Kategorien ergeben sich aus `config/sources.yaml`; `LORA_SCOPES` in `config/lora_config.py` übernimmt die konfigurierten Kategorien. Ein Scope für eine nicht aktivierte Kategorie wird nicht für Notebook 11 ausgewählt.
