"""BF16-LoRA with the standard Transformers Trainer; no Kubernetes or vLLM dependency."""
import gc
import json
import shlex
import shutil
import tempfile
from pathlib import Path

from lora_dataset import rows, require_validated, check_dataset_config, file_hash
from lora_topics import training_row


def prepare_dataset(config, settings, tokenizer):
    from datasets import Dataset
    require_validated(config.dataset_dir)
    check_dataset_config(config)
    result, skipped = [], []
    for row in rows(config.dataset_dir / 'qa_train.jsonl'):
        messages = training_row(row)['messages']
        prompt = tokenizer.apply_chat_template(messages[:-1], tokenize=False,
                 add_generation_prompt=True, **settings['LORA_CHAT_TEMPLATE_KWARGS'])
        prefix = tokenizer(prompt, add_special_tokens=False)['input_ids']
        target = tokenizer(messages[-1]['content'], add_special_tokens=False)['input_ids']
        if not target or tokenizer.eos_token_id is None:
            raise ValueError('Leere Antwort oder fehlendes EOS')
        target = target + [tokenizer.eos_token_id]
        ids = prefix + target
        if len(ids) > settings['LORA_MAX_SEQ_LENGTH']:
            skipped.append({'question_id': row['question_id'], 'tokens': len(ids)})
            continue
        result.append({'input_ids': ids, 'attention_mask': [1]*len(ids),
                       'labels': [-100]*len(prefix) + target})
    if not result:
        raise ValueError('Keine Trainingsbeispiele innerhalb der Sequenzlänge.')
    print(f'{len(result)} Trainingsbeispiele, {len(skipped)} zu lange Beispiele (nicht abgeschnitten).')
    return Dataset.from_list(result), skipped


