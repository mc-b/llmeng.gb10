"""Autoshop-Unterrichtsversuch für Notebook 15."""
import lora_autoshop_rag as rag
import math
import gc
import hashlib
import json
import random
import re
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

import pandas as pd
import yaml
from IPython.display import display
from lora_dataset import file_hash, save_json, rows
from lora_training import helm_command, save_adapter

QUESTIONS = [
    (1, 'Welche Microservices enthält das Backoffice des Autoshop-MS?',
     'Welche beiden Dienste gehören im Autoshop-MS zum Repository backoffice?',
     'Welche Dienste des Autoshop-MS müsste ich für Rechnungstellung und Versand anpassen?'),
    (2, 'Welche Komponente enthält das Management-Repository des Autoshop-MS?',
     'Welcher Microservice ist im Autoshop-MS unter management implementiert?',
     'Welcher Dienst des Autoshop-MS bereitet Kundenstatistiken auf?'),
    (3, 'Welche Python-Funktion in shop/order/order_service.py des Autoshop-MS verarbeitet GET /order/api und liefert alle Bestellungen?',
     'Wie heisst die Flask-Funktion in order_service.py, die im Autoshop-MS die gesamte Bestellliste zurückgibt?',
     'Bei welcher Python-Funktion im Autoshop-MS setze ich einen Breakpoint, wenn Flask GET /order/api empfängt?'),
    (7, 'Wie heisst im Autoshop-MS die Funktion zum Abrufen eines Kundennamens?',
     'Welche Funktion ermittelt im Order-Service des Autoshop-MS den Namen eines Kunden?',
     'Welche Hilfsfunktion des Autoshop-MS verwendet get_order_by_id für das Feld customer_name?'),
    (8, 'Welche Umgebungsvariable bestimmt den Webshop-Präfix im Autoshop-MS?',
     'Wie heisst die Umgebungsvariable für das URL-Präfix des Autoshop-MS-Webshops?',
     'Welche Umgebungsvariable liest der Reverse-Proxy im Autoshop-MS für die Variable PREFIX?'),
]


def training_options(project, settings):
    from lora_config import load_lora_config
    cfg = load_lora_config(values=settings)
    profile = settings['LORA_MODEL_PROFILE']
    model = yaml.safe_load((project/'helm/llm/models'/f'{profile}.yaml').read_text())
    options = SimpleNamespace(
        profile=profile, model=model['model'], served=model.get('servedModelName') or model['model'],
        checkpoints=(0,*cfg.save_epochs), epochs=cfg.epochs, batch_size=cfg.batch_size,
        seed=cfg.seed, lr=settings['LORA_LEARNING_RATE'], rank=settings['LORA_RANK'],
        alpha=settings['LORA_ALPHA'], dropout=settings['LORA_DROPOUT'],
        modules=list(settings['LORA_TARGET_MODULES']), memory=settings['LORA_CUDA_MEMORY_FRACTION'],
        seq_length=settings['LORA_MAX_SEQ_LENGTH'], template=dict(settings['LORA_CHAT_TEMPLATE_KWARGS']),
        max_tokens=settings.get('LORA_AUTOSHOP_MAX_TOKENS',20))
    if not (options.batch_size>0 and options.rank>0 and options.alpha>0 and options.lr>0
            and 0 <= options.dropout < 1 and 0 < options.memory <= 1 and options.modules
            and 0 < options.max_tokens <= options.seq_length):
        raise ValueError('Trainingswerte in config/lora_config.py prüfen.')
    return options


def show_questions(project):
    settings, config, root = rag.configuration(project)
    opts=training_options(project,settings)
    print('Trainingsmodell',opts.model)
    print('Speichern nach den Epochen',*opts.checkpoints[1:])
    print('Fragen je Lernschritt',opts.batch_size,'· Lernrate',opts.lr)
    print(f'Beim Lernen zufällig ausgeblendeter Anteil (Dropout) {opts.dropout:.1%}')
    print('Autoshop-MS', root)
    print('Fragen an', config.LLM_PROFILE, config.OPENAI_BASE_URL, config.OPENAI_MODEL)
    print('Quellen aus', config.QDRANT_URL, config.QDRANT_COLLECTION)
    print('Suchmodelle', config.DENSE_NAME, config.EMBED_MODEL, '·', config.SPARSE_NAME, config.BM25_MODEL)
    with pd.option_context('display.max_colwidth',None):
        display(pd.DataFrame([q[:2] for q in QUESTIONS],columns=['Nr.','Trainingsfrage']).set_index('Nr.'))


