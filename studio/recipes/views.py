"""Merge ENH handoffs while reserving the original camera and album deep links."""
from math import radians, tan
import numpy as np
from campus_studio.core import STUDIO, BUILD, atomic, read
from campus_studio.models import CameraSpec
if __package__:
    from .landscape import xiangyu_axis
else:
    from landscape import xiangyu_axis


def camera(id,name,asset_id,eye,target,fov):
    def unit(p):return p/np.linalg.norm(p)
    forward=unit(np.subtract(target,eye));right=unit(np.cross(forward,[0.,0.,1.]))
    up=np.cross(right,forward)
    f=800/tan(radians(fov/2))
    return CameraSpec(id=id,name=name,asset_id=asset_id,position=eye,target=target,
            width=1600,height=1000,rotation=np.column_stack((right,up,-forward)).round(10).tolist(),
            intrinsics=[[f,0,800],[0,f,500],[0,0,1]]).model_dump(mode='json')


def merge():
    path=STUDIO/'cameras.json'
    views={v['id']:v for v in read(path)}
    # Do not alter either calibrated gate camera. Fit the new civic edges in the printed plates.
    panorama=camera('campus','双院全景',None,[404,-400,456],[-94,-135,4],60)
    views['campus'].update(position=panorama['position'],rotation=panorama['rotation'],
                           target=panorama['target'],ortho_scale=628)
    views['south']['ortho_scale']=411
    views['north']['ortho_scale']=351
    def detail(id,name,aid,eye,target,fov=65):
        views[id]=camera(id,name,aid,eye,target,fov)
    detail('xiangyu','翔宇楼 · 正面','north-xiangyu',xiangyu_axis(-50.4,12.1),xiangyu_axis(2.075,12.1),76)
    detail('xiangyu-3','翔宇楼 · 门廊','north-xiangyu',xiangyu_axis(-39.2,14.1),xiangyu_axis(2.075,14.1),69)
    detail('xiangyu-6','翔宇楼 · 中轴','north-xiangyu',xiangyu_axis(-17.8,2.4),xiangyu_axis(2.075,6.5),83)
    detail('arcade','北楼 · 连拱廊','north-building',[-20,54,3.7],[-26,70,5.1],79)
    detail('ruiting','瑞廷礼堂 · 西山墙','north-ruiting',[-81.5,53.9,2.0],[-69.9,54.3,4.8],78)
    detail('ruiting-east','瑞廷礼堂 · 东门题额','north-ruiting',[-22.1,40.9,2.4],[-29.7,43,5.3],94)
    detail('fansun','范孙楼 · 南立面','north-fansun',[-48,-89,27],[-29,-51,8.3],59)
    detail('boling','伯苓楼 · 南端山墙','north-boling',[-17,-1,2.3],[-11,20,5.7],61)
    detail('court','北院篮球场','north-basketball-court',[-129,68,33],[-105,50,0],68)
    detail('xiangyu-5','翔宇楼 · 南翼','north-xiangyu',[-141,-58,37],[-169,-9,11],71)
    detail('crosswalk','北院横路','north-roads',[-63,-6,2.1],[-94,-2,3.4],81)
    detail('hanying','含英楼 · 凹庭门厅 · 推定','north-hanying',[-75,-3,2.8],[-74.6,-24.5,5.8],80)
    detail('grove','南院 · 梧桐林荫道','south-roads',[-44,-249,2.35],[-89,-245.5,3.7],79)
    detail('dining-door','北区食堂 · 南门 · 推定','north-dining',[-99.8,51,3],[-99.2,67.1,6.1],82)
    detail('stand','西看台 · 主席台','south-stand',[-150,-231,7.1],[-190.7,-232,4.2],74)
    detail('old-gate','老校门','north-old-gate',[20,31,3.2],[5.6,36.9,2.4])
    detail('statue','周恩来铜像与弧墙','north-statue',[-59,11,2.15],[-56.8,19.8,2.4],77)
    detail('grove-axis','北院林苑 · 总理像前步道','north-garden',[-61.88,-1.12,1.64],[-56.57,20.37,2.6],77)
    detail('grove-steppers','校训石后 · 双列踏石','north-roads',[-46.26,-3.61,1.69],[-45.57,3.54,.39],78)
    detail('grove-west','铜像北侧 · 单列石板路','north-roads',[-74.28,-2.76,1.68],[-73.19,4.46,.38],79)
    detail('grove-fork','铜像北侧 · 石板岔路往翔宇广场','north-roads',[-71.86,11.99,1.72],[-78.3,17.83,.66],81)
    detail('grove-square','翔宇广场 · 回望林间岔路','north-roads',[-82.19,19.82,1.68],[-75.35,15.89,.52],80)
    detail('grove-motto','校训石 · 草坪正面','north-garden',[-17.455,-.365,6.55],[-30.466,2.843,1.05],100)
    detail('fansun-path','范孙楼 · 门前步道','north-roads',[-7.36,-23.14,1.68],[-11.88,-42.18,1.58],85)
    detail('well','饮水思源井','north-well',[-15,7.5,2.1],[-9.3,12.6,2.0])
    detail('bell','钟亭 · 广场北缘','north-bell',[-106,18,2.5],[-110.2,27.6,2.35],56)
    detail('relief','院士浮雕墙','north-relief',[-109,4.5,2.9],[-111.6,-8.6,1.7],74)
    detail('memorial','英烈纪念碑 · 位置推定','north-memorial',[-77,-57,2.4],[-76,-50,2.2],78)
    detail('courtyard','翔宇楼 · 内院窗廊','north-xiangyu',[-169,57,18.1],[-153,42,7.4],94)
    detail('back','翔宇楼 · 西面及屋顶','north-xiangyu',[-250,87,46],[-167,23,11],65)
    detail('bridge-entry','北院 · 折梯入口','link-north-stairs',[-88.3,-45.7,2.8],[-96,-54,4.3],91)
    detail('bridge-south','南院 · 折梯及连廊','link-south-stairs',[-111,-108,5.1],[-95,-98,3.6],73)
    detail('court-side','北院篮球架 · 推定','north-basketball-support-1',[-109,44,2.1],[-118.2,53,2],79)
    detail('chuanjian-porch','传鉴楼 · 南入口','south-chuanjian',[-58.3,-234,3.8],[-54,-212,9.4],88)
    detail('gym-door','体育馆 · 门厅与拱券','south-gym',[-67,-184,3.2],[-48,-173,6.7],82)
    detail('south-court','综合楼 · 内庭','south-complex',[-94,-322,3.2],[-48,-323,7.6],81)
    detail('poolside','南院花园 · 花坛和林荫路','south-roads',[-57.4,-249,2.2],[-57.7,-266,2.2],77)
    detail('dining-fan','膳食中心 · 蓝玻璃雨篷','south-dining',[-114.25,-140.16,9.71],[-93.7,-130.1,5.1],86)
    detail('turn','南弯 · 运动剪影墙','south-wall',[-173.3,-302.8,2.6],[-175,-327,2.9],99)
    detail('backstretch','南院 · 看台与南弯','south-track',[-125,-211,37],[-162,-296,6],75)
    detail('chuanjian-west','传鉴楼 · 操场侧通道','south-chuanjian',[-86.44,-217.7,1.71],[-84.43,-195.5,2.3],82)
    detail('north-exit','二纬路 · 北院南门','north-south-gate',[-48.9,-73.5,2],[-47.64,-61.38,1.92],74)
    detail('south-entry','二纬路 · 南院北门','south-north-gate',[-73,-102.84,2.15],[-84.13,-102.24,1.98],74)
    detail('bridge-under','二纬路 · 桥下步行','link-bridge',[-80.15,-77.31,1.68],[-110.42,-74.94,1.68],82)
    for handoff in sorted((BUILD/'revision').glob('*-views.json')):
        for item in read(handoff):
            views[item['id']]=camera(**item)
    atomic(path,list(views.values()))
    print(len(views),'views')


if __name__=='__main__':merge()
