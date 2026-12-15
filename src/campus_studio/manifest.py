"""Public data is glTF (+X east / +Y up / -Z north), including CameraSpec bases."""
from typing import Literal
from .core import Strict, ROOT, atomic
from .models import CameraSpec, Id, Vec2, Vec3


class Frame(Strict):
    crs: Literal['EPSG:32650']
    origin_lonlat: Vec2
    origin: str
    blender: Literal['E,N,H']
    gltf: Literal['E,H,-N']
    unit: Literal['m']


class Summary(Strict):
    id: Id
    name: str
    kind: str
    campus: Literal['north','south','link']
    status: Literal['complete','partial','blocked']
    count: int
    missing: list[str]
    claim_ids: list[Id]


class MapFeature(Strict):
    asset_id: Id
    kind: Literal['polygon','path','point']
    rings: list[list[Vec2]]


class Surface(Strict):
    asset_id: Id
    component_id: Id
    role: Literal['collision','walkable']
    positions: list[float]
    indices: list[int]


class Route(Strict):
    id: Id
    name: str
    points: list[Vec3]
    reason: str | None


class Navigation(Strict):
    surfaces: list[Surface]


class Media(Strict):
    id: Id
    view_id: Id
    title: str
    file: str
    attribution: str
    url: str | None
    kind: Literal['reference','render']


class CampusManifest(Strict):
    schema_version: Literal[1]
    frame: Frame
    assets: list[Summary]
    views: list[CameraSpec]
    unavailable: dict[str,str]
    map: list[MapFeature]
    routes: list[Route]
    navigation: Navigation
    media: list[Media]
    notice: str
    attribution: str


if __name__ == '__main__':
    atomic(ROOT / 'web' / 'manifest.schema.json', CampusManifest.model_json_schema())
