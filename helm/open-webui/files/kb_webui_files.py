"""Authenticated, read-only same-origin access to indexed KB files."""
from io import BytesIO
import os
import json
import stat
from pathlib import Path
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, Response

from kb_file_links import JPEG_SUFFIXES, PAYLOAD_PATHS, URL_PREFIX, output_allowed, path_parts
from kb_rag_links import is_kb

MOUNT = Path('/opt/kb-files')
PREVIEW_SIZE = (480, 480)
FILE_HEADERS = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
                'Cross-Origin-Resource-Policy': 'same-origin'}
INLINE = {
    '.pdf': 'application/pdf',
    '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png',
    '.gif': 'image/gif', '.webp': 'image/webp', '.bmp': 'image/bmp',
    '.tif': 'image/tiff', '.tiff': 'image/tiff', '.avif': 'image/avif',
}
PLAIN = {'.txt', '.md', '.markdown', '.py', '.java', '.js', '.ts', '.go',
         '.json', '.xml', '.xsd', '.yaml', '.yml', '.sh', '.sql', '.csv', '.log', '.rst'}


async def can_read_kb(user):
    # Use the same access-grant model as Open WebUI's knowledge API.
    from open_webui.models.knowledge import Knowledges
    from open_webui.models.access_grants import AccessGrants
    from open_webui.retrieval.external import _get_external_connection

    matches = []
    for knowledge in await Knowledges.get_knowledge_bases():
        external = (knowledge.meta or {}).get('external') or {}
        connection_id = external.get('connection_id')
        if knowledge.name != 'KB' or not connection_id:
            continue
        connection = await _get_external_connection(connection_id)
        if connection and connection.get('enabled', True) and is_kb(connection, knowledge):
            matches.append(knowledge)
    if len(matches) != 1:
        return False
    kb = matches[0]
    return (user.role == 'admin' or kb.user_id == user.id or
            await AccessGrants.has_access(user_id=user.id, resource_type='knowledge',
                                          resource_id=kb.id, permission='read'))


async def indexed_file(logical):
    # Exact match on the existing payload, not a semantic search and no index write.
    base = os.environ['QDRANT_URL'].rstrip('/')
    collection = quote(os.environ['QDRANT_COLLECTION'], safe='')
    key = os.getenv('QDRANT_API_KEY')
    body = {'filter': {'should': [{'key': field, 'match': {'value': logical}}
                                  for field, _ in PAYLOAD_PATHS]},
            'limit': 1, 'with_payload': ['path', 'image_path', 'thumbnail_path'], 'with_vector': False}
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
            response = await client.post(f'{base}/collections/{collection}/points/scroll',
                                         json=body, headers={'api-key': key} if key else {})
        if response.status_code == 404:
            return None
        response.raise_for_status()
        points = response.json()['result']['points']
        return (points[0].get('payload') or {}) if points else None
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        # No filesystem access when the authorization prerequisite is unavailable.
        raise HTTPException(503, 'KB index unavailable') from None


