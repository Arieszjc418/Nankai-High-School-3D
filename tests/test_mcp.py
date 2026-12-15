"""Run the real MCP server and Blender builder against a small, disposable project."""
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile

from mcp import Client, StdioServerParameters
from PIL import Image
from pyproj import Transformer

from campus_studio.core import BUILD, ROOT, atomic, read, sha


def _project(root):
    # core.ROOT follows the package file, not cwd. Never write to the live ledger.
    for directory in ('src/campus_studio', 'blender', 'blender/nankai_studio',
                      '.omp/skills/blender-export-pipelines/scripts'):
        (root / directory).mkdir(parents=True, exist_ok=True)
        for path in (ROOT / directory).glob('*.py'):
            copyfile(path, root / directory / path.name)
    studio = root / 'studio'
    atomic(studio / 'project.json', dict(campus_identity='lab', observations_through='2026-12-14',
                                        frame=dict(crs='EPSG:32650', origin_lonlat=[117, 0])))
    atomic(studio / 'references/index.json', dict(schema_version=1, sources=[]))
    atomic(studio / 'inventory.json', {'deck': ['Deck', 'platform'], 'rail': ['Rail', 'equipment']})
    # Known UTM offsets, 4 px per metre, with two points reserved for validation.
    projection = Transformer.from_crs('EPSG:32650', 'EPSG:4326', always_xy=True)
    nodes, controls = [], []
    for i, (x, y) in enumerate([(0, 0), (20, 0), (20, 12), (0, 12), (8, 10), (17, 3)]):
        lon, lat = projection.transform(500000 + x, y)
        nodes.append(dict(id=i, type='node', lon=lon, lat=lat))
        controls.append(dict(node=i, px=[12 + 4*x, 64 - 4*y], set='fit' if i < 4 else 'holdout'))
    atomic(root / 'archive/map.json', dict(elements=nodes))
    Image.new('RGB', (108, 80), '#336699').save(root / 'archive/lab.png')
    (studio / 'references/raw').mkdir()
    atomic(studio / 'survey/lab-controls.json', dict(size=[108, 80], controls=controls, masks=[],
           tolerance_m=.01, scale=dict(p0_px=[12, 72], p1_px=[92, 72], distance_m=20)))

    asset = dict(campus='link', frame='E,N,H', contacts=[], authoring='parametric')
    atomic(studio / 'assets/rail.json', dict(asset, id='rail', name='Rail', kind='equipment',
                                            components=[], claim_ids=[]))
    atomic(studio / 'evidence/rail.json', dict(asset_id='rail', claims=[], missing=['height'], next_source='plan'))
    part = dict(shape='box', geometry={'size': [6, 4, 2]}, position=[3, 2, 0], rotation=[0, 0, 0],
                role='visual', material_id='blue')
    ids = ['size', 'paint']
    atomic(studio / 'assets/deck.json', dict(asset, id='deck', name='Deck', kind='platform', claim_ids=ids,
                                            components=[dict(part, id='slab', claim_ids=ids)]))
    claim = dict(asset_id='deck', status='accepted', source_ids=['lab'], locator='fixture', uncertainty='exact')
    color = [.2, .4, .6]
    atomic(studio / 'evidence/deck.json', dict(asset_id='deck', missing=['underside'], next_source='section', claims=[
        dict(claim, claim_id='size', field='geometry.slab', value=part, unit='m,rad', method='measured'),
        dict(claim, claim_id='paint', field='finish.blue', value=color, unit='sRGB', method='observed')]))
    atomic(studio / 'materials/blue.json', dict(id='blue', surface='paint', claim_ids=['paint'], uv_m=[1, 1],
           base_color=color, roughness=.7, approximation='lab sample', license='self'))


async def _exercise(root):
    params = StdioServerParameters(command='uv', cwd=root / 'src', args=[
        'run', '--locked', '--project', str(ROOT), 'python', '-m', 'campus_studio.mcp'])
    async with Client(params, read_timeout_seconds=30) as client:
        async def call(name, **args):
            reply = await client.call_tool(name, args)
            assert not reply.is_error, reply.content
            return reply.structured_content

        assert {tool.name for tool in (await client.list_tools()).tools} == {
            'reference_register', 'reference_list', 'survey_fit', 'camera_solve',
            'asset_build', 'asset_review', 'project_status', 'project_export'}
        assert not (root / '.build').exists()
        for key, kind, path in [('lab', 'photo', 'archive/lab.png'), ('osm-map', 'map', 'archive/map.json')]:
            source = dict(id=key, kind=kind, local_origin=path, title=key, campus_identity='lab', publisher='lab',
                          captured_at=None, published_at=None, license='self', redistribution='reference_only')
            registered = await call('reference_register', source=source)
            assert registered['pass'] and registered['input_digest'] == sha(root / path)
        refs = await call('reference_list', asset_id='deck')
        assert [item['id'] for item in refs['artifacts']['sources']] == ['lab']
        fit = await call('survey_fit', image_id='lab')
        assert fit['pass'] and fit['artifacts']['ppm'] == 4
        holdout = fit['artifacts']['metrics']['holdout']
        assert holdout['n'] == 2 and holdout['max_m'] < 1e-6
        assert (root / fit['artifacts']['overlay']).is_file()

        state = await call('project_status')
        assert state['ok'] and state['pass'] is None and not state['artifacts']['coverage_complete']
        rows = {row['id']: row for row in state['artifacts']['assets']}
        assert rows['rail']['status'] == 'blocked' and rows['rail']['expected_digest'] is None
        token = rows['deck']['expected_digest']
        assert rows['deck']['status'] == 'partial' and token != state['input_digest']
        denied = await call('asset_review', asset_id='rail')
        assert not denied['ok'] and 'UNRESOLVED_EVIDENCE' in denied['errors'][0]
        stale = await call('asset_build', asset_id='deck', expected_digest=state['input_digest'])
        assert not stale['pass'] and 'STALE_INPUT' in stale['errors'][0]
        built = await call('asset_build', asset_id='deck', expected_digest=token)
        assert built['pass'] and built['input_digest'] == token, built
        data = built['artifacts']
        assert data['bounds'] == [[0, 0, 0], [6, 4, 2]] and data['triangles'] == 12
        assert (root / data['glb']).read_bytes()[:4] == b'glTF'
        assert (root / data['blend']).stat().st_size > 0

        controls = root / 'studio/survey/lab-controls.json'
        previous = sha(root / 'studio/survey/lab.json')
        record = read(controls)
        record['scale']['distance_m'] = 0
        atomic(controls, record)
        failed = await call('survey_fit', image_id='lab')
        assert not failed['ok'] and 'INVALID_SCALE' in failed['errors'][0]
        assert sha(root / 'studio/survey/lab.json') == previous
        changed = await call('project_status')
        assert changed['input_digest'] != state['input_digest']
        assert changed['artifacts']['assets'] == state['artifacts']['assets']


def test_stdio_workflow():
    scratch = BUILD / 'CampusTools'
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as path:
        root = Path(path)
        _project(root)
        asyncio.run(_exercise(root))
