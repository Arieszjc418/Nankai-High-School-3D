"""Host side of the Blender editor. No Blender imports or caller-selected output paths."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .blender_runner import invoke
from .build import AUTHORED, inputs
from .core import BUILD, ROOT, STUDIO, Failure, ToolResult, atomic, confined, identifier, locked, read, sha
from .evidence import catalog, coverage, load
from .models import ComponentSpec, Strict
from .sources import index, source_path


class Draft(Strict):
    components: list[ComponentSpec]


class Native(Strict):
    stage: str
    sha256: str


def _list(_):
    data, _, _ = catalog(check_files=False)
    return ToolResult(passed=True, artifacts={'assets': [coverage(*pair) for pair in data.values()]})


def _controls(sid, checksum):
    for name in (sid, 'photo-' + sid):
        path = confined(STUDIO / 'survey', name + '.json')
        if path.is_file():
            record = read(path)
            if record.get('sha256', checksum) != checksum:
                raise Failure('STALE_INPUT', name)
            return record.get('controls', [])
    return []


def _open(args):
    with locked(args.asset):
        asset, evidence = load(args.asset)
        refs = index()
        key = ''
        checked = set()
        if any(c.role == 'visual' for c in asset.components):
            key, _ = inputs(asset.id, refs=refs, check_files=True)
            checked = {s for claim in evidence.claims if claim.status in ('accepted','inferred') for s in claim.source_ids}
        images = []
        for sid in sorted({s for claim in evidence.claims for s in claim.source_ids}):
            src = refs[sid]
            if src.media_type.startswith('image/'):
                path = source_path(src)
                if sid not in checked:
                    if not path.is_file():
                        raise Failure('MISSING_SOURCE', sid)
                    if sha(path) != src.sha256:
                        raise Failure('STALE_INPUT', sid)
                images.append(dict(id=sid, title=src.title, path=str(path.relative_to(ROOT)), sha256=src.sha256,
                                   controls=_controls(sid, src.sha256), rights=src.redistribution))
        return ToolResult(passed=True, input_digest=key, artifacts={
            'spec': asset.model_dump(mode='json'), 'references': images,
            'coverage': coverage(asset, evidence),
            'claims': [dict(id=c.claim_id, field=c.field, locator=c.locator, sources=c.source_ids, status=c.status)
                       for c in evidence.claims if c.status in ('accepted','inferred')]})


def _expected(args):
    key, payload = inputs(args.asset, check_files=True)
    if key != args.expected_digest:
        raise Failure('STALE_INPUT', args.asset)
    return payload


def _stage(body, aid):
    request = Native.model_validate_json(body)
    base = confined(BUILD, 'editor')
    if not request.stage.startswith('edit-') or Path(request.stage).name != request.stage:
        raise Failure('INVALID_PATH', request.stage)
    name = base / request.stage / (aid + '.blend')
    if confined(base, name) != name or not name.is_file() or name.stat().st_nlink != 1:
        raise Failure('INVALID_PATH', name)
    if sha(name) != request.sha256:
        raise Failure('STALE_INPUT', name)
    return name, request.sha256


def _edit(args):
    aid = identifier(args.asset)
    body = sys.stdin.buffer.read()
    with locked(aid):
        payload = _expected(args)
        spec = payload['spec']
        native = spec['authoring'] == 'authored'
        promote = args.operation == 'promote'
        if (promote or args.operation == 'validate') and native:
            raise Failure('AUTHORED_ASSET', aid)
        asset_file = confined(STUDIO / 'assets', aid + '.json')
        if asset_file != STUDIO / 'assets' / (aid + '.json'):
            raise Failure('INVALID_PATH', asset_file)
        target = asset_file
        if not native and not promote:
            # Identity, authoring mode, contacts and inventory are not editable parameters.
            asset, _ = load(aid)
            parts = Draft.model_validate_json(body).components
            if [(p.id, p.role) for p in parts] != [(p.id, p.role) for p in asset.components]:
                raise Failure('INVENTORY_MISMATCH', aid)
            asset.components = parts
            _, payload = inputs(aid, draft=asset, check_files=True)
            spec = payload['spec']
            if args.operation == 'validate':
                return ToolResult(passed=True, input_digest=args.expected_digest, artifacts=payload)
        else:
            stage, checksum = _stage(body, aid)
            target = confined(AUTHORED, aid + '.blend')
            if target != AUTHORED / (aid + '.blend'):
                raise Failure('INVALID_PATH', target)
            if promote and target.exists():
                raise Failure('STALE_INPUT', target)
            spec['authoring'] = 'authored'
            payload['authored'] = str(stage)

        # Validate an isolated candidate, not a partially committed source. Never put
        # an uncommitted draft under the digest of a production build.
        with TemporaryDirectory(dir=BUILD) as tmp:
            invoke('build', folder=tmp, **payload).require()
        _expected(args)
        if native or promote:
            if sha(stage) != checksum:
                raise Failure('STALE_INPUT', stage)
            target.parent.mkdir(parents=True, exist_ok=True)
            if promote:
                # The JSON mode is the commit point. A pre-existing native file is
                # never overwritten, even if another writer ignored the lock.
                os.link(stage, target)
                try:
                    atomic(asset_file, spec)
                except OSError:
                    target.unlink()
                    raise
            else:
                os.replace(stage, target)
        else:
            atomic(target, spec)
        key, _ = inputs(aid)
        return ToolResult(passed=True, input_digest=key,
                          artifacts={'file': str(target.relative_to(ROOT)), 'authoring': spec['authoring']})


def configure(commands):
    actions = commands.add_parser('editor').add_subparsers(dest='operation', required=True)
    actions.add_parser('list').set_defaults(run=_list)
    for verb in ('open', 'validate', 'save', 'promote'):
        parser = actions.add_parser(verb)
        parser.add_argument('--asset', required=True)
        if verb != 'open':
            parser.add_argument('--expected-digest', required=True)
        parser.set_defaults(run=_open if verb == 'open' else _edit)