def prepare(project):
    start=monotonic()
    settings,config,root=rag.configuration(project)
    opts=training_options(project,settings)
    refs=rag.generate(config,root,QUESTIONS)
    gc.collect()
    name='kb-autoshop-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    base=settings['LORA_ROOT']
    folder=base/'experiments'/name
    folder.mkdir(parents=True,exist_ok=False)
    hashes={}
    seen=set()
    for col,split in enumerate(('train','test','transfer'),1):
        path=folder/f'qa_{split}.jsonl'
        with path.open('w',encoding='utf-8') as f:
            for entry in QUESTIONS:
                nr,q=entry[0],entry[col]
                answer=refs[nr]['reference_answer']
                key=' '.join(re.findall(r'\w+',q.casefold()))
                if key in seen:
                    raise ValueError('Doppelte Frage '+q)
                seen.add(key)
                item=dict(kind='topic',topic='/autoshop-ms',scope='autoshop-ms',number=nr,
                          question_id=f'autoshop-{nr}-{split}',fact_id=f'autoshop-{nr}',
                          question=q,reference_answer=answer,sources=refs[nr]['sources'],
                          messages=[dict(role='user',content=q),dict(role='assistant',content=answer)])
                print(json.dumps(item,ensure_ascii=False),file=f)
        hashes[path.name]=file_hash(path)
    save_json(folder/'manifest.json',dict(source=str(root),files=hashes,model=opts.model,
              teacher=rag.describe(config),source_hashes={rag.FILES[i]:v['file_sha256'] for i,v in refs.items()},
              training=vars(opts)))
    table = [(nr,q,refs[nr]['reference_answer'],refs[nr]['sources'][0]['path']) for nr,q,*_ in QUESTIONS]
    with pd.option_context('display.max_colwidth',None,'display.max_columns',None):
        display(pd.DataFrame(table,columns=['Nr.','Trainingsfrage','Sollantwort','Quelle']).set_index('Nr.'))
    from IPython.display import HTML
    from html import escape
    for nr,ref in refs.items():
        body=''.join(f"<pre>{escape(src['excerpt'])}</pre>" for src in ref['sources'])
        display(HTML(f'<details><summary>Frage {nr} · Quellen aus Qdrant</summary>{body}</details>'))
    print('Dataset',folder)
    return SimpleNamespace(project=project,folder=folder,opts=opts,settings=settings,root=root,
                           prep=monotonic()-start,sha=file_hash(folder/'manifest.json'))


def checked_data(run):
    folder=run.folder
    if file_hash(folder/'manifest.json')!=run.sha:
        raise ValueError('Manifest geändert. Dataset neu erzeugen.')
    manifest=json.loads((folder/'manifest.json').read_text())
    if manifest['training']!=json.loads(json.dumps(vars(run.opts))):
        raise ValueError('Trainingsparameter geändert. Schritt 2 wiederholen.')
    for name,sha in manifest['files'].items():
        if file_hash(folder/name)!=sha:
            raise ValueError('Geänderte Datei '+name)
    for path,sha in manifest['source_hashes'].items():
        if file_hash(run.root/path)!=sha:
            raise ValueError('Autoshop-Quelle geändert. Schritt 2 wiederholen.')
    result=[]
    for split in ('train','test','transfer'):
        items=list(rows(folder/f'qa_{split}.jsonl'))
        if [r['number'] for r in items]!=[q[0] for q in QUESTIONS]:
            raise ValueError('Autoshop-Belege geändert. Dataset neu erzeugen.')
        for r in items:
            rag.validate(r['number'],r['reference_answer'],r['sources'],run.root)
        result.append(items)
    return result


