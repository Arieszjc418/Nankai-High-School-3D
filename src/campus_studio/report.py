"""Offline, human-readable evidence ledger. No privately archived pixels leave the workbench."""
from base64 import b64encode
from html import escape
from .accuracy import outline_metrics
from .core import ROOT, STUDIO, Failure, atomic, read
from .evidence import coverage_report


def validate_visual(reviews):
    path=STUDIO/'visual-review.json'
    if not path.is_file():raise Failure('MISSING_VISUAL_REVIEW')
    signed=read(path)
    diff=set(signed)^set(reviews)
    if diff:raise Failure('VISUAL_COVERAGE_MISMATCH',sorted(diff))
    for k,proof in signed.items():
        review=reviews[k]
        if proof['review_digest']!=review['review_digest']:raise Failure('STALE_VISUAL_REVIEW',k)
        if not (proof['pass'] is True and proof['note'].strip() and proof['sources'] and proof['images'] and
                all(n.endswith('.png') and n in review['files'] for n in proof['images'])):
            raise Failure('UNAPPROVED_VISUAL',k)
    return signed


CSS='''
:root{font:16px/1.72 system-ui,"Noto Sans CJK SC",sans-serif;color:#252334;background:#f7f6f1;--accent:#723366;--rule:#d9d5cc}body{max-width:1120px;margin:0 auto;padding:0 5vw 6rem}a{color:var(--accent);text-underline-offset:.24em}nav,summary,.stats,footer{display:flex;align-items:baseline;gap:1rem;flex-wrap:wrap}nav{padding:1.5rem 0;border-bottom:1px solid var(--rule);justify-content:space-between}nav strong,small,.tag{font-size:.8rem;letter-spacing:.08em;color:#665e6a}nav strong,.tag,b{color:var(--accent)}h1,h2,h3{font-family:serif;line-height:1.3}h1{font-size:clamp(1.9rem,5vw,3.8rem);margin:2.6rem 0 1rem}h2{font-size:1.85rem;margin:3rem 0 1.1rem}h3{font-size:1.25rem}img{width:100%;display:block}figure{margin:2rem 0}figcaption{font-size:.86rem;color:#5e5862;margin-top:.5rem}.lead{font-size:1.1rem;max-width:50em}.stats{gap:2rem;border-block:1px solid var(--rule);padding:1rem 0;margin-top:2rem}.stats b{font:600 1.9rem serif;margin-right:.5rem}.columns{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,350px),1fr));gap:1.25rem}.columns figure{margin:0}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.5rem .8rem;border-bottom:1px solid var(--rule);font-variant-numeric:tabular-nums}th{font-weight:600}details{border-top:1px solid var(--rule)}summary{list-style:none;cursor:pointer;padding:.8rem 0;align-items:center}summary:hover,summary:focus{color:var(--accent)}summary:after{content:'+';margin-left:auto;font-size:1.3rem}details[open]>summary:after{content:'−'}summary b{font-weight:500}summary span{font-size:.8rem;padding:.12rem .6rem;border-radius:1rem;background:#e5ebe7;color:#315441}summary .blocked{background:#ebe5dc;color:#744e35}article{padding:.25rem 1.5rem 1.2rem;background:#fffdf8;border-left:3px solid #ab8aa7;overflow-wrap:anywhere}article summary{font-size:.88rem}ul{padding-left:1.25rem}li{margin:.35rem 0}.sub{font-size:.875rem;color:#5f5a66}code{overflow-wrap:anywhere;font-size:.84em}.break{overflow-wrap:anywhere}footer{padding-top:2rem;margin-top:2.5rem;border-top:1px solid var(--rule)}.scroller{overflow:auto}thead{white-space:nowrap}.route{margin:.25rem 0} @media(max-width:600px){:root{font-size:15px}article{padding:.25rem .8rem}.stats{gap:.8rem}summary{gap:.4rem}td,th{padding:.45rem .3rem}}@media print{details>*{display:block!important}nav{display:none}article{break-before:avoid}}
'''


def atlas_lettering():
    fonts = ROOT / 'assets/fonts'
    def face(role):
        encoded = b64encode((fonts/f'Atlas{role}.woff2').read_bytes()).decode('ascii')
        return f'@font-face{{font-family:Atlas{role};src:url(data:font/woff2;base64,{encoded}) format("woff2");font-weight:600}}'
    licenses = '\n'.join((fonts/f).read_text() for f in ('Atlas-OFL.txt', 'MaShanZheng-OFL.txt'))
    return (f'/*! {licenses} */\n' + face('Serif') + face('Wordmark') +
            'h1,h2,h3{font-family:AtlasSerif,"Noto Serif CJK SC",STSong,serif;font-weight:600}'
            'nav strong{font:600 1.6rem/1.3 AtlasWordmark;letter-spacing:.035em;color:var(--accent)}'
            'nav small{letter-spacing:.12em}p.lead{max-width:48em}')


