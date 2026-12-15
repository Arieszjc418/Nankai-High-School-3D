import hashlib
import http.client
import ipaddress
import json
import socket
import tempfile
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from PIL import Image
from .core import ROOT, STUDIO, Failure, ToolResult, atomic, confined, digest, locked, read, sha
from .models import SourceInput, SourceRecord

REF = STUDIO / 'references'
INDEX = REF / 'index.json'
LIMIT = 100 << 20
EXT = {'application/json': 'json', 'application/xml':'xml','text/html':'html','application/pdf':'pdf',
       'image/jpeg':'jpg','image/png':'png','image/webp':'webp','application/zip':'zip','video/mp4':'mp4'}


def source_path(s):
    root = ROOT / 'archive' if s.kind == 'lead' and s.path.startswith('archive/') else REF / 'raw'
    return confined(root, ROOT / s.path)


def index():
    data = read(INDEX)
    if data['schema_version'] != 1:
        raise Failure('INVALID_SCHEMA')
    entries = [SourceRecord.model_validate(x) for x in data['sources']]
    result = {s.id: s for s in entries}
    if len(result) != len(entries):
        raise Failure('DUPLICATE_SOURCE')
    return result


def identify(path):
    with path.open('rb') as f:
        head = f.read(2048).lstrip(b'\xef\xbb\xbf \t\r\n')
    if head.startswith(b'%PDF-'):
        return 'application/pdf'
    if head.startswith(b'PK\x03\x04'):
        return 'application/zip'
    if head[4:8] == b'ftyp':
        return 'video/mp4'
    if head.startswith((b'{',b'[')):
        json.loads(path.read_bytes())
        return 'application/json'
    if b'<html' in head.lower() or b'<!doctype html' in head.lower():
        return 'text/html'
    if head.startswith((b'<?xml', b'<osm')):
        return 'application/xml'
    with Image.open(path) as im:
        media = Image.MIME.get(im.format)
        im.verify()
    if media not in EXT:
        raise Failure('UNSUPPORTED_SOURCE')
    return media


def check_url(url):
    parts = urlsplit(url)
    if (parts.scheme not in ('https','http') or not parts.hostname or parts.username is not None
            or '\\' in url or '%' in parts.hostname or any(ord(c) < 32 for c in url)):
        raise Failure('UNSAFE_URL')
    port = parts.port or (443 if parts.scheme == 'https' else 80)
    addresses = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    for *_, addr in addresses:
        ip = ipaddress.ip_address(addr[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise Failure('UNSAFE_URL', 'non-public address')
    return parts, port, addresses[0][4][0]


def transfer(src, dest, *, archived=False):
    h = hashlib.sha256()
    while chunk := src.read(1 << 16):
        if not archived and dest.tell() + len(chunk) > LIMIT:
            raise Failure('SOURCE_TOO_LARGE')
        dest.write(chunk)
        h.update(chunk)
    return h.hexdigest()


def fetch(url, dest):
    secure = True
    for _ in range(6):
        p, port, ip = check_url(url)
        secure &= p.scheme == 'https'
        factory = http.client.HTTPSConnection if p.scheme == 'https' else http.client.HTTPConnection
        conn = factory(p.hostname, port, timeout=25)
        # Resolve once. Preserve Host/SNI and certificate verification but pin the checked peer.
        conn._create_connection = lambda addr, *a, **kw: socket.create_connection((ip, port), *a, **kw)
        try:
            conn.request('GET', (p.path or '/') + ('?' + p.query if p.query else ''), headers={'User-Agent':'CampusStudio/1.0'})
            res = conn.getresponse()
            if res.status in (301,302,303,307,308) and res.getheader('Location'):
                url = urljoin(url, res.getheader('Location'))
                continue
            if res.status != 200:
                raise Failure('MISSING_SOURCE', str(res.status))
            if int(res.getheader('Content-Length', '0')) > LIMIT:
                raise Failure('SOURCE_TOO_LARGE')
            return transfer(res, dest), secure
        finally:
            conn.close()
    raise Failure('TOO_MANY_REDIRECTS')


def reference_register(source: SourceInput) -> ToolResult:
    with locked('references'):
        entries = index()
        if source.id in entries:
            raise Failure('STALE_INPUT', source.id)
        with tempfile.TemporaryDirectory(dir=REF / 'raw') as d:
            tmp = Path(d) / 'incoming'
            secure = None
            with tmp.open('wb') as stream:
                if source.url:
                    checksum, secure = fetch(source.url, stream)
                else:
                    name = Path(source.local_origin)
                    if name.is_absolute() or name.parts[:1] not in [('archive',),('studio',)]:
                        raise Failure('INVALID_PATH')
                    root = ROOT / 'archive' if name.parts[0]=='archive' else REF / 'raw'
                    path = confined(root, ROOT / name)
                    if not path.is_file():
                        raise Failure('MISSING_SOURCE')
                    with path.open('rb') as src:
                        checksum = transfer(src, stream, archived=True)
            media = identify(tmp)
            dst = confined(REF / 'raw', checksum + '.' + EXT[media])
            if dst.exists() and sha(dst) != checksum:
                raise Failure('STALE_INPUT', checksum)
            if not dst.exists():
                tmp.rename(dst)
        record = SourceRecord(**source.model_dump(), sha256=checksum, media_type=media, accessed_at=date.today(),
                              path=str(dst.relative_to(ROOT)), transport_authenticated=secure)
        entries[source.id] = record
        atomic(INDEX, {'schema_version':1, 'sources':[s.model_dump(mode='json') for s in entries.values()]})
        return ToolResult(passed=True, input_digest=checksum, artifacts=record.model_dump(mode='json'))


def reference_list(asset_id: str) -> ToolResult:
    from .evidence import load, materials
    asset, evidence = load(asset_id)
    refs, mats = index(), materials()
    ids = {i for c in evidence.claims for i in c.source_ids}
    for part in asset.components:
        mat = mats.get(part.material_id)
        if mat:
            ids.update(image for image in (mat.albedo, mat.normal, mat.orm) if image)
    ids = sorted(ids)
    items = [refs[i].model_dump(mode='json') for i in ids]
    return ToolResult(input_digest=digest(items), artifacts={'sources':items})
