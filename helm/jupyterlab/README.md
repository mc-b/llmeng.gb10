# jupyterlab

Installation und Konfiguration siehe [README.md](../../README.md). Die Einstellungen stehen in `values.yaml`; `helm show values ./helm/jupyterlab` zeigt alle Standardwerte. Für jede Installation und jedes Upgrade `-f config/config.yaml` übergeben (vom Projekt-Checkout aus). Die HostPath-Verzeichnisse ergeben sich aus den gemeinsamen Basispfaden und dem Release-Namespace.


## Kernel

Der Start richtet `Python (llmeng)` in `~/.venvs/llmeng` ein. Der Standardkernel bleibt unverändert. Die Notebooks sind auf den llmeng-Kernel eingestellt. `requirements.txt` und `install-kernel.sh` werden auch von `jupyter-lab.sh` verwendet. Ohne sichtbare NVIDIA-GPU installiert das Skript CPU-PyTorch; mit GPU verwendet es PyPI oder den über `jupyter.torchIndex` gesetzten Index. CUDA wird angezeigt, ist aber keine Startvoraussetzung.

Die Standardwerte des Charts sind weiterhin für den GB10 mit GPU konfiguriert. Für einen Kubernetes-Knoten ohne GPU müssen `nodeSelector` und die GPU-Ressourcen in eigenen Helm-Werten entfernt und das Chart damit installiert werden.

## Native JupyterLab-Installation

`jupyter-lab.sh` aus diesem Checkout als Benutzer `ubuntu` starten. Das Skript benötigt die Dateien unter `helm/jupyterlab/files` aus demselben Checkout. Bei einem anderen Startverzeichnis kann `LLMENG_SOURCE_DIR` auf das Repository gesetzt werden. Beispiel:

```bash
LLMENG_SOURCE_DIR="$PWD" bash ./jupyter-lab.sh
```

Wird das Skript über eine Pipe gestartet, muss `LLMENG_SOURCE_DIR` auf einen vorhandenen Checkout zeigen. `TORCH_INDEX` kann bei Bedarf einen passenden PyTorch-Wheel-Index vorgeben. Der bestehende `ai`-Kernel wird wie bisher eingerichtet; `SKIP_LIBRARIES=true` überspringt nur diesen, nicht den llmeng-Kernel. Die Installation von Qdrant, WebUI und den Projektdateien ist noch nicht Bestandteil dieses Schritts.

Bei externen Quellen aus `sources.yaml` den Chart mit `-f config/config.yaml -f config/sources.yaml` installieren bzw. aktualisieren, damit die angegebenen Verzeichnisse read-only gemountet werden.
