---
command: /ot-coding-webshop
name: 'Open Terminal - Erstellen eines WebShop aus verschiedenen Microservices'
type: action
scope: coding
---
Erstelle eine einfache Webapplikation für ein Autohaus und stelle sie auf meinem Kubernetes-Cluster bereit.

Die Anwendung besteht aus drei unabhängigen Python-Services:

- **Customer:** Kundendaten
- **Catalog:** Fahrzeuge und Autozubehör
- **Order:** Bestellungen

Jeder Service stellt seine Daten als Webseite und über eine REST-API bereit:

| Service | Webseite | REST-API |
|---|---|---|
| Customer | `/customer/` | `/customer/api` |
| Catalog | `/catalog/` | `/catalog/api` |
| Order | `/order/` | `/order/api` |

Füge passende Beispieldaten hinzu. Bestellungen sollen Kunden und Produkte referenzieren. Gestalte die Webseiten einfach und übersichtlich.

**Kubernetes-Bereitstellung:**

- Verwende einen separaten Namespace namens `autoshop`.
- Verwende ein bestehendes, öffentlich verfügbares Python-Container-Image. Baue keine eigenen Images und setze kein lokal installiertes Docker voraus.
- Speichere den Python-Code in ConfigMaps und binde ihn in die jeweiligen Container ein.
- Verwende möglichst nur die Python-Standardbibliothek, damit zur Laufzeit keine zusätzlichen Pakete installiert werden müssen.
- Jeder Service soll im Container auf `0.0.0.0:8080` lauschen und über einen eigenen Kubernetes-Service vom Typ **NodePort** erreichbar sein. Prüfe, welche NodePorts verfügbar sind, bevor du sie festlegst.
- Stelle alle Kubernetes-Ressourcen mit direkt ausführbaren Befehlen im Format `kubectl apply -f - <<EOF … EOF` bereit.
- Prüfe nach der Bereitstellung den Zustand der Pods und teste die Webseiten sowie die APIs. Falls ein Zugriff auf den Cluster oder auf die NodePorts nicht möglich ist, dokumentiere, was geprüft werden konnte und was noch offen ist.

Erstelle eine kurze Anleitung mit den Anklickbaren Zugriffsadressen, Testbefehlen und dem Vorgehen zum Entfernen des Namespace. 
