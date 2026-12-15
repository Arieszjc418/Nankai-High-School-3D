"""Explicit authoring transactions. Production consumes the resulting JSON, not these recipes."""
from functools import lru_cache
import numpy as np
from .core import STUDIO, Failure, atomic, identifier, locked, read, sha
from .models import Claim, ComponentSpec, Contact, MaterialSpec
from .evidence import load, validate
from .sources import index
from .survey import osm_data


@lru_cache
def _map():
    return osm_data(index())


def _clean(v):
    if isinstance(v, np.ndarray):
        v = v.tolist()
    if isinstance(v, (list,tuple)):
        return [_clean(x) for x in v]
    if isinstance(v, dict):
        return {k:_clean(x) for k,x in v.items()}
    if isinstance(v, (float,np.floating)):
        return round(float(v),7)
    if isinstance(v, np.integer):
        return int(v)
    return v


class Assembly:
    def __init__(self, asset_id):
        self.id = identifier(asset_id)
        self.paths = [STUDIO / d / (asset_id+'.json') for d in ('assets','evidence')]
        self.original = [sha(p) for p in self.paths]
        self.asset,self.evidence = load(asset_id)
        if self.asset.authoring != 'parametric':
            raise Failure('AUTHORED_ASSET', asset_id)
        self.evidence.claims = [c for c in self.evidence.claims if not c.field.startswith(('geometry.','finish.'))]
        self.asset.claim_ids = [c.claim_id for c in self.evidence.claims if c.status == 'accepted']
        self.asset.components=[]
        self.asset.contacts=[]
        self.finishes={}
        self.observation=None

    @staticmethod
    def node(node_id):
        return _map()[0][node_id].copy()

    @staticmethod
    def way(way_id):
        nodes,ways=_map()
        return [nodes[n].copy() for n in ways[way_id]['nodes']]

    def _claim(self, field, value, unit, sources, locator, uncertainty, method):
        key=self.id+'-'+field.replace('.','-')
        claim=Claim(claim_id=key,asset_id=self.id,field=field,value=value,unit=unit,source_ids=list(dict.fromkeys(sources)),
                    locator=locator,method=method,status='accepted',uncertainty=uncertainty)
        self.evidence.claims.append(claim)
        self.asset.claim_ids.append(key)
        return key

    def material(self, name, description, color, sources, locator, roughness=.73, metallic=0., *, albedo=None, license='原创观测色，无外部图像', uv_m=(1.,1.), alpha=1.):
        key=identifier(self.id+'-'+name)
        if key in self.finishes:raise Failure('DUPLICATE_MATERIAL',key)
        rgb=[round(channel/255.,6) for channel in bytes.fromhex(color.removeprefix('#'))] if isinstance(color,str) else _clean(color)
        note='依据可见光照下的色相与明度作近似；非测色、非材料检测。粗糙度与反射率仅为中性展示设定。'
        cid=self._claim('finish.'+key,rgb,'sRGB',sources,locator,note,'observed')
        self.finishes[key]=MaterialSpec(id=key,surface=description,claim_ids=[cid],uv_m=uv_m,base_color=rgb,albedo=albedo,
                                      roughness=roughness,metallic=metallic,alpha=alpha,approximation=note,license=license)
        return key

    def basis(self, sources, locator, uncertainty):
        self.observation=(sources,locator,uncertainty)

    def add(self,id,shape,geometry,mat,position=(0,0,0),rotation=(0,0,0),role='visual'):
        if not self.observation:raise Failure('UNRESOLVED_EVIDENCE',id)
        if len(self.id+'/'+id)>63:raise Failure('OBJECT_ID_TOO_LONG',id)
        body=dict(shape=shape,geometry=_clean(geometry),position=_clean(position),rotation=_clean(rotation),material_id=mat or 'navigation',role=role)
        claims=[self._claim('geometry.'+id,body,'m,rad',*self.observation,'measured')]
        if mat:claims+=self.finishes[mat].claim_ids
        self.asset.components.append(ComponentSpec(id=id,claim_ids=claims,**body))
        return id

    def box(self,id,mat,size,base,angle=0,role='visual'):
        return self.add(id,'box',{'size':size},mat,base,(0,0,angle),role)

    def poly(self,id,mat,outer,holes=(),z=0,height=0,role='visual'):
        def ring(r):
            r=_clean(r)
            return r[:-1] if r[-1]==r[0] else r
        return self.add(id,'polygon',{'outer':ring(outer),'holes':[ring(h) for h in holes],'height':height},mat,(0,0,z),role=role)

    def mesh(self,id,mat,vertices,faces,role='visual'):
        return self.add(id,'mesh',{'vertices':vertices,'faces':faces},mat,role=role)

    def contact(self,part_id,support_id,points,tolerance=.002):
        self.asset.contacts.append(Contact(part_id=part_id,support_id=support_id,sample_points_local=_clean(points),tolerance_m=tolerance))

    def save(self):
        with locked(self.id):
            if self.original != [sha(p) for p in self.paths]:raise Failure('STALE_INPUT',self.id)
            validate(self.asset,self.evidence,index(),self.finishes,read(STUDIO/'project.json'))
            for key,m in self.finishes.items():
                atomic(STUDIO/'materials'/(key+'.json'),m.model_dump(mode='json'))
            for p,model in zip(self.paths,(self.asset,self.evidence)):
                atomic(p,model.model_dump(mode='json'))
