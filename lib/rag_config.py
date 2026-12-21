"""Safe YAML/JSON/XML parsing and selected static Kubernetes relationships."""
import json


def mapping(value):
    return value if isinstance(value, dict) else {}


def sequence(value):
    return value if isinstance(value, list) else []


def labels(value):
    return sorted(f'{key}={val}' for key, val in mapping(value).items()
                  if isinstance(val, (str, int, bool)))


def kube_metadata(resource):
    kind, api = resource.get('kind'), resource.get('apiVersion')
    metadata = mapping(resource.get('metadata'))
    name = metadata.get('name')
    if not all(isinstance(x, str) and x for x in (kind, api, name)):
        return None
    spec = mapping(resource.get('spec'))
    references, images, ports = set(), set(), set()

    def ref(kind, name):
        if isinstance(name, str) and name:
            references.add(f'{kind}/{name}')

    def port(value):
        if isinstance(value, (str, int)) and not isinstance(value, bool):
            ports.add(str(value))

    template = mapping(spec.get('template'))
    if kind == 'CronJob':
        template = mapping(mapping(mapping(spec.get('jobTemplate')).get('spec')).get('template'))
    pod_spec = spec if kind == 'Pod' else mapping(template.get('spec'))
    pod_labels = labels(metadata.get('labels') if kind == 'Pod' else mapping(template.get('metadata')).get('labels'))
    selectors = labels(spec.get('selector') if kind == 'Service' else mapping(spec.get('selector')).get('matchLabels'))
    for field in ('containers', 'initContainers', 'ephemeralContainers'):
        for container in sequence(pod_spec.get(field)):
            container = mapping(container)
            if isinstance(container.get('image'), str):
                images.add(container['image'])
            for item in sequence(container.get('ports')):
                port(mapping(item).get('containerPort'))
            for env in sequence(container.get('env')):
                source = mapping(mapping(env).get('valueFrom'))
                ref('ConfigMap', mapping(source.get('configMapKeyRef')).get('name'))
                ref('Secret', mapping(source.get('secretKeyRef')).get('name'))
            for env in sequence(container.get('envFrom')):
                env = mapping(env)
                ref('ConfigMap', mapping(env.get('configMapRef')).get('name'))
                ref('Secret', mapping(env.get('secretRef')).get('name'))
    for volume in sequence(pod_spec.get('volumes')):
        volume = mapping(volume)
        ref('ConfigMap', mapping(volume.get('configMap')).get('name'))
        ref('Secret', mapping(volume.get('secret')).get('secretName'))
        ref('PersistentVolumeClaim', mapping(volume.get('persistentVolumeClaim')).get('claimName'))
        for source in sequence(mapping(volume.get('projected')).get('sources')):
            source = mapping(source)
            ref('ConfigMap', mapping(source.get('configMap')).get('name'))
            ref('Secret', mapping(source.get('secret')).get('name'))
    for item in sequence(pod_spec.get('imagePullSecrets')):
        ref('Secret', mapping(item).get('name'))
    ref('ServiceAccount', pod_spec.get('serviceAccountName'))
    if kind == 'Service':
        for item in sequence(spec.get('ports')):
            port(mapping(item).get('port'))
            port(mapping(item).get('targetPort'))
            port(mapping(item).get('nodePort'))
    if kind == 'Ingress':
        def backend(value):
            value = mapping(value)
            service = mapping(value.get('service'))
            ref('Service', service.get('name') or value.get('serviceName'))
            port(mapping(service.get('port')).get('number') or mapping(service.get('port')).get('name') or value.get('servicePort'))
        backend(spec.get('defaultBackend') or spec.get('backend'))
        for rule in sequence(spec.get('rules')):
            for path in sequence(mapping(mapping(rule).get('http')).get('paths')):
                backend(mapping(path).get('backend'))
        for tls in sequence(spec.get('tls')):
            ref('Secret', mapping(tls).get('secretName'))
    if kind == 'StatefulSet':
        ref('Service', spec.get('serviceName'))
    for item in sequence(metadata.get('ownerReferences')):
        item = mapping(item)
        if isinstance(item.get('kind'), str):
            ref(item['kind'], item.get('name'))
    namespace = metadata.get('namespace')
    return dict(resource_kind=kind, resource_name=name, api_version=api,
                namespace=namespace if isinstance(namespace, str) else None,
                resource_keys=[kind, name, f'{kind}/{name}'], references=sorted(references),
                images=sorted(images), ports=sorted(ports), selector_labels=selectors, pod_labels=pod_labels)


