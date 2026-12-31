---
command: /ot-spec-light-init
name: 'Open Terminal - Spec Light - Projekt einrichten'
type: action
scope: webshop
---

Arbeite ohne Rückfragen in Open Terminal unter `$HOME/minishop`. Verwende den festen Kubernetes-Namespace `minishop`. Erhalte bestehende Arbeit.

Prüfe, dass `$HOME` gesetzt ist. Lege mit `mkdir -p "$HOME/minishop/src/fixtures" "$HOME/minishop/k8s"` das Projekt an und wechsle mit `cd "$HOME/minishop"` hinein. Brich bei einem Fehler ab. Initialisiere Git nur ausserhalb eines bestehenden Repositorys.

Schreibe folgende Regeln kurz in `AGENTS.md`. Aktualisiere bei Wiederholung nur den Minishop-Abschnitt. Ersetze dort frühere Build- und Deployment-Vorgaben.

- Schweizer Demo-Shop mit sechs fiktiven Produkten in CHF, Warenkorb und simuliertem Checkout. Keine echten Kundendaten, Zahlungen oder E-Mails.
- Python mit Flask, Jinja und Gunicorn. Keine Datenbank. Quellcode und JSON-Mock-Daten aus `src/` per ConfigMap schreibgeschützt unter `/app` einbinden. Standardimage `python:3.12-slim` für Init- und App-Container, kein Docker oder eigener Image-Build. Ein Init-Container installiert die Pakete in ein gemeinsames `emptyDir`. Ein Replikat, `Recreate`, ein synchroner Worker und ein NodePort-Service mit automatischer Portvergabe.
- Projektpfad `$HOME/minishop`, Namespace `minishop`. Erzeuge eine echte Kubernetes-Datei `k8s/minishop.yaml` mit mehreren YAML-Dokumenten. Keine Heredocs oder Deployment-Skripte.
- Ablauf ohne Freigaberunden. Zuerst `SPEC.md` für Anforderungen, Plan und Design, dann `STORIES.md` mit Scrum User Stories, anschliessend Umsetzung und Tests.

Erstelle noch keinen Anwendungscode. Melde Projektpfad, Namespace und den nächsten Befehl `/ot-spec-light-plan`.
