"""LoRA-Feintuning; gemeinsame Pfade und Kategorien aus config.py."""
from pathlib import Path
import os

import runpy

_kb = runpy.run_path(str(Path(__file__).resolve().with_name('config.py')))
LORA_ROOT = _kb['OUTPUT_ROOT'] / 'lora'
# Alle konfigurierten RAG-Kategorien, keine zweite Repository-Liste.
LORA_SCOPES = _kb['SOURCE_DIRS']

LORA_DATASET_VERSION = 'v12'
LORA_MODEL_PROFILE = 'qwen3-8b'
LORA_RUN_VERSION = LORA_DATASET_VERSION + '-' + LORA_MODEL_PROFILE

LORA_RANK = 8
LORA_ALPHA = 16
LORA_DROPOUT = 0.05
LORA_TARGET_MODULES = ('q_proj', 'v_proj')
LORA_MAX_SEQ_LENGTH = 3072
LORA_BATCH_SIZE = 1
LORA_EPOCHS = 20
LORA_SAVE_EPOCHS = (1, 5, 10, 20)
LORA_LEARNING_RATE = 2e-4
LORA_SEED = 42
LORA_CUDA_MEMORY_FRACTION = 0.60
LORA_CHAT_TEMPLATE_KWARGS = {'enable_thinking': False}

LORA_API_URL = f'http://{LORA_MODEL_PROFILE}-lora:8000/v1'
LORA_API_KEY = os.getenv('LORA_API_KEY', 'EMPTY')
LORA_EVALUATION_LIMIT = 20
LORA_EVALUATION_MAX_TOKENS = 1024
LORA_BENCHMARK_USERS = [1, 10, 40]
LORA_BENCHMARK_ROUNDS = 3
LORA_BENCHMARK_MAX_TOKENS = 256
