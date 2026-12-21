"""Gemeinsame Konfiguration für Dataset und Training."""
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import os, re, runpy

SYSTEM_PROMPT = ('Antworte in Schweizer Hochdeutsch. Unterscheide Wissen und Vermutungen. '
                 'Wenn Angaben fehlen, sage es. Nenne bekannte Originalquellen mit ihrem Dateipfad. Erfinde keine Quellen oder exakten Fakten.')

@dataclass(frozen=True)
class LoraConfig:
    root: Path
    scopes: tuple
    dataset_version: str
    run_version: str
    epochs: int = 20
    batch_size: int = 1
    seed: int = 42
    test_fraction: float = .2
    include_unverified: bool = False

    save_epochs: tuple = (1, 5, 10, 20)

    @property
    def dataset_dir(self): return self.root / 'datasets' / self.dataset_version
    @property
    def adapter_dir(self): return self.root / 'adapters'
    @property
    def adapter_name(self): return 'kb-' + self.run_version

    def epoch_adapter_name(self, epoch):
        return f'{self.adapter_name}-epoch-{epoch:02d}'

    @property
    def adapter_names(self):
        return tuple(self.epoch_adapter_name(epoch) for epoch in self.save_epochs)

    @property
    def previous_adapter(self):
        for name in (*reversed(self.adapter_names), self.adapter_name):
            path = self.adapter_dir / name
            if (path / 'training_manifest.json').is_file():
                return path
        return self.adapter_dir / self.adapter_name


def load_lora_config(path=None, *, values=None):
    if values is None:
        values = runpy.run_path(str(path or os.getenv('LORA_CONFIG', Path(__file__).resolve().parents[1] / 'config/lora_config.py')))
    scopes = values['LORA_SCOPES']
    if not isinstance(scopes, (tuple, list)) or not scopes:
        raise ValueError('LORA_SCOPES: nicht leere Liste erforderlich')
    scopes = tuple(dict.fromkeys(s.strip() for s in scopes))
    if any(not s or s.startswith('/') or '..' in PurePosixPath(s).parts or s == '.' or str(PurePosixPath(s)) != s for s in scopes):
        raise ValueError('LORA_SCOPES: relative KB-Pfade erforderlich')
    for key in ('LORA_DATASET_VERSION', 'LORA_RUN_VERSION'):
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,100}', values[key]):
            raise ValueError(f'Ungültig: {key}')
    epochs = values['LORA_EPOCHS']
    save_epochs = tuple(values['LORA_SAVE_EPOCHS'])
    if (type(epochs) is not int or epochs < 1 or not save_epochs
            or any(type(e) is not int or e < 1 for e in save_epochs)
            or tuple(sorted(set(save_epochs))) != save_epochs or save_epochs[-1] != epochs):
        raise ValueError('LORA_SAVE_EPOCHS: aufsteigende, eindeutige Epochen bis LORA_EPOCHS erforderlich')
    return LoraConfig(Path(values['LORA_ROOT']), scopes, values['LORA_DATASET_VERSION'],
                      values['LORA_RUN_VERSION'], epochs, values['LORA_BATCH_SIZE'],
                      seed=values['LORA_SEED'], save_epochs=save_epochs)
