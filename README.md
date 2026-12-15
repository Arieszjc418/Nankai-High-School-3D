# 天津市南开中学 · 南北两院三维漫游

非官方校园复原。可以从北院东门步行到翔宇楼，经二纬路天桥进入南院，沿跑道走到传鉴楼。模型包含 123 个机位、六条漫游路线和两张可同机位对照的东门照片。

**直接游览北院 v0.11**：在 [Releases](https://github.com/Arieszjc418/Nankai-High-School-3D/releases/tag/v0.11) 下载 `Beiyuan-011-Xiangyu.zip`，解压后打开 `outputs/Nankai-Xiangyu.html`。以下双院版从源码构建，不会覆盖旧版。

![双院版的翔宇楼、周恩来铜像、天桥、校门、礼堂、拱廊和操场](assets/campus-details.jpg)

## 生成双院离线版

在 Linux 上安装 [uv](https://docs.astral.sh/uv/)、Node.js 24.2 或更高版本（含 npm）和 Blender 5.3.1，确保 `blender` 在 `PATH` 中。从仓库根目录运行：

```sh
npm --prefix web ci
uv run --locked campus preview
```

用支持 WebGL 2 的浏览器打开 `.build/preview/Nankai-Campus.html`。模型、图册、字体和程序已嵌入，复制这一个文件即可离线游览。同目录的 `.blend` 可用 Blender 编辑，`.glb` 可导入其他三维工具。预览会在后台构建模型并渲染八张图，重新运行时请将手工编辑的成品另存。

- **F** 切换步行，**WASD** 移动，拖动转向。走近校门自动开门，离开后合拢。手机上点「步行」后使用屏幕方向键。
- **M** 打开地图；**B** 对照东门实拍；**G** 打开图册。可在文件地址末尾加 `#xiangyu`、`#bridge`、`#southgate` 或 `#track` 直达相应地点。

## 模型范围与资料

`studio/assets/` 和 `studio/materials/` 保存可编辑的米制构件及材质，`studio/recipes/` 保存细化脚本。`studio/evidence/` 区分实景依据、推定和待核内容。清单 56 项中建模 54 项；西楼、金牌楼的独立身份未定，未重复建楼。树木、部分背立面、室内与高差有推定，不代表实测或现场通行条件。

`studio/references/index.json` 记录出处和摘要。只随仓库分发标为 `allowed` 的原件；没有转载授权的照片、视频和本地档案不随仓库分发。`preview` 校验公开素材后生成预览，不等于正式审查通过。`campus release` 仍要求完整原片和独立验收，不是公开仓库的构建命令。

- 平面数据 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，采用 ODbL 1.0。
- Wikimedia Commons 照片：[东门正面](https://commons.wikimedia.org/wiki/File:East_Gate_of_Tianjin_Nankai_Middle_School_North_Campus_20260707.jpg)、[东门斜视](https://commons.wikimedia.org/wiki/File:East_Gate_of_Tianjin_Nankai_Middle_School_North_Campus_20260620.jpg)、[伯苓楼](https://commons.wikimedia.org/wiki/File:Boling_Building_of_Tianjin_Nankai_High_School_20260707.jpg) © 1969社论；[情系南开钟碑](https://commons.wikimedia.org/wiki/File:情系南开钟碑.jpeg) © Jht14。照片及据东门照片描摹、着色的题字与门徽沿用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。
- 字体及子集的 SIL OFL 1.1 声明见 [assets/fonts](assets/fonts)。Blender 导出和检查脚本来自 [EL4CTEO/blender-skills](https://github.com/EL4CTEO/blender-skills/tree/ab56338e2c785a959d99fbaf31424e3dbae301fd)，保留 [MIT 许可](.omp/skills/LICENSE)。

## 验证

```sh
uv run --locked pytest tests/
# bpy、bmesh 夹具使用 Blender 自带的 Python
uv run --locked campus verify fixtures --cases contacts,materials,export,addon --resolution 256
npm --prefix web run check
npm --prefix web run test:unit
# 生成预览后，在无头 Chromium 中检查桌面、触屏与六条路线
npm --prefix web exec -- playwright install chromium
CAMPUS_DELIVERY_DIR="$PWD/.build/preview" npm --prefix web run test:browser
```