def train(run):
    opts=run.opts
    start=monotonic()
    import torch
    import torch.nn.functional as F
    from transformers import AutoModelForCausalLM, AutoConfig, AutoTokenizer, set_seed
    from peft import LoraConfig, get_peft_model, get_peft_model_state_dict
    from safetensors.torch import load_file
    folder=run.folder
    run_name=folder.name
    cfg=SimpleNamespace(adapter_dir=run.settings['LORA_ROOT']/'adapters',
                        dataset_dir=folder,dataset_version=run_name)
    cfg.adapter_dir.mkdir(parents=True,exist_ok=True)
    if any(cfg.adapter_dir.glob(run_name+'-epoch-*')):
        raise FileExistsError('Adapter vorhanden. Für einen neuen Lauf Schritt 2 wiederholen.')
    data=checked_data(run)
    dataset_hash=run.sha
    test_hash=file_hash(folder/'qa_test.jsonl')
    revision=getattr(AutoConfig.from_pretrained(opts.model,local_files_only=True),'_commit_hash',None)
    if not revision:
        raise ValueError(f'{opts.model} im lokalen Modellcache prüfen.')
    tokenizer=AutoTokenizer.from_pretrained(opts.model,revision=revision,local_files_only=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token=tokenizer.eos_token
    def encode(r):
        prefix=tokenizer.apply_chat_template(r['messages'][:1],tokenize=True,
                       add_generation_prompt=True,return_dict=False,**opts.template)
        target=tokenizer(r['reference_answer'],add_special_tokens=False)['input_ids']+[tokenizer.eos_token_id]
        if len(prefix)+max(len(target),opts.max_tokens)>opts.seq_length:
            raise ValueError('LORA_MAX_SEQ_LENGTH ist zu klein für diese Frage.')
        if len(target)>opts.max_tokens:
            raise ValueError('Sollantwort zu lang für den Vergleich. Schritt 2 prüfen.')
        return dict(raw=r,input_ids=prefix+target,labels=[-100]*len(prefix)+target,
                    question=r['question'],answer=r['reference_answer'])
    TRAIN,VALID,TRANSFER=([encode(r) for r in part] for part in data)
    PREP_SECONDS=run.prep+monotonic()-start
    exports=[]
    def export(model,row):
        epoch=row['epoch']
        name=f'{run_name}-epoch-{epoch:02d}'
        info=save_adapter(cfg,model,opts.model,revision,name,row['steps'],row['train_loss'],[],
                          epoch=epoch,smoke=False,dataset_hash=dataset_hash,test_hash=test_hash)
        path=cfg.adapter_dir/name
        saved=load_file(str(path/'adapter_model.safetensors'),device='cpu')
        live=get_peft_model_state_dict(model)
        if saved.keys()!=live.keys() or any(not torch.equal(saved[k],live[k].detach().cpu()) for k in saved):
            raise RuntimeError(f'Fehler bei Gewichtskontrolle {path}')
        row['adapter']=name
        row['file_sha256']=file_hash(path/'adapter_model.safetensors')
        exports.append(info)


    def collate(items, device):
        length = max(len(item['input_ids']) for item in items)
        ids, masks, labels = [], [], []
        for item in items:
            pad = length-len(item['input_ids'])
            ids.append(item['input_ids']+[tokenizer.pad_token_id]*pad)
            masks.append([1]*len(item['input_ids'])+[0]*pad)
            labels.append(item['labels']+[-100]*pad)
        return {name:torch.tensor(value,device=device,dtype=torch.long) for name,value in
                [('input_ids',ids),('attention_mask',masks),('labels',labels)]}

    def tensor_bytes(tensor):
        # Rohbytes: funktioniert auch für BF16, ohne Umwandlung der Gewichte.
        return tensor.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes()

    def adapter_sha(model):
        h = hashlib.sha256()
        for name,param in sorted(model.named_parameters()):
            if param.requires_grad:
                h.update(name.encode())
                h.update(tensor_bytes(param))
        return h.hexdigest()

    def effective_delta_norm(model):
        # ||B A||_F² = tr((B^T B)(A A^T)): keine grossen Delta-Matrizen materialisieren.
        squared = []
        with torch.no_grad():
            for layer in model.modules():
                if hasattr(layer,'lora_A') and 'default' in layer.lora_A:
                    A = layer.lora_A['default'].weight.float()
                    B = layer.lora_B['default'].weight.float()
                    gram_a, gram_b = A @ A.T, B.T @ B
                    squared.append((gram_a * gram_b.T).sum() * float(layer.scaling['default'])**2)
        if not squared:
            raise RuntimeError('Keine LoRA-Projektionen gefunden.')
        return math.sqrt(max(0.,torch.stack(squared).sum().item()))

    def run_experiment():
        start = monotonic() - PREP_SECONDS
        live=LiveAnswers(opts.epochs)
        history, final_examples = [], []
        steps, completed = 0, 0
        model = optimizer = None
        rng = random.Random(opts.seed)

        def measure(items, device):
            """Tokengewichteter Loss, Token-Accuracy und vollständige Treffer (Teacher Forcing)."""
            count, correct, total_loss, exact = 0,0,0.,0
            examples = []
            model.eval()
            with torch.inference_mode():
                for begin in range(0,len(items),5):
                    current = items[begin:begin+5]
                    batch = collate(current,device)
                    labels = batch.pop('labels')[:,1:]
                    logits = model(**batch,use_cache=False).logits[:,:-1]
                    mask = labels != -100
                    tokens = logits[mask].float()
                    targets = labels[mask]
                    total_loss += F.cross_entropy(tokens,targets,reduction='sum').item()
                    prediction = tokens.argmax(-1)
                    correct += (prediction == targets).sum().item()
                    count += targets.numel()
                    cursor = 0
                    for j,item in enumerate(current):
                        n = int(mask[j].sum().item())
                        matches = (prediction[cursor:cursor+n] == targets[cursor:cursor+n])
                        exact += int(matches.all().item())
                        examples.append({'Testfrage':item['question'],'Sollantwort':item['answer'],
                                         'Token-Treffer':matches.float().mean().item(),
                                         'Vollständiger Treffer':bool(matches.all().item())})
                        cursor += n
            return total_loss/count,correct/count,exact/len(items),examples

        @torch.inference_mode()
        def predict(device):
            # Nur Prompts einspeisen, keine Sollantworten.
            items=TRAIN+VALID+TRANSFER
            prefixes=[x['input_ids'][:x['labels'].count(-100)]
                      for x in items]
            width=max(map(len,prefixes))
            ids=torch.tensor([[tokenizer.pad_token_id]*(width-len(p))+p for p in prefixes],device=device)
            masks=torch.tensor([[0]*(width-len(p))+[1]*len(p) for p in prefixes],device=device)
            out=model.generate(input_ids=ids,attention_mask=masks,do_sample=False,max_new_tokens=opts.max_tokens,
                               use_cache=True,pad_token_id=tokenizer.pad_token_id)
            responses=[]
            for x,tokens in zip(items,out[:,width:].tolist()):
                responses.append(dict(id=x['raw']['question_id'],answer=tokenizer.decode(tokens,skip_special_tokens=True).strip(),
                                      limit=tokenizer.eos_token_id not in tokens))
            return responses

        def checkpoint(epoch, device, base_weight):
            train_loss,train_acc,train_exact,_ = measure(TRAIN,device)
            val_loss,val_acc,val_exact,examples = measure(VALID,device)
            row = {'epoch':epoch,'steps':steps,'train_loss':train_loss,'val_loss':val_loss,
                   'train_token_accuracy':train_acc,'val_token_accuracy':val_acc,
                   'train_exact':train_exact,'val_exact':val_exact,
                   'seconds':monotonic()-start}
            row['answers'] = predict(device)
            row['hits'] = score_answers(row['answers'],data[:2])
            if epoch in run.opts.checkpoints:
                row['lora_sha256']=adapter_sha(model)
                row['delta_w_norm']=effective_delta_norm(model)
                row['base_sample_sha256']=hashlib.sha256(tensor_bytes(base_weight)).hexdigest()
                if epoch:
                    export(model,row)
            row['seconds']=monotonic()-start
            history.append(row)
            save_json(folder/'metrics.json',history)
            live.update(history)
            return examples

        status = 'Alle Epochen abgeschlossen'
        try:
            if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
                raise RuntimeError('CUDA-GPU mit BF16 wird benötigt.')
            torch.cuda.empty_cache()
            torch.cuda.set_per_process_memory_fraction(opts.memory,0)
            set_seed(opts.seed)
            print('Lade bereits gecachtes Basismodell ...',flush=True)
            model = AutoModelForCausalLM.from_pretrained(
                opts.model,revision=revision,local_files_only=True,dtype=torch.bfloat16,
                device_map={'':0},attn_implementation='sdpa'
            )
            model.config.use_cache = False
            model = get_peft_model(model,LoraConfig(
                task_type='CAUSAL_LM',r=opts.rank,lora_alpha=opts.alpha,lora_dropout=opts.dropout,
                target_modules=opts.modules
            ))
            trainable = [p for name,p in model.named_parameters() if p.requires_grad]
            assert trainable and all('lora_' in name for name,p in model.named_parameters() if p.requires_grad)
            model.print_trainable_parameters()
            base_weight = next(layer.get_base_layer().weight for layer in model.modules()
                               if hasattr(layer,'lora_A') and 'default' in layer.lora_A)
            assert not base_weight.requires_grad
            device = next(model.parameters()).device
            optimizer = torch.optim.AdamW(trainable,lr=opts.lr,weight_decay=0.)
            final_examples = checkpoint(0,device,base_weight)
            for epoch in range(1,run.opts.checkpoints[-1]+1):
                indices = list(range(len(TRAIN)))
                rng.shuffle(indices)
                model.train()
                for start_index in range(0,len(indices),opts.batch_size):
                    chosen = [TRAIN[i] for i in indices[start_index:start_index+opts.batch_size]]
                    batch = collate(chosen,device)
                    optimizer.zero_grad(set_to_none=True)
                    loss = model(**batch,use_cache=False).loss
                    if not torch.isfinite(loss).item():
                        raise RuntimeError('Nicht endlicher Trainings-Loss.')
                    loss.backward()
                    torch.nn.utils.clip_grad_norm_(trainable,1.0)
                    optimizer.step()
                    steps += 1
                    torch.cuda.synchronize()
                completed = epoch
                final_examples = checkpoint(epoch,device,base_weight)
        finally:
            elapsed = monotonic()-start
            del optimizer,model
            gc.collect()
            torch.cuda.empty_cache()
        return pd.DataFrame(history),pd.DataFrame(final_examples),{
            'status':status,'completed_epochs':completed,'steps':steps,
            'elapsed_seconds':round(elapsed,1)}


    history,_,stats=run_experiment()
    gc.collect()
    torch.cuda.empty_cache()
    if [m['epoch'] for m in exports]!=list(run.opts.checkpoints[1:]):
        raise RuntimeError('Export unvollständig')
    print('Aktive Sekunden einschliesslich Aufbereitung',round(monotonic()-start+run.prep,1))
    return exports


def report(run):
    metrics=json.loads((run.folder/'metrics.json').read_text())
    h=pd.DataFrame(metrics)
    saved=h[h.epoch.isin(run.opts.checkpoints)].copy()
    print('Hat das Training die Gewichte verändert?')
    view=saved[['epoch','steps','delta_w_norm','lora_sha256','base_sample_sha256']].copy()
    for c in ['lora_sha256','base_sample_sha256']:
        view[c]=view[c].str[:12]
    view.columns=['Epoche','Lernschritte','Stärke der Änderung','Prüfsumme Zusatzgewichte','Prüfsumme Basismatrix']
    display(view.round(5).set_index('Epoche'))
    print('Zusatzgewichte verändert' if saved.lora_sha256.nunique()>1 and saved.delta_w_norm.max()>0 else 'Keine Änderung nachgewiesen')
    print('Kontrollierte Basismatrix unverändert' if saved.base_sample_sha256.nunique()==1 else 'Basismatrix prüfen')
    for label,items in zip(('Training','Umformulierung','Andere Blickwinkel'),checked_data(run)):
        print(label)
        table=[]
        for r in items:
            line={'Nr.':r['number'],'Frage':r['question'],'Soll':r['reference_answer']}
            for point in metrics:
                if 'answers' in point and point['epoch'] in run.opts.checkpoints:
                    a=next(v for v in point['answers'] if v['id']==r['question_id'])
                    line['Epoche '+str(point['epoch'])]=a['answer']+(' …' if a['limit'] else '')
            table.append(line)
        with pd.option_context('display.max_colwidth',None,'display.max_columns',None):
            display(pd.DataFrame(table).set_index('Nr.'))


def model_names(exports):
    return [f"lora-{x['epoch']:02d}-autoshop" for x in exports]


def deployment(run,exports):
    PROJECT_ROOT=run.project
    settings=run.settings
    import shlex
    profile=run.opts.profile
    command = shlex.split(helm_command(profile,exports,run.opts.rank))
    for i, name in enumerate(model_names(exports)):
        key = f'lora.adapters[{i}].name='
        command[command.index(key + exports[i]['adapter'])] = key + name
    # Cluster-Namespace aus dem Projektpfad, wie im KB-Deployment.
    namespace = PROJECT_ROOT.parent.name
    command[command.index('-n')+1]=namespace
    overlay=PROJECT_ROOT/'helm/llm/models'/f'{profile}-lora.yaml'
    if not overlay.is_file():
        raise FileNotFoundError(f'Für Open WebUI fehlt das LoRA-Profil {overlay}')
    conf=yaml.safe_load(overlay.read_text())
    if conf.get('model',run.opts.model)!=run.opts.model:
        raise ValueError('Basismodell und LoRA-Profil passen nicht zusammen.')
    args=list(conf['args'])
    # NB 15: acht parallele kurze Einzelchats statt eines allgemeinen LoRA-Servers.
    # Qwen3-8B BF16: 144 KiB KV je Token, 8 * 512 Tokens = 576 MiB.
    if profile == 'qwen3-8b':
        for flag, value in (
            ('--gpu-memory-utilization', '0.20'),
            ('--max-model-len', '512'),
            ('--max-num-seqs', '8'),
            ('--max-num-batched-tokens', '512'),
            ('--kv-cache-memory-bytes', '805306368'),  # 768 MiB
        ):
            if flag in args:
                args[args.index(flag)+1]=value
            else:
                args.extend([flag,value])
        if '--enforce-eager' not in args:
            args.append('--enforce-eager')
    # NB 15 setzt seinen Thinking-Wert ausdrücklich, unabhängig vom Server-Default.
    template=dict(run.opts.template)
    thinking=template.pop('enable_thinking',False)
    if not isinstance(thinking,bool):
        raise ValueError('enable_thinking muss true oder false sein.')
    flag='--default-chat-template-kwargs'
    if flag in args:
        args[args.index(flag)+1]=json.dumps(template)
    elif template:
        args.extend([flag,json.dumps(template)])
    # NodePort für Open WebUI auf anderen Rechnern; Profil-Port beibehalten.
    node_port = conf.get('service', {}).get('nodePort') or 30018
    command.extend(['--set','thinking='+str(thinking).lower(),
                    '--set','service.type=NodePort',
                    '--set',f'service.nodePort={node_port}',
                    '--set-json','args='+json.dumps(args)])
    print(shlex.join(command))
    print('Open WebUI im selben Namespace', settings['LORA_API_URL'])
    print('Über Namespace-Grenzen im Cluster', f'http://{profile}-lora.{namespace}.svc.cluster.local:8000/v1')
    print('Open WebUI ausserhalb des Clusters', f'http://<IP-des-LLM-Rechners>:{node_port}/v1')
    print('Modelle',run.opts.served,*model_names(exports),sep='\n')

def check_api(run,exports):
    from lora_evaluation import api_models
    names=model_names(exports)
    api_models(run.settings,run.opts.served,names)
    print('Bei vLLM registriert',*names,sep='\n')
    commands = {1: 'invoicing-shipment', 2: 'sales', 3: 'get-orders',
                7: 'get-customer-name', 8: 'url-prefix'}
    for (nr, *questions), item in zip(QUESTIONS, checked_data(run)[0]):
        prefix = f'/lora-autoshop-{commands[nr]}'
        print(f"\n{nr} · {item['reference_answer']}  {prefix}-01 / 02 / 03")
        for index, question in enumerate(questions, 1):
            print(f'{index:02d} {question}')


def score_answers(answers, groups):
    given={a['id']:a['answer'].strip() for a in answers}
    return [sum(given[q['question_id']]==q['reference_answer'].strip() for q in group)
            for group in groups]


def answer_chart(history,epochs):
    blue,red,ink='#0066ae','#b9440a','#17334a'
    last=history[-1]
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 1000 470">',
         '<rect width="1000" height="470" fill="white"/>']
    def label(x,y,t,size=16,c=ink,bold=False,anchor='start'):
        w='bold' if bold else 'normal'
        svg.append(f'<text x="{x}" y="{y}" font-family="DejaVu Sans" font-size="{size}" fill="{c}" font-weight="{w}" text-anchor="{anchor}">{t}</text>')
    def line(x,y,u,v,c,w=1):
        svg.append(f'<line x1="{x}" y1="{y}" x2="{u}" y2="{v}" stroke="{c}" stroke-width="{w}"/>')
    label(35,37,'Wie viele Antworten stimmen mit der Vorlage überein?',23,ink,True)
    label(960,37,f"Epoche {last['epoch']} von {epochs}",18,ink,True,'end')
    for n in range(6):
        y=374-50*n
        line(72,y,950,y,'#d6e0e7')
        label(52,y+6,n,17,ink,True,'end')
    for e in sorted(set(range(0,epochs+1,math.ceil(epochs/20))) | {epochs}):
        label(72+878/epochs*e,404,e,14,ink,False,'middle')
    label(512,438,'Epoche  ·  eine Runde mit allen fünf Trainingsfragen',16,ink,False,'middle')
    for i,(name,col,x) in enumerate([('Trainingsfragen',blue,50),('Anders formulierte Fragen',red,480)]):
        label(x+38,82,f"{name}   {last['hits'][i]} von 5",18,col,True)
        points=[(72+878/epochs*r['epoch'],374-50*r['hits'][i]) for r in history]
        dash='stroke-dasharray="9 6"' if i else ''
        coords=' '.join(f'{a},{b}' for a,b in points)
        svg.append(f'<polyline points="{coords}" stroke="{col}" stroke-width="4" {dash} fill="none"/>')
        for a,b in points+[(x+14,76)]:
            if i:
                svg.append(f'<rect x="{a-4}" y="{b-4}" width="8" height="8" fill="{col}"/>')
            else:
                svg.append(f'<circle cx="{a}" cy="{b}" r="7" fill="{col}"/>')
    return ''.join(svg)+'</svg>'