def cite(ref):
    label=escape(ref.title)
    if ref.url:
        label=f'<a href="{escape(ref.url,quote=True)}" rel="noreferrer">{label}</a>'
    date=ref.captured_at or ('发布 '+str(ref.published_at) if ref.published_at else '日期未定')
    return (f'<li><code>{ref.id}</code>　{label}　{escape(ref.author or ref.publisher)} · {date}'
            f'<br><small>{escape(ref.license)}　SHA-256 {ref.sha256}</small></li>')


def asset_section(row,e,refs,signed,review):
    status={'partial':'部分重建','blocked':'资料不足','complete':'本项已建'}[row['status']]
    claims=[c for c in e.claims if c.status=='accepted']
    inferred=[c for c in e.claims if c.status=='inferred']
    if row['inferred']:
        status = '含推定补建'
    sources={i for c in e.claims for i in c.source_ids}
    text=[f'<details id="{row["id"]}"><summary><span class="{row["status"]}">{status}</span><strong>{escape(row["name"])}</strong><small>{len(row["built"])} 个可见构件</small></summary><article>']
    if signed:
        text.append('<h3>独立视觉复核</h3><p>'+escape(signed['note'])+'</p>')
        sources.update(signed['sources'])
        text.append(f'<p class="sub">指定接触检查 {review["samples"]} 点 · 标准回读最大顶点差 {review["max_gap_m"]*1000:.4f} mm · 网格岛分离提示 {review["detached_islands"]} 处。复核图：{escape("、".join(signed["images"]))}。</p>')
    if inferred:
        text.append(f'<h3>推定补建 · {len(row["inferred"])} 个可见对象</h3>')
        for basis in dict.fromkeys(c.locator for c in inferred):
            text.append(f'<p>{escape(basis)}</p>')
        text.append('<details><summary>补建对象编号</summary><p class="sub">'+escape('、'.join(row['inferred']))+'</p></details>')
    if row['missing']:
        text.append('<h3>未核实</h3><ul>'+''.join(f'<li>{escape(x)}</li>' for x in dict.fromkeys(row['missing']))+'</ul>')
    for k,v in row['conflicts'].items():text.append(f'<p><b>存在冲突</b>　{escape(k)}：{escape(" / ".join(v))}</p>')
    text.append('<p><b>补证方向</b>　'+escape(e.next_source)+'</p>')
    if claims:
        text.append('<details><summary>判读与测量依据</summary>')
        grouped={}
        for c in claims:
            loc=(c.locator,tuple(c.source_ids),c.uncertainty)
            label=c.value if c.field.startswith('observation.') and isinstance(c.value,str) else c.field
            grouped.setdefault(loc,[]).append(label)
        for (loc,ids,uncertainty),labels in grouped.items():
            text.append(f'<p>{escape(" · ".join(labels))}<br><small>{escape(loc)} ／ {escape(uncertainty)} ／ {escape(", ".join(ids))}</small></p>')
        text.append('</details>')
    if sources:
        text.append(f'<details><summary>原始资料与出处 · {len(sources)}</summary><ol>')
        text.extend(cite(refs[i]) for i in sorted(sources));text.append('</ol></details>')
    text.append('</article></details>')
    return ''.join(text)


def height_samples():
    north=read(STUDIO/'survey/north-elevations.json')['assets']
    south=read(STUDIO/'survey/south-elevations.json')
    rows={}
    # Use the lifted façade picks, not the highest vertex or an assumed storey height.
    for key,side,feature,mark in [
        ('north-xiangyu','east_center','silhouette','主檐顶'),
        ('north-boling','east','top','两翼平顶外缘'),
        ('north-fansun','east','levels','栏板顶'),
        ('north-building','south','belt','压顶上'),
        ('north-xizhai','second_east','tile','瓦口'),
    ]:
        face=north[key]['facades'][side]
        samples=face['features'][feature]
        height=samples['z_m'][samples['labels'].index(mark)]
        notes=' '.join(v for v in face['uncertainty'].values() if isinstance(v,str))
        rows[key]=(height, face['datum']+' → '+mark, notes, [face['source_id']])
    west=north['north-ruiting']['facades']['west']
    height=max(z for x,z in west['features']['parapet']['xz_m'])
    rows['north-ruiting']=(height,west['datum']+' → 端墙最高缘',west['uncertainty']['detail_m'],[west['source_id']])
    roof=north['north-hanying']['roof']['transfer']
    rows['north-hanying']=(roof['median_m'],'局部地面 → 屋顶边缘',
        f'航拍转算，选取的边缘点为 {min(roof["h_m"]):.1f}–{max(roof["h_m"]):.1f} m，非误差上限。',[roof['source_id']])
    stations=[v['source_id'] for v in south['calibrations'].values()]
    for key,asset in south['assets'].items():
        rows[key]=(asset['height_m'],asset['height_to'],f'工作误差约 ±{asset["height_uncertainty_m"]:g} m。',stations)
    return {key:{'height_m':h,'reference':datum,'limits':limits,'source_ids':ids}
            for key,(h,datum,limits,ids) in rows.items()}


