# AprilTag 36h11 + ColorCal 打印包

生成日期：2026-12-24　｜　Tag family：`tag36h11`（ID 0–586）

**在线打印库（GitHub Pages）：** <https://deeps-touch.github.io/apriltag-print-pack/>  
**在线使用说明：** <https://deeps-touch.github.io/apriltag-print-pack/guide.html>  
**源码仓库：** <https://github.com/Deeps-Touch/apriltag-print-pack>  
**给另一个 AI 的使用包：** `AprilTag_ColorCal_Usage_Kit_2026-12-24.zip`（约 372 KB，含说明、脚本、示例、manifest；解压即用）

这是一套给 **120㎡ 三室两厅 / 多设备 3DGS** 用的打印文件：A3/A4 黑白 AprilTag、A4 可裁剪小码、3 张 A3 主色板 + 5 张 A4 便携色板。所有页面都是精确 A3 / A4 尺寸，按 100% 实际大小打印即可，**不要缩放**。

> 当前校验状态：**90 / 90 个打印页全部通过**；192 个场景 Tag、32 个色板锚点均由 `pupil-apriltags`（官方 AprilTag 3）与 OpenCV 两个解码器逐页解码，ID 集合与预期完全一致；PDF 页面尺寸误差 ≤ 0.05 mm。详见 `verify/verification_summary.txt`。

---

## 0. 在线打印库（GitHub Pages）

打开 <https://deeps-touch.github.io/apriltag-print-pack/> 可以：

- 按 **纸张**（A3 / A4 / 全部）和 **类型**（黑白单码 / 黑白小码拼版 / 彩色校准板）筛选；
- 搜索 **编号、角色名、现场称呼、别名、罗马音、作品名、Tag ID**，例如 `A301`、`A4-S01-03`、`小祥`、`sakiko`、`mujica 祥子`、`#72`、`母鸡卡`；
- 单张勾选，或“全选当前”；直接“下载当前筛选”会把当前结果 **在浏览器里合并成一个 PDF**（保留每页原始 A3/A4 尺寸）；
- 把所选单页打成 ZIP，或一键下载整包 ZIP；
- 每张纸都有缩略图和单页 PDF 预览，链接可直接分享，例如：  
  `?paper=A4&kind=bw_cut`（只看 A4 小码拼版）、`?kind=color`（只看色板）、`?q=A301`（直接搜 A3-01）、`?select=A3-01,CC-A3-01`（预选两张）。

站点是纯静态的：`docs/index.html` + `docs/app.js` + `docs/styles.css` + 每页一个单页 PDF（`docs/sheets/`）和缩略图（`docs/thumbs/`）。PDF 合并用 `pdf-lib`、ZIP 用 `JSZip`，都在浏览器本地完成，不需要服务器或上传文件。

### 0.1 色板和 AprilTag 怎么用？（给人类，也给另一个 AI）

完整说明在 **[USAGE.md](USAGE.md)**（在线版：<https://deeps-touch.github.io/apriltag-print-pack/guide.html>），给另一个 AI 的现成提示词在 **[AI_PROMPT.md](AI_PROMPT.md)**。

- **最小使用包**：`AprilTag_ColorCal_Usage_Kit_2026-12-24.zip`（约 372 KB）—— `README.md`（= USAGE.md）、`AI_PROMPT.md`、三个 manifest（含 `print_compensation.json`）、5 个脚本、示例 Tag 图 / 色板图 / 采样 JSON / 合成第二设备 JSON / 补偿配置、三份自测摘要。把整个 ZIP 发给另一个 AI，让它先读 `README.md`。
- **新增脚本**（仓库 `scripts/` 和 ZIP 里都有）：
  - `tag_detect_image.py`：照片 → 检测 `tag36h11` → 输出 ID、纸页编号、角色名、`black_mm`、四角坐标；调试图里会用橙色标出 500–531 色板锚点。
  - `colorcal_sample.py --device "相机_镜头_模式"`：色板照片 → 识别板号 → 采样 42 个色块 → JSON。
  - `fit_color_correction.py`：多台设备的采样 JSON → 每设备线性 RGB 3×3 + bias CCM、`.cube` LUT、`fit_summary.json`（before/after ΔE）。
  - `lookup.py`：编号 / 角色 / 别名 / 作品 / Tag ID 模糊查名。
