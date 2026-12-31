---
command: /ot-spec-light-implement
name: 'Open Terminal - Spec Light - Stories umsetzen und Kubernetes-YAML erstellen'
type: action
scope: webshop
---

Arbeite ohne Rückfragen in Open Terminal unter `$HOME/minishop`. Verwende den festen Kubernetes-Namespace `minishop`. Erhalte bestehende Arbeit.

Wechsle mit `cd "$HOME/minishop"` ins Projekt. Lies `AGENTS.md`, `SPEC.md` und `STORIES.md`. Fehlt das Backlog, nenne `/ot-spec-light-stories` und stoppe. Setze alle offenen Stories in Prioritätsreihenfolge ohne Zwischenfragen um.

- Erstelle unter `src/` die Flask-App `app.py` mit dem Objekt `app`, Jinja-Templates, lokale Assets, `fixtures/products.json` und eine `requirements.txt` mit festgelegten kompatiblen Versionen. Lade die Mock-Daten bei jedem Start frisch in den Speicher. Keine Datenbank. Prüfe Bestand und Mengen serverseitig und berechne das Total in Rappen.
- Erzeuge direkt die Datei `k8s/minishop.yaml` mit vier durch `---` getrennten Dokumenten. Keine Heredocs, kein Deployment-Skript, kein Dockerfile und kein eigener Image-Build. Erneuere die Datei bei jeder Codeänderung.
- Namespace `minishop` zuerst. Setze bei ConfigMap, Deployment und Service jeweils `metadata.namespace: minishop`. Bette die Laufzeitdateien aus `src/` als UTF-8-Text in die ConfigMap ein. Verwende flache, eindeutige Schlüssel und rekonstruiere Unterordner über `items[].path`. Mounte sie in beiden Containern schreibgeschützt unter `/app`. Setze eine Prüfsumme des Inhalts im Pod-Template.
- Deployment `minishop` mit einem Replikat und `Recreate`. Beide Container verwenden `python:3.12-slim`. Der Init-Container führt `python -m pip install --no-cache-dir --target /deps -r /app/requirements.txt` in ein gemeinsames `emptyDir` aus. Mounte es im App-Container unter `/deps`, setze `PYTHONPATH=/deps`, `PYTHONDONTWRITEBYTECODE=1` und `workingDir: /app`. Starte `python -m gunicorn --workers 1 --threads 1 --bind 0.0.0.0:8080 app:app`.
- Service `minishop` vom Typ NodePort mit automatischer Portvergabe, passendem Selektor und Zielport 8080. Prüfe die Bereitschaft über HTTP.
- Teste lokal mit Python die Akzeptanzkriterien. Prüfe YAML, Selektoren, Mounts und Übereinstimmung der eingebetteten Dateien mit dem Quellcode. Halte je Story das tatsächliche Prüfergebnis in `STORIES.md` fest. Hake nur vollständig geprüfte Stories ab.

Standardmässig endet die Arbeit mit der fertigen YAML-Datei. Nur mit dem ausdrücklichen Zusatz «Jetzt ausrollen» prüfe den aktiven Kontext und führe `kubectl apply -f k8s/minishop.yaml` aus. Prüfe dann Rollout und Shop über Node-IP und vergebenen NodePort. Melde kurz Story-Status, offene Prüfungen, YAML-Pfad und gegebenenfalls die geprüfte URL.