def create_report(folder,data,refs,manifest,reviews,signed):
    coverage=coverage_report(data);rows=coverage['assets']
    measurements={i:read(STUDIO/f'survey/{i}.json') for i in ['north','south']}
    photos=outline_metrics(refs,reviews['north-east-gate'])
    heights={k:v for k,v in height_samples().items() if k in signed}
    coverage.update(scope='evidence-and-reviewed-geometry',visual_review=signed,gate_registration=photos,height_samples=heights,
                    audit={k:{f:r[f] for f in ['samples','max_gap_m','detached_islands','raw_qa_pass']} for k,r in reviews.items()},
                    map_residuals={i:r['metrics'] for i,r in measurements.items()},routes={r.id:r.reason for r in manifest.routes})
    atomic(folder/'coverage.json',coverage)
    sections=[]
    def add(html):sections.append(html)
    add(f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>南开中学 · 双院重建依据</title><style>{CSS}{atlas_lettering()}</style></head><body>
<nav><strong>天津南开中学</strong><small>双院建筑图志</small><a href="Nankai-Campus.html">三维漫游</a><a href="#north">北院</a><a href="#link">天桥</a><a href="#south">南院</a><a href="coverage.json">数据清单</a></nav>
<h1>南北两院 · 重建依据</h1><p class="lead">天津市南开中学本部，南开四马路 22 号与 36 号。资料截止 {escape(read(STUDIO/'project.json')['observations_through'])}。{escape(manifest.notice)}</p>
<div class="stats"><span><b>{len(reviews)} / {len(rows)}</b>已有可见构件</span><span><b>{sum(len(x['built']) for x in rows):,}</b>可编辑对象</span><span><b>{len(refs)}</b>资料记录</span><span><b>{len({s.sha256 for s in refs.values()})}</b>不同文件</span></div>
<figure><a href="Nankai-Panorama.png"><img src="Nankai-Panorama.png" alt="两院重建全景"></a><figcaption>双院模型 · 中性日景。<a href="Nankai-Plan.png">查看带编号的总平面图</a></figcaption></figure>
<h2>如何读这份模型</h2><p>优先采用现版定位、建筑开口和量测高度。参考原双院工程及 Arieszjc418 的北院 v0.11 补建图像背后不可见的部分。几何对象编号以 fx- 开头的为推定项；补建不会消除原始资料的缺口。“未核实”说明哪些细节不能当成实测，并不表示模型没有这一部分。</p>
<p>卫星图能辨别连片树冠，不能据此逐株定位。参考两院冠斑、北院航拍和现场反馈，以高大梧桐为主，保留其他乔灌木。林下步道、树种分布、数量及高度为展示推定。砖石、木纹、草坪和树皮使用自绘底色、切线法线及遮蔽／粗糙度／金属度贴图，保留照片取色依据，不将纹理或反射当成新增测量。</p>
<p>室内空间、路灯座椅、篮架形制和桥梯细部为展示复原。接触检查只反映模型装配，不能证明现场锚固、结构安全或可通行性。</p>
<p>北院东门保留照片描摹。校训石和主要楼名以<a href="https://github.com/googlefonts/mashanzheng">马善政楷书</a>重排，部分繁体铭刻用<a href="https://github.com/lxgw/LxgwWenKai">霞鹜文楷</a>，不作为原作者笔迹。图志标题及标注采用 <a href="https://github.com/notofonts/noto-cjk">Noto Serif / Sans CJK SC</a>。上述字体均采用 SIL OFL 1.1 许可。</p>
<div class="columns"><figure><img loading="lazy" src="Xiangyu.png" alt="翔宇楼正面"><figcaption>北院 · 翔宇楼正面</figcaption></figure><figure><img loading="lazy" src="Chuanjian.png" alt="传鉴楼"><figcaption>南院 · 传鉴楼</figcaption></figure></div>
<h2>配准与误差</h2><p>两张卫星图各自定标，东门地图点为相对原点，东、北、高以米计。地图候选轮廓不提供高度，图像上的屋顶、树冠和图标不作地面控制点。留出误差是与地图对应点的差值，不等于现场精度。</p><div class="scroller"><table><thead><tr><th>分区</th><th>像素 / 米</th><th>拟合 RMS</th><th>留出 RMS</th><th>留出最大差</th></tr></thead><tbody>''')
    for key,name in [('north','北院'),('south','南院')]:
        record=measurements[key];fit,hold=record['metrics']['fit'],record['metrics']['holdout']
        add(f'<tr><td>{name}</td><td>{record["ppm"]:.1f}</td><td>{fit["rms_m"]:.2f} m（{fit["n"]} 点）</td><td>{hold["rms_m"]:.2f} m（{hold["n"]} 点）</td><td>{hold["max_m"]:.2f} m</td></tr>')
    add('</tbody></table></div><h3>北院东门 · 全幅同机位</h3><p>两张原照联合拟合，留出的角点不参加拟合。主点与畸变未经独立标定，尺度敏感范围约 ±13%。'+escape(photos['scope'])+escape(photos['selection'])+'</p><div class="columns">')
    for media in manifest.media:
        if media.kind!='reference':continue
        rec=photos['views'][media.id];r=rec['rms_px']
        add(f'<figure><img loading="lazy" src="{escape(media.file)}" alt="{escape(media.title)}"><figcaption>{escape(media.title)} · <a href="{escape(media.url)}">{escape(media.attribution)}</a><br>拟合 {r["fit"]:.2f} px · 留出 {r["holdout"]:.2f} px · 局部轮廓 IoU {rec["iou"]:.3f}</figcaption></figure>')
    add('</div><p><a href="Nankai-Campus.html#compare">正照滑动对照</a>　<a href="Nankai-Campus.html#gate-oblique">斜照滑动对照</a></p><p>其他建筑的航拍投影、立面比例及竖向量测只用于可辨方向，不作为已解算的完整照片相机。无独立标定处不提供相似度分数。</p>')
    add('<h2>立面相对高度</h2><p>地脚、门台、檐口、山墙各有不同基准，表内高度不是整楼最高点，也不代表楼板间距。北院用立面图和近正照换算，含英楼用斜航拍投影；南院用两张场侧照片 A、B 交叉核对。两机位共用地图尺度，误差范围不是统计置信区间。</p>')
    for key,pick in heights.items():
        links='、'.join(f'<a href="{escape(refs[i].url)}">{i}</a>' if refs[i].url else i for i in pick['source_ids'])
        add(f'<details><summary><b>约 {pick["height_m"]:.1f} m</b><strong>{escape(data[key][0].name)}</strong></summary><article><p>{escape(pick["reference"])}</p><p>{escape(pick["limits"])}</p><small>原片或图稿　{links}</small></article></details>')
    add('<h2>漫游范围</h2>')
    for r in manifest.routes:
        add(f'<p class="route"><b>{escape(r.name)}</b>　{escape(r.reason or "模型内可通行，不作为实地通行建议。")}</p>')
    add('<h2>逐项核查</h2><p>几何审查、视觉核查和资料完整度各自记录。通用检测把相互分开的路面、图斑、题字等视为孤岛，分离提示有保留。指定支撑点的装配容差为 2 毫米，与测绘误差无关。基础色据图取样，表面粗糙度和反射为渲染近似。</p>')
    flagged=sum(not r['raw_qa_pass'] for r in reviews.values())
    add(f'<p>本版有 {flagged} 项未通过通用单体连通检查。逐项复核见下方；未声明接触的部分不能据此推断已验证承重或落地。</p>')
    for key,label in [('north','北院'),('link','跨二纬路'),('south','南院')]:
        add(f'<h3 id="{key}">{label}</h3>')
        for row in rows:
            if row['campus']!=key:continue
            k=row['id'];add(asset_section(row,data[k][1],refs,signed.get(k),reviews.get(k)))
    add(f'<footer><p class="break">{escape(read(STUDIO/"survey/GateBuild.json")["attribution"])}</p><p>校园平面：<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors · ODbL 1.0</a>。原图的链接不代表重分发授权。其他照片仅用于内部判读，本地报告不附受限原片。</p></footer></body></html>')
    atomic(folder/'evidence-report.html',''.join(sections).encode())