- **一句话流程**：Tag 图用 `tag_detect_image.py` 查身份与尺寸 → 按 ID 自己的 `black_mm` 做 PnP / 尺度；色板图每台设备拍同一张 → `colorcal_sample.py` 采样 → `fit_color_correction.py` 拟合 → 用 CCM/LUT 处理该设备所有训练帧 → 再进 3DGS。**色板锚点 500–531 不进入场景坐标表；打印色板只做相对一致性，不是绝对色准。**
- **打印小了/大了（整批 0.5%–1%）**：不用重印，量黑边告诉 AI 或填网页计算器 <https://deeps-touch.github.io/apriltag-print-pack/compensation.html>；也可以跑 `python scripts/print_compensation.py set --a3-actual 198.5`。写入 `manifest/print_compensation.json` 后**默认自动生效**：`tag_detect_image.py` 的 `black_mm` 变成有效尺寸，同时保留 `nominal_black_mm`；不写文件或 `enabled:false` 就按标称 200/140/40 mm。**只缩放打印物理尺寸，墙面实测距离不乘这个比例；色板采样不需要补偿。** 详见 `USAGE.md` §2.8。

---

## 1. 先看这个：要发给商家什么

只发下面 5 个 PDF（都在本目录根下）：

| 文件 | 纸张 | 页数 | 内容 |
|---|---|---:|---|
| `00_Print_Shop_Instructions.pdf` | A4 | 1 | 给商家的打印说明，先看这一页 |
| `01_A3_BW_Tags_30p.pdf` | A3 | 30 | A3 黑白单码，一页一码 |
| `02_A4_BW_Tags_52p.pdf` | A4 | 52 | 前 42 页 A4 单码；后 10 页每页 12 枚可裁剪小码 |
| `03_A3_ColorCal_3p.pdf` | A3 | 3 | A3 彩色主色板，每页 4 个 AprilTag 锚点 |
| `04_A4_ColorCal_5p.pdf` | A4 | 5 | A4 彩色便携色板，每页 4 个 AprilTag 锚点 |

**给商家的一句话模板：**

> 你好，打印附件 4 个打印 PDF（30 页 A3 黑白、52 页 A4 黑白、3 页 A3 彩色、5 页 A4 彩色），全部单面，按 **100% 实际大小** 输出，关闭“适应页面 / 缩小过大 / 自动缩放”，不要加边框、不要改色、不要拼版。A4 黑白后 10 页的虚线是客户自己裁剪的，请不要代裁。具体纸张和注意事项见 `00_Print_Shop_Instructions.pdf`。

**不要**把整个文件夹或 `.zip` 直接丢给印厂：里面还有脚本、预览图、校验 JSON，容易造成误会。

**报价参考（你之前的询价）：** A3 黑白 30 张 4.2 元；A3 彩色 3 张 1.2 元；A4 黑白 52 张 3.64 元；A4 彩色 5 张 1 元；合计 10.04 元包邮。这个价位大概率是普通薄纸；如不加钱换 160–200g 哑光纸，打印后请务必自己裱到 KT 板 / 泡沫板 / 硬卡纸上。

---

## 2. 尺寸、编号与版面

| 类型 | 数量 | 纸页编号 | Page code | Tag ID / 锚点 ID | 黑边 | 白边（每边） | 外框 |
|---|---:|---|---|---|---:|---:|---:|
| A3 黑白单码 | 30 页 × 1 | `A3-01`～`A3-30` | 30 | 0–29 | 200 mm | 25 mm | 250 mm |
| A4 黑白单码 | 42 页 × 1 | `A4-01`～`A4-42` | 42 | 30–71 | 140 mm | 17.5 mm | 175 mm |
| A4 可裁剪小码 | 10 页 × 12 | `A4-S01`～`A4-S10` | 10 | 72–191 | 40 mm | 5 mm + 1 mm 裁切余量 | 50 mm |
| A3 彩色主色板 | 3 页 × 4 锚点 | `CC-A3-01`～`CC-A3-03` | 3 | 500–511 | 32 mm | 4 mm | 40 mm |
| A4 便携色板 | 5 页 × 4 锚点 | `CC-A4-01`～`CC-A4-05` | 5 | 512–531 | 24 mm | 3 mm | 30 mm |

