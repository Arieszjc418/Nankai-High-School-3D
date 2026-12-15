from datetime import date
import math
from typing import Annotated, Literal, Self
from pydantic import Field, JsonValue, model_validator
from .core import Strict

Id = Annotated[str, Field(pattern=r'^[a-z][a-z0-9-]{0,79}$')]
Text = Annotated[str, Field(min_length=1)]
Vec2 = tuple[float, float]
Vec3 = tuple[float, float, float]
Mat3 = tuple[Vec3, Vec3, Vec3]
IDs = Annotated[list[Id], Field(min_length=1)]


class SourceInput(Strict):
    id: Id
    url: str | None = None
    local_origin: str | None = None
    publisher: Text
    captured_at: date | None
    published_at: date | None
    campus_identity: Text
    license: Text
    redistribution: Literal['allowed', 'unknown', 'reference_only']
    kind: Literal['photo','document','map','lead']
    title: Text
    author: str | None = None
    search_terms: list[str] = []
    origin_id: Id | None = None

    @model_validator(mode='after')
    def provenance(self) -> Self:
        if bool(self.url) == bool(self.local_origin):
            raise ValueError('supply exactly one URL or archived file')
        if self.url and not self.url.startswith(('https://','http://')):
            raise ValueError('HTTP(S) required')
        return self


class SourceRecord(SourceInput):
    schema_version: Literal[1] = 1
    sha256: Annotated[str, Field(pattern='^[0-9a-f]{64}$')]
    media_type: Text
    accessed_at: date
    path: Text
    transport_authenticated: bool | None = None


class Claim(Strict):
    claim_id: Id
    asset_id: Id
    field: Text
    value: JsonValue
    unit: str | None
    source_ids: list[Id]
    locator: Text
    method: Literal['observed','documented','measured','inferred']
    status: Literal['accepted','conflicting','unknown','inferred']
    uncertainty: Text

    @model_validator(mode='after')
    def basis(self) -> Self:
        if (self.status == 'inferred') != (self.method == 'inferred'):
            raise ValueError('a reconstruction cannot be reported as an observation')
        if self.status in ('unknown','conflicting'):
            if self.value is not None:
                raise ValueError('unresolved claim must have null value')
            return self
        if not self.source_ids or self.value is None:
            raise ValueError('missing observation')
        def numeric(v):
            if isinstance(v, (int, float)):
                if not math.isfinite(v):
                    raise ValueError('non-finite measurement')
                return True
            if isinstance(v, (dict, list)):
                return any([numeric(x) for x in (v.values() if isinstance(v, dict) else v)])
            return False
        if (numeric(self.value) or self.method == 'measured') and not self.unit:
            raise ValueError('quantity requires units')
        return self


class Evidence(Strict):
    schema_version: Literal[1] = 1
    asset_id: Id
    claims: list[Claim]
    missing: list[Text]
    next_source: Text


class ComponentSpec(Strict):
    id: Id
    shape: Literal['polygon','box','facade','roof','arch','beam','stairs','arc','line','ring','mesh','assembly']
    geometry: dict[str,JsonValue]
    position: Vec3
    rotation: Vec3
    material_id: Id
    claim_ids: IDs
    role: Literal['visual','collision','walkable','reference']


class Contact(Strict):
    part_id: Text
    support_id: Text
    sample_points_local: Annotated[list[Vec3],Field(min_length=1)]
    tolerance_m: Annotated[float,Field(gt=0)]


class AssetSpec(Strict):
    schema_version: Literal[1] = 1
    id: Id
    name: Text
    campus: Literal['north','south','link']
    kind: Text
    claim_ids: list[Id]
    frame: Literal['E,N,H']
    components: list[ComponentSpec]
    contacts: list[Contact]
    authoring: Literal['parametric','authored']


class MaterialSpec(Strict):
    schema_version: Literal[1] = 1
    id: Id
    surface: Text
    claim_ids: IDs
    uv_m: Vec2
    base_color: Vec3
    albedo: Id | None = None
    design_source: Id | None = None
    use_alpha: bool = False
    normal: Id | None = None
    orm: Id | None = None
    alpha: Annotated[float, Field(ge=0,le=1)] = 1
    metallic: Annotated[float, Field(ge=0,le=1)] = 0
    roughness: Annotated[float, Field(ge=0,le=1)]
    approximation: Text
    license: Text

    @model_validator(mode='after')
    def limits(self) -> Self:
        if self.use_alpha and (self.albedo is None or self.alpha != 1.):
            raise ValueError('texture alpha requires albedo without scalar attenuation')
        if min(self.uv_m) <= 0 or any(not 0 <= c <= 1 for c in self.base_color):
            raise ValueError('invalid material units')
        return self


class CameraSpec(Strict):
    id: Id
    name: Text
    position: Vec3
    rotation: Mat3
    width: Annotated[int,Field(gt=0)]
    height: Annotated[int,Field(gt=0)]
    intrinsics: Mat3 | None = None
    ortho_scale: float | None = None
    target: Vec3
    asset_id: Id | None = None
    photo_id: Id | None = None

    @model_validator(mode='after')
    def projection(self) -> Self:
        if (self.intrinsics is None) == (self.ortho_scale is None):
            raise ValueError('choose intrinsics or orthographic scale')
        if self.ortho_scale is not None and self.ortho_scale <= 0:
            raise ValueError('invalid scale')
        return self
