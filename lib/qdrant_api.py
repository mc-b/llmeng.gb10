from urllib.parse import quote

HTTP_TIMEOUT = (10, 1800)

class Qdrant:
    def __init__(self, url, api_key=None):
        import requests
        self.url = url.rstrip('/')
        self.api_key = api_key
        self.session = requests.Session()
        if api_key:
            self.session.headers['api-key'] = api_key

    def request(self, method, path, **kwargs):
        response = self.session.request(method, self.url + path,
                                        timeout=HTTP_TIMEOUT, **kwargs)
        if not response.ok:
            raise RuntimeError(f'{method} {path}: HTTP {response.status_code}: {response.text[:1000]}')
        data = response.json()
        if 'status' in data and data['status'] != 'ok':
            raise RuntimeError(f'{method} {path}: {data["status"]}')
        return data.get('result', data)

    def version(self):
        return self.request('GET', '/')['version']

    def collections(self):
        return [item['name'] for item in self.request('GET', '/collections')['collections']]

    def aliases(self):
        return {item['alias_name']: item['collection_name']
                for item in self.request('GET', '/aliases')['aliases']}

    def info(self, collection):
        return self.request('GET', collection_path(collection))

    def count(self, collection, point_filter=None):
        body = {'exact': True}
        if point_filter is not None:
            body['filter'] = point_filter
        return self.request('POST', collection_path(collection) + '/points/count', json=body)['count']


def collection_path(collection):
    return '/collections/' + quote(collection, safe='')


def scroll_pages(client, collection, point_filter=None, vectors=False, limit=64, *, payload=True):
    body = {'limit': limit, 'with_payload': payload, 'with_vector': vectors}
    if point_filter is not None:
        body['filter'] = point_filter
    while True:
        result = client.request('POST', collection_path(collection) + '/points/scroll', json=body)
        yield result['points']
        offset = result.get('next_page_offset')
        if offset is None:
            break
        if offset == body.get('offset'):
            raise RuntimeError('Scroll offset did not advance')
        body['offset'] = offset


def standalone(client):
    status = client.request('GET', '/cluster')
    if status.get('status') != 'disabled':
        raise RuntimeError(f'{client.url}: Only standalone Qdrant is supported in this notebook')