- **A3/A4 可以混用，Tag 全部 unique**：场景 Tag 0–191 共 192 个，色板锚点 500–531 共 32 个，互不重叠；532–586 留给测试和补印。
- 为什么 A3 黑边是 200 mm 而不是 220 mm：`tag36h11` 的完整白边应至少 1 个 cell（= 黑边 / 8）。200 mm 黑边对应 25 mm 白边，加上 25 mm 外框后还能留 23.5 mm 安全页边；如果做成 220 mm，白边只有 22 mm（不足 1 cell）且页边只剩约 11 mm，容易顶到打印机不可打印区，也容易被裁到。200 mm 已经足够大。
- 每张纸的四个页面角落都印有纸页编号，位于白边安静区外；标题区重复编号 + 角色名；底部有大号“现场称呼”。
- 每个 Tag 顶部都有 `▲ TOP · 正放 ▲`：贴的时候按这个方向朝上。贴反/转 90° 虽然仍能读出 ID，但姿态解算会整体旋转，容易把坐标系搞乱。
- A4 小码：每枚 40 mm 黑边 + 5 mm 白边 + 1 mm 裁切余量，标签条在二维码下方。沿虚线剪开，不要剪进白边。10 页共 120 枚，每枚都有独立 ID 和子码（如 `A4-S01-03`）。
- 每个 PDF 的首张都有 **100 mm 校验尺**：打印后拿尺子量，必须是 100 ± 0.5 mm。色板页的校验尺在页脚两个下锚点之间。

**一个容易踩的坑：** 软件里如果只能填一个全局 `tag_size`，A3/A4/小码混用会算错尺度。请按 `manifest/registry.json` 或 XLSX 里每个 ID 的黑边尺寸分别填（200 / 140 / 40 mm）。

---

## 3. 角色名与模糊查名

每张纸 = **机器编号 + 二次元角色名 + 现场称呼**：

- 例：`A3-01｜丰川祥子｜小祥`，Tag ID `000`；`A3-06｜高松灯｜小灯`，ID `005`。
- `A3-01`～`A3-05` 是 **Ave Mujica** 五人（丰川祥子 / 若叶睦 / 八幡海铃 / 祐天寺若麦 / 三角初华）；`A3-06`～`10` 是 MyGO!!!!!；`A3-11`～`15` 是 Girls Band Cry；`A3-16`～`19` 是孤独摇滚！；`A3-20`～`30` 是世界计划。
- `A4-01`～`A4-35` 是 BanG Dream! 其他乐队 35 人；`A4-36`～`A4-42` 是 VTuber（绊爱、古拉、彗星、佩克拉、吹雪、玛琳、葛叶）。
- `A4-S01`～`A4-S10` 是世界计划剩下的 9 人 + 嘉然；每页 12 枚小码共用该页角色名，子码用 `-01`～`-12` 区分。
- 角色名只用于人工识别与命名；**跨页/跨设备的数据表请以 `Tag ID` + `纸页编号` 为主键**，避免译名/昵称差异。

`scripts/lookup.py` 支持编号、角色名、现场称呼、别名、罗马音、作品名和多关键词模糊匹配：

```bash
python scripts/lookup.py A301          # A3-01 丰川祥子
python scripts/lookup.py a3-1          # 同上
python scripts/lookup.py A4-S01-03     # A4-S01 第 3 枚小码，Tag ID 074
python scripts/lookup.py 小祥          # 丰川祥子
python scripts/lookup.py 祥子          # 别名
python scripts/lookup.py sakiko        # 罗马音
python scripts/lookup.py "mujica 祥子" # 多关键词
python scripts/lookup.py mujica        # 列出 Ave Mujica 5 张
python scripts/lookup.py "#72"         # 直接按 Tag ID 查
python scripts/lookup.py A3-01 --json  # 给脚本用
```

