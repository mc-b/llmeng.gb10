"""Einstellungen für die Knowledge Base."""
from pathlib import Path
import os
import json
import sys
import yaml
import runpy

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_instance = runpy.run_path(str(PROJECT_ROOT / 'config/instance.py'))
_shared = _instance['load_shared'](PROJECT_ROOT)
DATA_ROOT = PROJECT_ROOT.parent
NAMESPACE = DATA_ROOT.name
_expected_data, _expected_project = _instance['instance_paths'](NAMESPACE, _shared)
if PROJECT_ROOT != _expected_project:
    raise ValueError(f'Projekt-Checkout muss unter {_expected_project} liegen (aktuell: {PROJECT_ROOT})')
if os.getenv('POD_NAMESPACE', NAMESPACE) != NAMESPACE:
    raise ValueError('Kubernetes-Namespace stimmt nicht mit dem Projektpfad überein')
KB_ROOT = DATA_ROOT / 'kb'
OUTPUT_ROOT = DATA_ROOT / 'kb-output'

if str(PROJECT_ROOT / 'lib') not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / 'lib'))
from repositories import load_source_config
REPOSITORIES, SOURCE_GROUPS, WEBSITES, REPOSITORY_OPTIONS = load_source_config(PROJECT_ROOT / 'config/sources.yaml', with_options=True)
# Git-Gruppen bilden je eine Kategorie. Jede Webseite hat ein eigenes Verzeichnis.
SOURCE_DIRS = tuple(dict.fromkeys(path.split('/')[0] for path in REPOSITORIES)) + tuple(WEBSITES)
QDRANT_URL = _shared['qdrant']['url']
QDRANT_API_KEY = os.getenv('QDRANT_API_KEY') or None
QDRANT_COLLECTION = _shared['qdrant']['collection']
DENSE_NAME = _shared['qdrant']['dense']
SPARSE_NAME = _shared['qdrant']['sparse']
EMBED_MODEL = _shared['embedding']['model']
BM25_MODEL = _shared['embedding']['bm25']
CODE_LANGUAGES = {
    '.py': 'python',
    '.java': 'java',
    '.js': 'javascript', '.mjs': 'javascript', '.cjs': 'javascript', '.jsx': 'javascript',
    '.ts': 'typescript', '.tsx': 'tsx',
    '.go': 'go',
}

CHUNK_CHARS = 3400
CHUNK_OVERLAP = 320
EMBED_BATCH_SIZE = 16
UPSERT_BATCH_SIZE = 64
LOG_EVERY = 10
PDF_TEXT_TABLE_STRUCTURE = False  # Docling-Tabellenerkennung, langsam!
PDF_TABLE_CLEANUP = True        # Abstände und Trennstriche in PDF-Tabellen bereinigen
TEXT_CLEANUP = True             # Bildplatzhalter und überzählige Leerzeilen entfernen
PDF_NOISE_CLEANUP = True       # Leere Überschriften und Punktreihen bereinigen


LLM_PROFILE = _shared['llm']['profile']
with (PROJECT_ROOT / 'helm/llm/models' / (LLM_PROFILE + '.yaml')).open() as _file:
    _model = yaml.safe_load(_file)
OPENAI_MODEL = _model.get('servedModelName') or _model['model']
OPENAI_BASE_URL = _shared['llm']['url']
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', 'EMPTY')
OPEN_WEBUI_URL = _shared['openWebUIUrl']
OPEN_WEBUI_API_KEY = os.getenv('OPEN_WEBUI_API_KEY', '')

# Notebook-/Bilderkennungs-Aufrufe deaktivieren Thinking unabhängig vom Helm-Default.
_model_args = _model.get('args', [])
_reasoning_parser = (_model_args[_model_args.index('--reasoning-parser') + 1]
                     if '--reasoning-parser' in _model_args else None)
_notebook_thinking = (
    {'enable_thinking': False}
    if _reasoning_parser in ('qwen3', 'qwen4', 'gemma4', 'nemotron_v3')
    else {'reasoning_effort': 'none'} if _reasoning_parser == 'inkling' else {}
)
CHAT_TEMPLATE_KWARGS = json.loads(os.getenv(
    'CHAT_TEMPLATE_KWARGS', json.dumps(_notebook_thinking)
))
RAG_TOP_K = 6
IMAGE_SOURCE_DIRS = ()
IMAGE_EXCLUDE_NAMES = ('folder.jpg', 'thumbs.db')
IMAGE_ALIASES = {}
CAPTION_GLOB = '*caption*.txt'
VISION_ENABLED = True
VISION_MODEL = OPENAI_MODEL
VISION_URL = OPENAI_BASE_URL
VISION_MAX_SIZE = 896
VISION_TIMEOUT = 600

# Technische Bild- und PDF-Aufbereitung (auch für MOBA).
IMAGE_THUMBNAIL_SIZE = 480
PDF_PAGE_SIZE = 2400
PDF_ENGINE = 'hybrid'
PDF_DEVICE = 'auto'
PDF_DOCLING_TABLE_MODE = 'fast'
PDF_OCR_LANGUAGES = ('deu', 'eng')
PDF_OCR_DPI = 300
PDF_GRID_DETECTION = True
PDF_EXTRACT_IMAGES = True  # zusätzliches Opt-in je Repository: sources.yaml/pdf_images
PDF_IMAGE_MAX_SIZE = 4000
PDF_BATCH_SIZE = 8
PDF_BATCH_TIMEOUT = 180
PDF_OCR_TIMEOUT = 45
PDF_NUM_THREADS = 8
PDF_PAGE_CACHE = True
PDF_MIN_OCR_CONFIDENCE = 65
PDF_MIN_IMAGE_AREA = 0.008
PDF_NATIVE_MIN_CHARS = 80

# Erkennung von Fahrzeugtabellen und deren OCR-/Vision-Verarbeitung.
TABLE_DETECTOR_MODEL = 'microsoft/table-transformer-detection'
TABLE_MAX_SIDE = 1200
TABLE_MIN_LIGHT = 0.40
TABLE_DETECTOR_DEVICE = 'auto'
TABLE_DETECTOR_THRESHOLD = 0.85
TABLE_DETECTOR_BATCH = 4
TABLE_MIN_ROWS = 3
TABLE_MIN_COLS = 4
TABLE_MIN_GRID_AREA = 0.04
TABLE_VISION_WORKERS = 2
TABLE_VISION_MAX_SIDE = 2600
TABLE_VISION_MAX_TOKENS = 8192