class LiveAnswers:
    def __init__(self,epochs):
        self.epochs=epochs
        self.handle=None

    def update(self, history):
        from IPython.display import SVG
        chart=SVG(answer_chart(history,self.epochs))
        if self.handle is None:
            self.handle=display(chart,display_id=True)
        else:
            self.handle.update(chart)


def fitting(run):
    metrics=json.loads((run.folder/'metrics.json').read_text())
    if [r['epoch'] for r in metrics]!=list(range(run.opts.epochs+1)):
        raise ValueError('Für den Vergleich wird ein vollständiger Lauf benötigt.')
    pair=run.opts.checkpoints[-2:]
    answers={r['epoch']:{a['id']:a['answer'].strip() for a in r['answers']} for r in metrics if r['epoch'] in pair}
    counts=[]
    changes=[]
    for label,items in zip(('Training','Umformulierung','Andere Blickwinkel'),checked_data(run)):
        count={'Fragen':label}
        for e in pair:
            n=sum(answers[e][q['question_id']]==q['reference_answer'] for q in items)
            count[f'Epoche {e}']=f'{n}/{len(items)}'
        counts.append(count)
        for q in items:
            a,b=[answers[e][q['question_id']] for e in pair]
            if a!=b:
                changes.append([label,q['number'],q['reference_answer'],a,b])
    print('Exakte Übereinstimmung mit der Sollantwort')
    display(pd.DataFrame(counts).set_index('Fragen'))
    if changes:
        print('Geänderte Antworten')
        with pd.option_context('display.max_colwidth',None):
            display(pd.DataFrame(changes,columns=['Gruppe','Nr.','Soll',*(f'Epoche {e}' for e in pair)]).set_index('Gruppe'))