如果要改角色/别名：改 `scripts/generate_print_pack.py` 里的 `RAW_ROSTER` 和 `WORK_ALIASES`，重跑生成器即可。

---

## 4. 彩色校准板：自动识别怎么用

每张色板包含 **24 个 ColorChecker 风格色块 + 12 级灰阶 + 6 个高饱和色（红/绿/蓝/黄/青/品红）**，四角是 4 个 `tag36h11` 锚点。锚点 ID 直接编码了“这是哪张板 + 四个角的方向”，所以不需要手动标点。

- 3 张 A3 主色板（`CC-A3-01`～`03`）：色块布局一致，锚点 ID 各自唯一，主用 + 备份；5 张 A4 便携色板（`CC-A4-01`～`05`）：同结构缩小，便于在房间内随身拍。
- 每张板的色块中心坐标、尺寸、标称 sRGB 都在 `manifest/colorcal_manifest.json` 里（单位 mm，原点在页面左上角）。
- 自动采样：

```bash
python scripts/colorcal_sample.py 你的照片.jpg --out cc_a3_01.json --debug cc_a3_01_debug.jpg
```

脚本会：检测 4 个锚点 → 认出板号 → 透视校正到毫米网格 → 对每个色块取中心 50%×50% 区域的中位 RGB → 输出每个色块相对标称 sRGB 的 sRGB / Lab / ΔE76，并可选输出带采样框的调试图。图片里同时出现多张完整色板时，会分别采样。

> 已在生成 PDF 的渲染图上自测：A3、A4 色板各 42 个色块全部识别与采样成功，与标称 RGB 的最大 ΔE = 1.47（只证明“渲染图上的算法正确”，不代表实际打印/拍摄精度）。

**注意：色板锚点 ID 500–531 只用于识别色板，不属于场景 Tag。** 如果 SfM/3DGS 管线也会检测到它们，请按“色板/非场景标记”过滤掉，不要把 500+ 录进你的墙面坐标表；场景坐标表只使用 0–191。

**实际怎么校：**

1. 每台相机/每个录制模式在**相同照明**下拍同一张实体色板，正面、充满画面、避免反光和阴影；拍 RAW，固定曝光和白平衡。
2. 同一组数据**只用同一张实体色板**拍完所有设备，再统一拟合各设备的 CCM / 3D LUT。不要三张 A3 轮着当“同一张”用，也不要把 A3 和 A4 混在同一组里校。
3. 商家打印的色板是**相对校准**工具，不是 X-Rite/Calibrite 那种出厂标定的绝对色准（后者 ΔE 更低，但贵很多）。对 3DGS 的跨设备颜色一致性来说，先让所有设备对同一组色块产生一致响应，比追求色块本身绝对准确更重要。
4. 色板用哑光纸，不要覆亮膜；拍的时候避免灯光在色块上形成高光。

---

## 5. 打印后怎么用

1. **先量再贴**：每份 PDF 首张的 100 mm 尺；A3 黑边 200 mm、A4 单码 140 mm、A4 小码 40 mm、A3/A4 色板锚点 32 / 24 mm。量出来不对就回去改打印设置为“实际大小 100%”，不要凑合。
2. **裱平**：薄纸直接上墙会卷，位姿会飘。用喷胶/双面胶均匀贴到 KT 板、雪弗板、泡沫板或硬卡纸上，再上墙。不要用亮面胶带大面积覆盖二维码；要保护就用哑光膜，并确认不反光。
3. **先布 16–24 张 A3**：`A3-01`～`A3-04` 可作主基准墙候选；其余按门口、走廊转角、大空间中部补点。30 张不用全贴，剩下的当备份/补点。A4 单码用于次一级衔接，小码用于小物件或近距离补点。
4. **登记**：每贴一张，在 `manifest/AprilTag_Manifest.xlsx` 的「全部Tag_192」或「打印页_82」里填“贴放位置”和“状态”。这张表就是你的物理坐标台账。
5. **3DGS 提醒**：Tag 是贴在场景里的，重建时会被一并重建出来；如果后续想隐藏/遮罩，总表里的 ID ↔ 位置 ↔ 尺寸就是索引。A3/A4 混用时，解算/尺度恢复务必按每个 ID 的真实黑边尺寸配置。
6. **不要为了用完而贴满**：120㎡ 三室两厅先从 16–24 张 A3 开始，不够再补。标签太密不会更好，只会增加后期清理和遮罩工作量。