def open_regular(base, parts):
    """Walk open directory descriptors. Never follow symlinks or reopen by name."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(base, flags)
    try:
        for part in parts[:-1]:
            next_dir = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = next_dir
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise OSError('Not a regular file')
            return fd, info
        except BaseException:
            os.close(fd)
            raise
    finally:
        os.close(directory)


class OpenFileResponse(FileResponse):
    """FileResponse supports HEAD/ranges; pin the already checked inode until sent."""
    def __init__(self, fd, info, name):
        self.fd = fd
        suffix = Path(name).suffix.lower()
        media_type = INLINE.get(suffix) or ('text/plain' if suffix in PLAIN else 'application/octet-stream')
        inline = suffix in INLINE or suffix in PLAIN
        headers = FILE_HEADERS.copy()
        if not inline:
            headers['Content-Security-Policy'] = 'sandbox; default-src \'none\''
        super().__init__(f'/proc/self/fd/{fd}', stat_result=info, media_type=media_type,
                         filename=name, content_disposition_type='inline' if inline else 'attachment',
                         headers=headers)

    async def __call__(self, scope, receive, send):
        try:
            # Do not delegate path opening to the HTTP server after closing the descriptor.
            scope = {**scope, 'extensions': {k: v for k, v in scope.get('extensions', {}).items()
                                            if k != 'http.response.pathsend'}}
            await super().__call__(scope, receive, send)
        finally:
            os.close(self.fd)


def file_location(logical):
    parts = path_parts(logical)
    if not parts:
        raise HTTPException(404, 'KB file not found')
    if parts[0] == 'out':
        if not output_allowed(parts[1:]):
            raise HTTPException(404, 'KB file not found')
        return MOUNT / 'kb-output/images', parts[2:]
    # Admin-konfigurierte read-only-Mounts. Niemals einen Symlink aus der KB
    # auflösen; nur feste, beim Helm-Deployment gesetzte logische Präfixe.
    aliases = json.loads(os.environ.get('KB_EXTERNAL_SOURCES', '{}'))
    for length in range(len(parts)-1, 0, -1):
        prefix = '/'.join(parts[:length])
        target = aliases.get(prefix)
        if (isinstance(target, str) and target.startswith('/opt/kb-external/')
                and target.removeprefix('/opt/kb-external/').isdigit()):
            return Path(target), parts[length:]
    return MOUNT / 'kb', parts


def file_response(base, parts, *, verify_jpeg=False):
    fd, info = open_regular(base, parts)
    try:
        if verify_jpeg:
            from PIL import Image
            with os.fdopen(fd, 'rb', closefd=False) as stream, Image.open(stream, formats=['JPEG']) as image:
                image.draft('RGB', PREVIEW_SIZE)
                image.load()
        return OpenFileResponse(fd, info, parts[-1])
    except BaseException:
        os.close(fd)
        raise


def jpeg_preview(original, thumbnail):
    """Use the thumbnail on the same indexed record, or resize the JPEG in memory."""
    from PIL import Image, ImageOps

    if (isinstance(thumbnail, str) and thumbnail.startswith('out/images/thumbnails/')
            and thumbnail.lower().endswith(JPEG_SUFFIXES)):
        try:
            return file_response(*file_location(thumbnail), verify_jpeg=True)
        except (OSError, ValueError, Image.DecompressionBombError, HTTPException):
            # Missing or damaged preview. Never modify the read-only KB mount.
            pass
    try:
        fd, _ = open_regular(*file_location(original))
        with os.fdopen(fd, 'rb') as stream, Image.open(stream, formats=['JPEG']) as image:
            image.draft('RGB', PREVIEW_SIZE)
            image.thumbnail(PREVIEW_SIZE, Image.Resampling.LANCZOS)
            buffer = BytesIO()
            ImageOps.exif_transpose(image).convert('RGB').save(buffer, format='JPEG', quality=88)
    except (OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(404, 'KB image not available') from None
    return Response(buffer.getvalue(), media_type='image/jpeg',
                    headers={**FILE_HEADERS, 'Content-Disposition': 'inline'})


def install(module):
    from open_webui.utils.auth import get_verified_user

    app = module.app
    if getattr(app.state, 'kb_file_routes', False):
        return

    router = APIRouter()

    @router.api_route(URL_PREFIX + '/{root}/{path:path}', methods=['GET', 'HEAD'],
                      include_in_schema=False)
    async def serve(root: str, path: str, request: Request, user=Depends(get_verified_user)):
        # The links are same-origin; no trust in Referer and no cross-origin embedding.
        if request.headers.get('sec-fetch-site') in ('cross-site', 'same-site'):
            raise HTTPException(403, 'Cross-origin KB request')
        if not await can_read_kb(user):
            raise HTTPException(403, 'KB read access required')
        if root not in ('kb', 'kb-output') or (root == 'kb' and path.split('/', 1)[0] == 'out'):
            raise HTTPException(404, 'KB file not found')
        logical = 'out/' + path if root == 'kb-output' else path
        base, parts = file_location(logical)
        payload = await indexed_file(logical)
        if payload is None:
            raise HTTPException(404, 'KB file not found')
        thumbnail = payload.get('thumbnail_path')
        if request.query_params.get('thumbnail') == '1' and logical.lower().endswith(JPEG_SUFFIXES):
            if logical not in (payload.get('image_path'), payload.get('path')):
                thumbnail = None
            return await run_in_threadpool(jpeg_preview, logical, thumbnail)
        # Existing chats may still link directly to a missing or damaged thumbnail.
        if (logical == thumbnail and logical.startswith('out/images/thumbnails/')
                and logical.lower().endswith(JPEG_SUFFIXES)):
            original = payload.get('image_path') or payload.get('path')
            if isinstance(original, str) and original.lower().endswith(JPEG_SUFFIXES):
                return await run_in_threadpool(jpeg_preview, original, thumbnail)
        try:
            return file_response(base, parts)
        except OSError:
            raise HTTPException(404, 'KB file not found') from None

    # Precede Open WebUI's SPA catch-all mount; keep its middleware/authentication.
    routes = app.router.routes
    count = len(routes)
    app.include_router(router)
    added = routes[count:]
    del routes[count:]
    routes[:0] = added
    app.state.kb_file_routes = True
    print('[OK] KB: authenticated same-origin file endpoint installed', flush=True)
