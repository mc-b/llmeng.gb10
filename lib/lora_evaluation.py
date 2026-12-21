"""API-only quality evaluation and benchmark helpers."""
import json
import time
from difflib import SequenceMatcher
from lora_dataset import rows, file_hash


def adapter_test(config, name):
    directory = config.adapter_dir / name
    manifest = json.loads((directory/'training_manifest.json').read_text())
    path = directory/'evaluation_questions.jsonl'
    if file_hash(path) != manifest['evaluation_questions_sha256']:
        raise ValueError('Testdaten wurden seit dem Training verändert.')
    return manifest, list(rows(path))


def adapter_tests(config, model_id):
    """Alle Epochen müssen auf derselben Revision und denselben Testfragen basieren."""
    manifests = []
    reference = None
    test = None
    for epoch, name in zip(config.save_epochs, config.adapter_names):
        manifest, current_test = adapter_test(config, name)
        if (manifest['model'] != model_id or manifest['adapter'] != name
                or manifest.get('epoch') != epoch or manifest.get('smoke')):
            raise ValueError(f'Adapter passt nicht zur Konfiguration: {name}')
        signature = tuple(manifest[k] for k in ('model', 'revision', 'dataset',
                          'dataset_manifest_sha256', 'evaluation_questions_sha256'))
        if reference is None:
            reference, test = signature, current_test
        elif signature != reference:
            raise ValueError('Adapter verwenden unterschiedliche Modellrevisionen oder Datasets.')
        manifests.append(manifest)
    return manifests, test


def api_models(settings, base, adapters):
    from openai import OpenAI
    url = settings['LORA_API_URL'].rstrip('/')
    if not url.endswith('/v1'):
        raise ValueError('LORA_API_URL in config/lora_config.py inklusive /v1 setzen.')
    client = OpenAI(base_url=url, api_key=settings['LORA_API_KEY'], timeout=180, max_retries=0)
    available = {m.id for m in client.models.list().data}
    if isinstance(adapters, str): adapters = [adapters]
    missing = {base, *adapters} - available
    if missing: raise ValueError(f'Nicht bereitgestellte Modelle: {missing}; /v1/models: {available}')
    return client


def evaluate(client, models, test, settings):
    from lora_topics import training_row
    output = []
    for row in test:
        messages = training_row(row)['messages']
        reference = messages[-1]['content']
        for model in models:
            start = time.perf_counter()
            r = client.chat.completions.create(model=model, messages=messages[:-1],
                max_tokens=settings['LORA_EVALUATION_MAX_TOKENS'], temperature=0.0,
                extra_body={'chat_template_kwargs': settings['LORA_CHAT_TEMPLATE_KWARGS']})
            answer = r.choices[0].message.content or ''
            output.append({'question_id': row['question_id'], 'question': messages[-2]['content'],
                'model': model, 'reference': reference, 'answer': answer,
                'text_similarity': SequenceMatcher(None, reference, answer, autojunk=False).ratio(),
                'finish_reason': r.choices[0].finish_reason, 'seconds': time.perf_counter()-start})
    return output


async def benchmark(client, models, settings, messages):
    import asyncio
    import pandas as pd
    import httpx
    url = str(client.base_url).rstrip('/') + '/chat/completions'
    headers = {'Authorization': 'Bearer '+settings['LORA_API_KEY']}
    timeout = httpx.Timeout(180)
    raw, summaries = [], []
    async with httpx.AsyncClient(timeout=timeout, limits=httpx.Limits(max_connections=100)) as http:
        async def request(model, user, round_no):
            start = time.perf_counter(); first = None; tokens = None; finish = None; error = None
            try:
                async with http.stream('POST', url, headers=headers, json={
                     'model': model, 'messages': messages, 'temperature': 0,
                     'max_tokens': settings['LORA_BENCHMARK_MAX_TOKENS'], 'stream': True,
                     'stream_options': {'include_usage': True},
                     'chat_template_kwargs': settings['LORA_CHAT_TEMPLATE_KWARGS']}) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith('data: '): continue
                        if line[6:] == '[DONE]': break
                        event = json.loads(line[6:])
                        if event.get('usage'): tokens = event['usage']['completion_tokens']
                        for choice in event.get('choices', []):
                            if choice.get('finish_reason'): finish = choice['finish_reason']
                            if first is None and choice.get('delta', {}).get('content'): first = time.perf_counter()
                if first is None or tokens is None or finish is None: raise ValueError('Unvollständiger Stream')
            except Exception as exc: error = str(exc)
            return {'model': model, 'user': user, 'round': round_no,
                    'ttft': first-start if first else None, 'seconds': time.perf_counter()-start,
                    'tokens': tokens, 'finish_reason': finish, 'error': error}
        for model in models:
            warmup = await request(model, 0, 0)
            if warmup['error']: raise RuntimeError(f'Warmup {model}: {warmup["error"]}')
            for users in settings['LORA_BENCHMARK_USERS']:
                for round_no in range(1, settings['LORA_BENCHMARK_ROUNDS']+1):
                    start = time.perf_counter()
                    batch = await asyncio.gather(*(request(model, u, round_no) for u in range(users)))
                    wall = time.perf_counter()-start
                    for r in batch: r['users'] = users
                    raw.extend(batch)
                    good = [r for r in batch if r['error'] is None]
                    summaries.append({'model': model, 'users': users, 'round': round_no,
                        'successful': len(good), 'errors': users-len(good),
                        'ttft_p95': pd.Series([r['ttft'] for r in good], dtype=float).quantile(.95),
                        'seconds_p95': pd.Series([r['seconds'] for r in good], dtype=float).quantile(.95),
                        'output_tokens_per_second': sum(r['tokens'] for r in good)/wall if len(good)==users else None})
                    print(summaries[-1])
    return raw, summaries