---

## 6. 目录里还有什么

```text
AprilTag_Print_Pack/
├── 00_Print_Shop_Instructions.pdf     给商家的一页纸说明
├── 01_A3_BW_Tags_30p.pdf              A3 黑白 30 页
├── 02_A4_BW_Tags_52p.pdf              A4 黑白 52 页（42 单码 + 10 拼版）
├── 03_A3_ColorCal_3p.pdf              A3 彩色色板 3 页
├── 04_A4_ColorCal_5p.pdf              A4 彩色色板 5 页
├── AprilTag_Print_Pack_2026-12-24.zip 整包压缩（备用，不要直接发印厂）
├── AprilTag_ColorCal_Usage_Kit_2026-12-24.zip  给另一个 AI / 队友的小使用包（说明 + 脚本 + 示例）
├── USAGE.md                           完整使用说明（人类 + AI Agent 执行协议）
├── AI_PROMPT.md                       可直接复制给另一个 AI 的提示词
├── manifest/
│   ├── AprilTag_Manifest.xlsx         总表：总览 / 打印页_82 / 全部Tag_192 / 色板_8 / 校验报告
│   ├── registry.json                  机器可读：每页、每 Tag、角色、尺寸、别名
│   ├── colorcal_manifest.json         色板锚点与色块几何 / 标称 RGB
│   ├── print_compensation.json        打印尺寸补偿（默认 enabled:false = 标称尺寸）
│   └── scene_tags.csv                 192 个场景 Tag 的 CSV（可导入 Excel / Notion / 脚本）
├── scripts/
│   ├── generate_print_pack.py         从头重生成全部 PDF + 总表
│   ├── detect_verify.py               逐页渲染 + 双解码器校验 + 回写 XLSX 校验报告
│   ├── lookup.py                      编号 / 角色 / 别名 / 作品模糊查名
│   ├── tag_detect_image.py            照片 → 检测 Tag → ID/角色/有效黑边/角点 JSON
│   ├── print_compensation.py          写入/查看/清除/导出打印尺寸补偿
│   ├── colorcal_sample.py             色板锚点识别 + 自动色块采样
│   ├── fit_color_correction.py        多设备采样 → CCM 矩阵 + .cube LUT + 指标
│   ├── build_usage_kit.py             打小使用包 ZIP
│   ├── build_guide_page.py            USAGE.md → docs/guide.html
│   ├── build_site.py                  生成 docs/ 下的单页 PDF、缩略图、站点数据、使用说明页
│   ├── build_zip.py                   生成整包 ZIP
│   └── requirements.txt
├── examples/
│   ├── tag/                           示例 Tag 图 + 检测 JSON + 调试图
│   ├── colorcal/                      示例色板图 + 干净采样 JSON + 合成第二设备 JSON + 调试图
│   └── compensation/                  示例补偿配置（A3 198.5 / A4 139.2 / 小码 39.7）+ 补偿后检测 JSON
├── docs/                              GitHub Pages 站点（Pages 源目录）
│   ├── index.html / guide.html / compensation.html / styles.css / app.js / compensation.js
│   ├── data/sheets.js                 90 张纸的筛选与搜索索引
│   ├── sheets/<code>.pdf              每张纸的单页 PDF（90 个）
│   ├── thumbs/<code>.png              每张纸的缩略图（90 个）
│   ├── pdf/                           4 个完整 PDF + 打印说明
│   ├── downloads/                     整包 ZIP + 小使用包 ZIP
│   └── vendor/                        pdf-lib / JSZip 及其许可证
├── verify/
│   ├── verification_summary.txt       一页校验结论
│   ├── verification_report.json       90 页逐页明细
│   ├── colorcal_selftest_*            色板采样自测调试图与摘要
│   ├── fit_selftest_summary.txt       CCM 拟合自测摘要
│   └── fit_selftest/                  自测生成的 CCM JSON / .cube
└── preview/
    ├── preview_*.png                  各类型页面预览（看效果用，不要打印这些 PNG）
    └── site_*.png                     网页桌面 / 手机截图
```