def save_adapter(config, model, model_id, revision, name, steps, loss, skipped,
                 *, epoch, smoke, dataset_hash, test_hash):
    """Adapter und zugehörige Testfragen gemeinsam veröffentlichen."""
    dest = config.adapter_dir / name
    if dest.exists():
        raise FileExistsError(dest)
    test = config.dataset_dir / 'qa_test.jsonl'
    if (file_hash(config.dataset_dir / 'manifest.json') != dataset_hash
            or file_hash(test) != test_hash):
        raise RuntimeError('Dataset wurde während des Trainings verändert.')
    staging = Path(tempfile.mkdtemp(prefix='.adapter-', dir=config.adapter_dir))
    try:
        model.peft_config['default'].base_model_name_or_path = model_id
        model.peft_config['default'].revision = revision
        model.save_pretrained(staging, safe_serialization=True)
        shutil.copyfile(test, staging / 'evaluation_questions.jsonl')
        if file_hash(staging / 'evaluation_questions.jsonl') != test_hash:
            raise RuntimeError('Testfragen wurden während des Kopierens verändert.')
        manifest = {'model': model_id, 'revision': revision, 'adapter': name,
                    'dataset': config.dataset_version, 'dataset_manifest_sha256': dataset_hash,
                    'evaluation_questions_sha256': test_hash, 'epoch': epoch,
                    'steps': steps, 'training_loss': loss,
                    'skipped_examples': skipped, 'smoke': smoke}
        (staging / 'training_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
        staging.rename(dest)
        return manifest
    finally:
        if staging.exists(): shutil.rmtree(staging)


class EpochProgress:
    """Fortschritt der aktuellen Epoche anzeigen und ganze Epochen protokollieren."""
    def __init__(self, epochs, save_epochs, save):
        self.epochs = epochs
        self.save_epochs = tuple(save_epochs)
        self.save = save
        self.manifests = []
        self.completed = 0
        self.steps = 0
        self.total_loss = 0.0
        self.bar = None

    def begin(self, steps):
        from tqdm.auto import tqdm
        self.close()
        self.bar = tqdm(total=steps, desc=f'Epoche {self.completed + 1}/{self.epochs}',
                        unit='Schritt', leave=False, mininterval=0.5)

    def advance(self):
        if self.bar is not None:
            self.bar.update(1)

    def close(self):
        if self.bar is not None:
            self.bar.close()
            self.bar = None

    def log(self, epoch, steps, logs):
        import math
        if 'loss' not in logs:
            return
        loss = float(logs['loss'])
        if not math.isfinite(loss):
            raise RuntimeError('Ungültiger Trainings-Loss.')
        if epoch is None or not math.isclose(epoch, round(epoch), abs_tol=1e-6):
            return
        epoch = round(epoch)
        if epoch != self.completed + 1 or steps <= self.steps:
            raise RuntimeError(f'Unerwarteter Trainingsstand: Epoche {epoch}, Schritt {steps}')
        self.total_loss += loss * (steps - self.steps)
        self.steps = steps
        self.completed = epoch
        if epoch in self.save_epochs:
            self.manifests.append(self.save(epoch, steps, self.total_loss / steps))
        print(f'Epoche {epoch}/{self.epochs}' + (' – Adapter gespeichert' if epoch in self.save_epochs else ''), flush=True)


def train(config, settings, model_profile, dataset, skipped, revision, *, max_steps=-1, suffix=''):
    import math
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments, DataCollatorForSeq2Seq, set_seed, TrainerCallback
    from transformers.trainer_callback import PrinterCallback
    from peft import LoraConfig, get_peft_model
    import psutil
    smoke = max_steps > 0
    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise RuntimeError('CUDA/BF16 fehlt im LoRA-Kernel.')
    if psutil.virtual_memory().available < 35 * 1024**3:
        raise RuntimeError('Weniger als 35 GiB verfügbar. Andere GPU-Workloads zuerst stoppen.')
    torch.cuda.set_per_process_memory_fraction(settings['LORA_CUDA_MEMORY_FRACTION'], 0)
    name = config.adapter_name + (suffix or '-smoke' if smoke else '')
    names = (name,) if smoke else config.adapter_names
    for dest in (config.adapter_dir / n for n in names):
        if dest.exists():
            raise FileExistsError(f'{dest} existiert; neue LORA_RUN_VERSION wählen oder Adapter archivieren.')
    config.adapter_dir.mkdir(parents=True, exist_ok=True)
    require_validated(config.dataset_dir)
    check_dataset_config(config)
    dataset_hash = file_hash(config.dataset_dir / 'manifest.json')
    test_hash = file_hash(config.dataset_dir / 'qa_test.jsonl')
    set_seed(settings['LORA_SEED'])
    model = trainer = progress = None
    try:
        model_id = model_profile['model']
        tokenizer = AutoTokenizer.from_pretrained(model_id, revision=revision)
        if tokenizer.pad_token_id is None: tokenizer.pad_token = tokenizer.eos_token
        tokenizer.padding_side = 'right'
        model = AutoModelForCausalLM.from_pretrained(model_id, revision=revision,
                    dtype=torch.bfloat16, device_map={'': 0}, attn_implementation='sdpa')
        if getattr(model.config, 'quantization_config', None):
            raise ValueError('Dieser Trainer verwendet ausschliesslich unquantisierte BF16-Modelle.')
        model.config.use_cache = False
        model = get_peft_model(model, LoraConfig(task_type='CAUSAL_LM',
                   r=settings['LORA_RANK'], lora_alpha=settings['LORA_ALPHA'],
                   lora_dropout=settings['LORA_DROPOUT'], target_modules=list(settings['LORA_TARGET_MODULES'])))
        model.print_trainable_parameters()

        def export(epoch, steps, loss):
            return save_adapter(config, model, model_id, revision, config.epoch_adapter_name(epoch),
                                steps, loss, skipped, epoch=epoch, smoke=False,
                                dataset_hash=dataset_hash, test_hash=test_hash)

        progress = EpochProgress(config.epochs, config.save_epochs, export)

        class EpochCallback(TrainerCallback):
            def on_epoch_begin(self, args, state, control, train_dataloader=None, **kwargs):
                if not smoke and state.is_world_process_zero:
                    progress.begin(math.ceil(len(train_dataloader) / args.gradient_accumulation_steps))

            def on_step_end(self, args, state, control, **kwargs):
                progress.advance()

            def on_epoch_end(self, args, state, control, **kwargs):
                progress.close()

            def on_log(self, args, state, control, logs=None, **kwargs):
                if not smoke and state.is_world_process_zero:
                    progress.log(state.epoch, state.global_step, logs or {})

        args = TrainingArguments(output_dir=str(config.root/'checkpoints'/name),
                   per_device_train_batch_size=settings['LORA_BATCH_SIZE'],
                   num_train_epochs=config.epochs, max_steps=max_steps,
                   learning_rate=settings['LORA_LEARNING_RATE'], seed=settings['LORA_SEED'],
                   bf16=True, gradient_checkpointing=True,
                   gradient_checkpointing_kwargs={'use_reentrant': False},
                   optim='adamw_torch', logging_strategy='epoch', logging_nan_inf_filter=False,
                   disable_tqdm=True, save_strategy='no', report_to=[],
                   dataloader_num_workers=0)
        callback = EpochCallback()
        trainer = Trainer(model=model, args=args, train_dataset=dataset,
                   data_collator=DataCollatorForSeq2Seq(tokenizer, padding=True, label_pad_token_id=-100),
                   processing_class=tokenizer, callbacks=[callback])
        trainer.remove_callback(PrinterCallback)
        try:
            result = trainer.train()
        finally:
            progress.close()
        if not math.isfinite(result.training_loss) or result.global_step < 1:
            raise RuntimeError('Training ohne gültigen Loss oder Optimierungsschritt.')
        if smoke:
            manifest = save_adapter(config, model, model_id, revision, name,
                        result.global_step, result.training_loss, skipped,
                        epoch=None, smoke=True, dataset_hash=dataset_hash, test_hash=test_hash)
            print(f'Smoke-Test: {result.global_step} Schritte – Adapter gespeichert', flush=True)
            return manifest
        if (progress.completed != config.epochs or progress.steps != result.global_step
                or tuple(m['epoch'] for m in progress.manifests) != config.save_epochs):
            raise RuntimeError('Training unvollständig; vorhandene Adapter wurden nicht überschrieben.')
        return progress.manifests
    finally:
        del progress, trainer, model
        gc.collect()
        torch.cuda.empty_cache()


def helm_uninstall_command(profile):
    return shlex.join(['helm', 'uninstall', profile + '-lora', '-n', Path(__file__).resolve().parents[2].name])


def helm_command(profile, manifests, rank):
    # Ein Release für Basis und alle Adapter; keine Helm-Aufrufe aus dem Notebook.
    if isinstance(manifests, dict):
        manifests = [manifests]
    manifests = list(manifests)
    if not manifests or len({(m['model'], m['revision']) for m in manifests}) != 1:
        raise ValueError('Adapter müssen dasselbe Basismodell und dieselbe Revision verwenden.')
    names = [m['adapter'] for m in manifests]
    if len(set(names)) != len(names):
        raise ValueError('Doppelte Adapternamen.')
    args = ['helm', 'upgrade', '--install', profile+'-lora', './helm/llm', '-n', Path(__file__).resolve().parents[2].name, '--create-namespace',
            '-f', 'config/config.yaml', '-f', f'helm/llm/models/{profile}.yaml', '-f', f'helm/llm/models/{profile}-lora.yaml',
            '--set', 'lora.enabled=true', '--set', f'lora.maxLoras={len(names)}',
            '--set', f'lora.maxRank={rank}', '--set-string', f'revision={manifests[0]["revision"]}']
    for i, name in enumerate(names):
        args.extend(['--set-string', f'lora.adapters[{i}].name={name}',
                     '--set-string', f'lora.adapters[{i}].path=adapters/{name}'])
    return shlex.join(args)
