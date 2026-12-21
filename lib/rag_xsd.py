"""Static XML Schema extraction; never fetches or validates imported schemas."""
from io import StringIO
from xml.etree.ElementTree import ParseError, tostring

from defusedxml.ElementTree import iterparse
from defusedxml.common import DefusedXmlException

XSD_NS = 'http://www.w3.org/2001/XMLSchema'
XML_NS = 'http://www.w3.org/XML/1998/namespace'
X = '{' + XSD_NS + '}'
FACETS = {'enumeration', 'pattern', 'length', 'minLength', 'maxLength', 'minInclusive',
          'maxInclusive', 'minExclusive', 'maxExclusive', 'totalDigits', 'fractionDigits',
          'whiteSpace', 'assertion', 'explicitTimezone'}


def parse_schema(text):
    """Track in-scope namespace bindings, including nested prefix redeclarations."""
    contexts, stack, pending = {}, [], {}
    parser = iterparse(StringIO(text), events=('start-ns', 'start', 'end'),
                       forbid_dtd=True, forbid_entities=True, forbid_external=True)
    for event, item in parser:
        if event == 'start-ns':
            prefix, uri = item
            pending[prefix or ''] = uri
        elif event == 'start':
            context = {**(stack[-1] if stack else {'xml': XML_NS}), **pending}
            pending.clear()
            contexts[item] = context
            stack.append(context)
        else:
            stack.pop()
    root = parser.root
    if root.tag != X + 'schema':
        raise ValueError('Root is not an XML Schema (xs:schema)')
    return root, contexts


def qname_values(value, context):
    """Index lexical/local spellings and resolved Clark names (not symbol resolution)."""
    if not value:
        return set()
    prefix, sep, local = value.partition(':')
    if not sep:
        local, prefix = prefix, ''
    result = {value, local}
    uri = context.get(prefix)
    if uri:
        result.add('{' + uri + '}' + local)
    return result


def qualified_name(name, namespace):
    return '{' + namespace + '}' + name if namespace else name


def metadata(node, contexts, target_namespace):
    elements, attributes, types, type_refs, refs = set(), set(), set(), set(), set()
    enums, locations, imports, constraints = set(), set(), set(), set()
    keys, docs = set(), []
    # Exclude foreign markup inside documentation/appinfo from structural extraction.
    stack = [(node, '')]
    while stack:
        item, path = stack.pop()
        if not isinstance(item.tag, str) or not item.tag.startswith(X):
            continue
        kind = item.tag[len(X):]
        name = item.get('name')
        ref = item.get('ref')
        path = f'{path}/{kind}' + (f'[{name or ref}]' if name or ref else '')
        keys.add(kind)
        keys.update(item.attrib)
        context = contexts[item]
        if kind == 'documentation':
            value = ' '.join(' '.join(item.itertext()).split())
            if value:
                docs.append(value)
            continue
        if kind == 'appinfo':
            continue
        if kind in {'element', 'attribute'} and (name or ref):
            collection = elements if kind == 'element' else attributes
            if name:
                collection.add(name)
                if item is node:
                    collection.add(qualified_name(name, target_namespace))
            else:
                collection.update(qname_values(ref, context))
        if kind in {'simpleType', 'complexType'} and name:
            types.add(name)
            if item is node:
                types.add(qualified_name(name, target_namespace))
        for key in ('type', 'base', 'itemType', 'memberTypes'):
            for value in item.get(key, '').split():
                type_refs.update(qname_values(value, context))
        for key in ('ref', 'substitutionGroup', 'refer'):
            for value in item.get(key, '').split():
                refs.update(qname_values(value, context))
        if kind in {'import', 'include', 'redefine', 'override'}:
            if item.get('schemaLocation'):
                locations.add(item.get('schemaLocation'))
            if kind == 'import' and item.get('namespace'):
                imports.add(item.get('namespace'))
        if kind == 'enumeration' and 'value' in item.attrib:
            enums.add(item.get('value'))
        if kind in FACETS and 'value' in item.attrib:
            constraints.add(f'{path}: {kind}={item.get("value")}')
        if item is not node and kind in {'element', 'group', 'sequence', 'choice', 'all', 'any'}:
            constraints.add(f'{path}: minOccurs={item.get("minOccurs", "1")} maxOccurs={item.get("maxOccurs", "1")}')
        if kind in {'attribute', 'attributeGroup'} and 'use' in item.attrib:
            constraints.add(f'{path}: use={item.get("use")}')
        stack.extend((child, path) for child in reversed(list(item)))
    return dict(xsd_elements=sorted(elements), xsd_attributes=sorted(attributes),
                xsd_types=sorted(types), xsd_type_refs=sorted(type_refs), references=sorted(refs),
                xsd_enumerations=sorted(enums), xsd_schema_locations=sorted(locations),
                xsd_import_namespaces=sorted(imports), xsd_constraints=sorted(constraints),
                object_keys=sorted(keys)), docs


def xsd_records(builder, text, meta):
    meta = {**meta, 'language': 'xsd'}
    try:
        root, contexts = parse_schema(text)
    except (ParseError, DefusedXmlException, ValueError) as error:
        builder.fallback(text, meta, f'XSD: {error}')
        return
    namespace = root.get('targetNamespace', '')
    meta = {**meta, 'namespace': namespace}
    bindings = '\n'.join(f'xmlns{":" + prefix if prefix else ""} = {uri}'
                         for prefix, uri in sorted(contexts[root].items()))
    annotations = [tostring(child, encoding='unicode') for child in root if child.tag == X + 'annotation']
    overview = '\n'.join(['XML Schema ' + builder.relative.name,
                         *[f'{k} = {v}' for k, v in root.attrib.items()], bindings, *annotations])
    builder.add(overview, 'xsd_schema', meta, resource_kind='xs:schema',
                resource_name=builder.relative.name, resource_keys=['xs:schema', builder.relative.name],
                config_path='/schema', object_keys=['schema', *sorted(root.attrib)])
    for index, child in enumerate(root, 1):
        if not isinstance(child.tag, str) or not child.tag.startswith(X) or child.tag == X + 'annotation':
            continue
        kind = child.tag[len(X):]
        name = child.get('name') or child.get('schemaLocation') or child.get('namespace') or f'{kind}[{index}]'
        fields, docs = metadata(child, contexts, namespace)
        resource_kind = 'xs:' + kind
        keys = [resource_kind, name, resource_kind + '/' + name]
        # XML serialization normalises prefixes; preserve original bindings and resolved QNames in metadata.
        context = '\n'.join(f'xmlns{":" + prefix if prefix else ""} = {uri}'
                            for prefix, uri in sorted(contexts[child].items()))
        content = '\n'.join([f'{resource_kind} {name}', *docs, context,
                             'Type references: ' + ', '.join(fields['xsd_type_refs']),
                             tostring(child, encoding='unicode').strip()])
        builder.add(content, 'xsd_component', meta, **fields, resource_kind=resource_kind,
                    resource_name=name, resource_keys=keys,
                    config_path=f'/schema/{kind}[{index}]')