### 重新生成 / 修改

```bash
python -m pip install -r scripts/requirements.txt
python scripts/generate_print_pack.py     # 重新出 PDF + JSON + XLSX
python scripts/detect_verify.py           # 重新校验并回写「校验报告」
python scripts/build_usage_kit.py         # 重新打小使用包 ZIP
python scripts/build_zip.py               # 重新打整包 ZIP
python scripts/build_site.py              # 重新生成站点 + docs/guide.html（调用 build_guide_page.py）
```

- 完整用法、命令示例、数据格式、AI 执行协议都在 `USAGE.md`；改脚本或 manifest 后请同步改 `USAGE.md`，再重跑 `build_usage_kit.py` 和 `build_site.py`。

- 字体用 Windows 的 `msyh.ttc` / `msyhbd.ttc`（微软雅黑）；在别的系统上生成需要改 `FONT_CANDIDATES`。
- 改数量/尺寸/角色：`RAW_ROSTER` 管角色顺序；`build_pages_and_tags` 管数量和 ID 段；`draw_a3_single` / `draw_a4_single` / `draw_a4_cut12` 里有版面常量。改完务必跑 `detect_verify.py`，再跑 `build_zip.py` 和 `build_site.py`。
- `verify/colorcal_selftest_*` 是把色板 PDF 渲染成图片后跑 `colorcal_sample.py` 的结果，用来验证采样坐标；真实照片会有透视、噪点、纸张色偏和光照不均，ΔE 会明显更大，这是正常的。
- 发布到 GitHub Pages：仓库 Settings → Pages → Build and deployment → Source 选 `Deploy from a branch`，Branch 选 `main`、目录选 `/docs`。站点不需要任何构建步骤。

### 已验证 / 尚未验证

- ✅ 已验证：90 页 PDF 的物理页面尺寸；每一页的所有 Tag 都能被官方 AprilTag 3 和 OpenCV 同时解码；192 个场景 ID + 32 个锚点无重号；色板 42 个色块在净化渲染图上自动定位正确；Excel 总表与校验报告已写入。
- ✅ 网页已在本地用 Chrome 实测：90 张卡片渲染正常、无控制台报错；纸张/类型筛选、搜索（编号 / 角色 / 别名 / 作品 / Tag ID）、全选、合并下载、ZIP 下载均正常；A4 全部 57 页合并后仍为 57 页、每页 210×297 mm；彩色 8 页合并后 A3/A4 页面尺寸各自保留；全选 90 张 ZIP 包含 90 个单页 PDF。
- ✅ 使用包已解压到空目录实测：`tag_detect_image.py` 在示例 A3-01 图上检出 ID 000 / 丰川祥子；`colorcal_sample.py` 在示例 A4 板上识别 CC-A4-01 并采到 42/42 色块；`fit_color_correction.py --target first` 把合成暖色相机的平均 ΔE76 从 7.752 降到 0.280，参考设备保持 0.000；`lookup.py A301` 正确命中 A3-01。
- ✅ 打印尺寸补偿实测：`print_compensation.py set --a3-actual 198.5 --a4-single-actual 139.2 --a4-small-actual 39.7` 后，`tag_detect_image.py` 输出 A3-01 `nominal 200 → black_mm 198.5（×0.9925）`，`lookup.py` 显示 `200 → 198.5 mm`，`export` 输出 192 个有效尺寸；`clear` 后恢复 200 mm；`--no-compensation` 可强制忽略。网页计算器（`docs/compensation.html`）已在 Chrome 测试：示例值生成相同比例 JSON、可下载 `print_compensation.json`、A4 小码“沿用/不沿用”与 >2% 警告逻辑正常。
- ⚠️ 尚未验证（需要你或印厂完成）：实际打印机的输出尺寸、纸张克重/哑光效果、实际打印后的色彩 ΔE、贴墙后的识别距离、以及 3DGS 实际重建效果。**任何一步出问题，先量 100 mm 尺和黑边，再排查其它变量。**
