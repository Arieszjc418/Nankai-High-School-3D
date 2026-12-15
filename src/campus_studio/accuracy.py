"""Registered image-space checks, explicitly separate from survey accuracy."""
import numpy as np
import cv2
from PIL import Image
from .core import BUILD, ROOT, STUDIO, Failure, atomic, read
from .sources import source_path


def outline_metrics(refs,review):
    masks=read(STUDIO/'survey/gate-mask.json')
    bundle=read(STUDIO/'survey/GateBuild.json')['bundle']
    measurements={v['source_id']:v['rms_px'] for v in bundle['views']}
    images={}
    out=BUILD/'reviews/registration';out.mkdir(parents=True,exist_ok=True)
    for record in masks['views']:
        src=record['source_id'];render=ROOT/review['folder']/('photo-'+record['id']+'.png')
        with Image.open(source_path(refs[src])) as orig:
            if list(orig.size)!=record['native_size']:raise Failure('INVALID_SCALE',src)
            photo=orig.convert('RGB').resize(record['display_size'],Image.Resampling.LANCZOS)
        with Image.open(render) as painted:
            im=np.array(painted.convert('RGB'),dtype=np.int16)
        h,w=im.shape[:2];sx,sy=np.divide((w,h),record['display_size'])
        def mask(points):
            coords=np.rint(np.multiply(points,[sx,sy])).astype(np.int32)
            return cv2.fillPoly(np.zeros((h,w),np.uint8),[coords],1).astype(bool)
        active=mask(record['area'])
        for poly in record['exclude']:active &= ~mask(poly)
        truth=mask(record['hull']) & active
        # A uniform, non-emitting studio background. The camera and display
        # resolution are fixed before picking; never fit an offset to this mask.
        background=np.median(im[:12,:,:],axis=(0,1))
        predicted=(np.abs(im-background).max(2)>8)&active
        union=np.logical_or(predicted,truth).sum()
        if not union:raise Failure('EMPTY_MASK',src)
        mismatch=np.zeros((h,w,4),np.uint8)
        mismatch[~active]=[14,17,28,144]
        mismatch[predicted & ~truth]=[251,91,32,204];mismatch[truth & ~predicted]=[31,226,235,204]
        plate=photo.convert('RGBA');plate.alpha_composite(Image.fromarray(mismatch).resize(plate.size,Image.Resampling.NEAREST))
        plate.save(out/(src+'.png'))
        images[src]={'rms_px':measurements[src],'iou':round(float((predicted&truth).sum()/union),4),
                     'review_size':[w,h],'union_px':int(union),'selected_px':int(active.sum())}
    result={'scope':masks['metric'],'selection':masks['selection'],'views':images}
    atomic(out/'outline.json',result)
    return result
