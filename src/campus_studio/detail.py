"""Author additions without turning a design decision into a site observation."""
from .author import Assembly
from .core import STUDIO, Failure, identifier, digest, read, sha
from .evidence import load
from .models import Claim, ComponentSpec, MaterialSpec

NOTE = '据既有工程与现版轮廓推定；尺寸、形制和表面为展示设计，不作为实测记录。'


def _short(key, limit):
    if len(key) <= limit:
        return key
    return key[:limit-9] + '-' + digest(key)[:8]


class Detail(Assembly):
    """Re-running a recipe replaces only its interpretation of a single asset."""
    def __init__(self, asset_id, locator):
        self.id = identifier(asset_id)
        self.paths = [STUDIO / d / (asset_id+'.json') for d in ('assets','evidence')]
        self.original = [sha(p) for p in self.paths]
        a, e = self.asset, self.evidence = load(asset_id)
        if a.authoring != 'parametric':
            raise Failure('AUTHORED_ASSET', asset_id)
        e.claims = [c for c in e.claims if c.status != 'inferred']
        a.claim_ids = [c.claim_id for c in e.claims if c.status == 'accepted']
        a.components = [p for p in a.components if not p.id.startswith('fx-')]
        a.contacts = [c for c in a.contacts if not any(k.split('/')[-1].startswith('fx-')
                      for k in (c.part_id,c.support_id))]
        self.finishes = {}
        present = {p.id for p in a.components}
        for c in e.claims:
            if c.status == 'accepted' and c.field.startswith('finish.'):
                key = c.field.removeprefix('finish.')
                self.finishes[key] = MaterialSpec.model_validate(read(STUDIO / 'materials' / (identifier(key)+'.json')))
        # Rehydrate observed closed leaves before a recipe poses them open again.
        for c in e.claims:
            if c.status != 'accepted' or not c.field.startswith('geometry.'):
                continue
            key = c.field.removeprefix('geometry.')
            if key not in present:
                ids = [c.claim_id]
                if c.value['role'] == 'visual':
                    ids.extend(self.finishes[c.value['material_id']].claim_ids)
                a.components.append(ComponentSpec(id=key, claim_ids=ids, **c.value))
        self._batches = {}
        self.basis(['prior-campus', 'archive'] if a.campus == 'north' else ['prior-campus'], locator, NOTE)

    def omit(self, *ids):
        """Omit a superseded part from display, retaining its evidence."""
        missing = set(ids) - {p.id for p in self.asset.components}
        if missing:
            raise Failure('UNKNOWN_COMPONENT', sorted(missing))
        self.asset.components = [p for p in self.asset.components if p.id not in ids]
        removed = set(ids) | {self.id+'/'+key for key in ids}
        self.asset.contacts = [c for c in self.asset.contacts if c.part_id not in removed and c.support_id not in removed]

    def _claim(self, field, value, unit, sources, locator, uncertainty, method):
        key = _short(self.id+'-'+field.replace('.', '-'), 80)
        if field.startswith('geometry.'):
            # Store the editable geometry once. The record binds the exact transform and role too.
            value = {'sha256': digest(value | {k: list(map(float, value[k])) for k in ('position','rotation')})}
        self.evidence.claims.append(Claim(claim_id=key, asset_id=self.id, field=field, value=value, unit=unit,
            source_ids=sources, locator=locator, method='inferred', status='inferred', uncertainty=NOTE))
        self.asset.claim_ids.append(key)
        return key

    def mat(self, name, color, description, roughness=.7, metallic=0., alpha=1.):
        sources, locator, _ = self.observation
        key = self.material('fx-'+name, description, color, sources, locator, roughness, metallic,
                            alpha=alpha, license='本项目设计配色，无外部图像')
        self.finishes[key].approximation = NOTE
        return key

    def _id(self, name):
        return identifier(_short('fx-'+name.removeprefix('fx-'), 62-len(self.id)))

    def add(self, id, shape, geometry, mat, position=(0,0,0), rotation=(0,0,0), role='visual'):
        return super().add(self._id(id), shape, geometry, mat, position, rotation, role)

    def _batch(self, mat, group):
        k = (mat, group)
        if k not in self._batches:
            suffix = mat.removeprefix(self.id+'-')
            self._batches[k] = self._id(group+'-'+suffix), {}
        return self._batches[k]

    def block(self, mat, base, size, angle=0, group='trim'):
        key, g = self._batch(mat, group)
        if min(size) <= 0:
            raise ValueError((key, base, size))
        g.setdefault('blocks', []).append([*base, *size, angle])
        return key

    def rod(self, mat, start, end, radius, sides=8, group='rail'):
        key, g = self._batch(mat, group)
        if radius <= 0 or sides < 3 or tuple(start) == tuple(end):
            raise ValueError((key, start, end, radius))
        g.setdefault('rods', []).append([start, end, radius, sides])
        return key

    def face(self, mat, points, group='skin'):
        return self.solid(mat, points, [range(len(points))], group)

    def solid(self, mat, vertices, faces, group='body'):
        key, g = self._batch(mat, group)
        verts = g.setdefault('vertices', [])
        offset = len(verts)
        verts.extend(vertices)
        dest = g.setdefault('faces', [])
        for f in faces:
            indices = [int(i)+offset for i in f]
            if len(indices) < 3 or min(indices) < offset or max(indices) >= len(verts):
                raise ValueError((key, indices))
            dest.append(indices)
        return key

    def save(self):
        for (mat, _), (key, data) in self._batches.items():
            self.add(key, 'assembly', data, mat)
        super().save()