def keys_of(value):
    """Bounded traversal; YAML aliases may contain cycles."""
    keys, seen = set(), set()
    stack = [value]
    while stack:
        obj = stack.pop()
        if not isinstance(obj, (dict, list)) or id(obj) in seen:
            continue
        seen.add(id(obj))
        if isinstance(obj, dict):
            keys.update(str(key) for key in obj if isinstance(key, (str, int)))
            stack.extend(obj.values())
        else:
            stack.extend(obj)
    return sorted(keys)


def config_records(builder, text, language, meta, offset=0):
    import yaml
    from defusedxml import ElementTree
    from defusedxml.common import DefusedXmlException
    from xml.etree.ElementTree import ParseError
    if language == 'xml':
        try:
            root = ElementTree.fromstring(text)
        except (ParseError, DefusedXmlException, ValueError) as error:
            builder.fallback(text, meta, type(error).__name__)
            return
        # Retain original XML (including comments); exact keys are element/attribute names.
        keys = {node.tag for node in root.iter() if isinstance(node.tag, str)}
        keys.update(key for node in root.iter() for key in node.attrib)
        builder.add(text, 'xml_document', meta, object_keys=sorted(keys), config_path=root.tag,
                    start_line=1+offset, end_line=max(1,len(text.splitlines()))+offset, parse_status='parsed')
        return
    try:
        if language == 'json':
            value = json.loads(text)
            documents = [(value, text, 1, max(1, len(text.splitlines())))]
        else:
            nodes = list(yaml.compose_all(text, Loader=yaml.SafeLoader))
            values = list(yaml.safe_load_all(text))
            documents = [(value, text[node.start_mark.index:node.end_mark.index], node.start_mark.line+1,
                          max(node.start_mark.line+1, node.end_mark.line+(1 if node.end_mark.column else 0)))
                         for node, value in zip(nodes, values) if node is not None]
    except (yaml.YAMLError, ValueError, RecursionError, TypeError) as error:
        builder.fallback(text, meta, type(error).__name__)
        return

    def emit(value, original, start, end, path):
        fields = kube_metadata(mapping(value))
        if fields is None and isinstance(value, dict) and value.get('kind') == 'List' and isinstance(value.get('items'), list):
            # The outer resource is a container; retain it once as generic context.
            for i, item in enumerate(value['items'], 1):
                if item is value:
                    continue
                child = kube_metadata(mapping(item))
                if child:
                    builder.add(yaml.safe_dump(item, sort_keys=False, allow_unicode=True), 'kubernetes_resource', meta,
                                **child, object_keys=keys_of(item), config_path=f'{path}.items[{i}]',
                                parse_status='parsed')  # normalised; no guessed line numbers
        if fields:
            builder.add(original, 'kubernetes_resource', meta, **fields, object_keys=keys_of(value),
                        config_path=path, start_line=start+offset, end_line=end+offset, parse_status='parsed')
        else:
            builder.add(original, 'config_document', meta, object_keys=keys_of(value), config_path=path,
                        start_line=start+offset, end_line=end+offset, parse_status='parsed')
    for i, (value, original, start, end) in enumerate(documents, 1):
        emit(value, original, start, end, f'document[{i}]')
    if language == 'yaml' and documents:
        cursor = 0
        for node in nodes:
            if node is None:
                continue
            gap = text[cursor:node.start_mark.index]
            if any(line.lstrip().startswith('#') for line in gap.splitlines()):
                builder.add(gap, 'config_context', meta, parse_status='parsed')
            cursor = node.end_mark.index
        tail = text[cursor:]
        if any(line.lstrip().startswith('#') for line in tail.splitlines()):
            builder.add(tail, 'config_context', meta, parse_status='parsed')
    if not documents and text.strip():
        builder.add(text, 'config_document', meta, parse_status='parsed')
