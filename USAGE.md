# AprilTag + ColorCal 使用说明（人类 / AI Agent 通用）

版本：2026-12-24　｜　Tag family：`tag36h11`　｜　适用：120㎡ 三室两厅室内测绘、多设备 3DGS / SfM

- 在线打印库（挑选 / 合并下载）：<https://deeps-touch.github.io/apriltag-print-pack/>
- GitHub 源码：<https://github.com/Deeps-Touch/apriltag-print-pack>
- 完整打印包：仓库根目录 / 网站“整包下载”
- 本说明所在小包：`AprilTag_ColorCal_Usage_Kit_2026-12-24.zip`

> 给 AI 的一句话：**不要凭图像猜 ID、颜色或尺寸。** 所有身份与几何都以 `manifest/registry.json`、`manifest/colorcal_manifest.json` 为准；所有结论都要能对应到脚本输出的 JSON。你的执行清单见第 6 节，给另一个 AI 的现成提示词见 `AI_PROMPT.md`。

---

## 0. 30 秒速览

这套东西分成两条独立链路：

| 链路 | 你手里有什么 | 脚本 | 输出 | 用途 |
|---|---|---|---|---|
| **AprilTag** | A3/A4 黑白 Tag、A4 可裁剪小码 | `tag_detect_image.py`、`lookup.py` | 每个 ID 的页编号、角色名、黑边毫米数、四角像素坐标 | 给 SfM / 3DGS 提供 ID、共视约束、尺度与坐标锚点 |
| **ColorCal** | 3 张 A3 主色板 + 5 张 A4 便携色板 | `colorcal_sample.py`、`fit_color_correction.py` | 每台设备每个色块 RGB/Lab/ΔE；CCM 矩阵、`.cube` LUT | 让全景与微单等不同设备对同一场景的颜色响应一致 |

核心数字：

- 场景 Tag：**192 个唯一 ID（0–191）**；色板锚点：**32 个唯一 ID（500–531）**，两者不重叠，**锚点不要录入场景坐标表**。
- A3 黑白 30 张：一页一码，**黑边 200 mm**，白边 25 mm（1 cell），ID 0–29。
- A4 黑白 52 张：42 张单码（**黑边 140 mm**，白边 17.5 mm，ID 30–71）+ 10 张拼版（每张 12 枚，**黑边 40 mm**，白边 5 mm + 1 mm 裁切余量，ID 72–191）。
- 色板：每张 4 个锚点 + **42 个色块** = 24 色 + 12 级灰阶 + 6 个高饱和色（红/绿/蓝/黄/青/品红）。
- 混合尺寸时，每个 ID 用自己的 `black_mm`（200 / 140 / 40）；**只填一个全局 `tag_size` 的软件会算错尺度**。
- 打印整批偏大/偏小（例如 A3 黑边实测 198.5 mm 而不是 200 mm）：把“标称 vs 实测”写入 `manifest/print_compensation.json`；**文件启用后默认自动生效**，不写或 `"enabled": false` 就按标称。工具会输出有效 `black_mm`；墙面实测距离不要乘这个比例。详见 §2.8，网页计算器：<https://deeps-touch.github.io/apriltag-print-pack/compensation.html>。

---

## 1. 包内文件怎么找

```text
README.md / USAGE.md              先读这个；USAGE.md 是完整说明
AI_PROMPT.md                      可直接复制给另一个 AI 的提示词
manifest/
  registry.json                   每张纸、每个场景 Tag、角色、别名、尺寸、PDF 页码
  colorcal_manifest.json          每张色板的锚点 ID、色块中心坐标（mm）、尺寸、标称 sRGB
  print_compensation.json         打印尺寸补偿（默认 enabled:false，即标称尺寸）
  scene_tags.csv                  192 个场景 Tag 的扁平表
scripts/
  print_compensation.py           写入/查看/清除/导出打印尺寸补偿
  colorcal_sample.py              色板照片 → 自动识别板号 + 采样 42 个色块 → JSON
  fit_color_correction.py         多份采样 JSON → 每设备 CCM 矩阵 + .cube LUT
  tag_detect_image.py             照片 → 检测 Tag → 映射编号/角色/尺寸 → JSON + 调试图
  lookup.py                       编号 / 角色 / 别名 / 作品模糊查名
  requirements.txt
examples/
  tag/example_tag_A3-01.jpg       示例 Tag 图（A3-01）
  tag/example_tag_A3-01_tags.json 示例输出
  colorcal/example_colorcal_A4.jpg 示例色板图（CC-A4-01）
  colorcal/example_colorcal_A4_colorcal.json 干净渲染的采样结果
  colorcal/example_colorcal_A4_deviceB.json  合成“偏暖相机”的采样结果
  compensation/example_print_compensation.json 示例补偿配置（A3 198.5 / A4 139.2 / 小码 39.7）
  compensation/example_tag_A3-01_tags_comp.json 示例：启用补偿后的检测输出
verify/
  colorcal_selftest_summary.txt   色板采样自测结论
  fit_selftest_summary.txt        CCM 拟合自测结论
  compensation_selftest_summary.txt 打印补偿自测结论（标称 → 有效）
```

在仓库根目录或解压后的本包根目录执行命令。先装依赖：

```bash
python -m pip install -r scripts/requirements.txt
```

---

## 2. AprilTag 怎么用

### 2.1 打印验收（必须做）

1. 打印时选 **100% 实际大小 / Actual size**，关闭“适应页面 / 缩小过大 / Fit to page”。所有 PDF 是精确 A3 / A4 页面。
2. 每份 PDF 首张都有 **100 mm 校验尺**：实测应为 100 ± 0.5 mm；不是就重印。
3. 量黑边：A3 = 200 mm，A4 单码 = 140 mm，A4 小码 = 40 mm，色板锚点 = 32 mm（A3）/ 24 mm（A4）。
4. 用哑光纸（优先 160–200g），单面；不要亮面覆膜。纸卷曲就贴到 KT 板 / 泡沫板 / 硬卡纸上。
5. 每个 Tag 顶部有 `▲ TOP · 正放 ▲`；贴的时候按这个方向朝上，否则位姿会整体旋转。

### 2.2 布点（120㎡ 三室两厅的建议）

- **全局锚点**：选一面各段都能拍到的墙，贴 `A3-01`～`A3-04`（Ave Mujica 前四位，共四张 A3），记录它们之间的实测距离。不要只靠这四个，后面要按房间补点。
- **起步数量**：先布 16–24 张 A3；30 张不用全贴。每间房门口、走廊拐角、大空间中部按 3–5 m 间距补 `A3` 或 `A4` 单码。
- **A4 小码**：用于小物件、近景或 1–2 m 内的补点；它们印在 `A4-S01`～`A4-S10` 拼版页上，每页 12 枚，沿虚线剪开，保留白边。
- **登记**：每贴一张，在 `manifest/registry.json` 对应的 `code` 上记录位置；或自行维护一张“ID → 房间/墙面/实测坐标”的表。ID 是 3DGS / SfM 的唯一主键，角色名只是方便人叫。
- **不要贴满**：标签是给重建提供约束的，不是越多越好；密度过高会增加后期清理和遮罩的工作量。

### 2.3 拍摄

- 每个录制段开头/结尾尽量带到主基准墙的 2–4 个 A3；移动时让画面里始终有 2–3 个 Tag。
- 避免过曝（白边饱和会破坏检测）、运动模糊、强反光；固定曝光/白平衡，不要自动切换。
- 拍 3DGS 时，Tag 会被一起重建出来；如果后期要去掉，总表就是遮罩/清理索引。拍摄结束再撤标签会留胶，建议先规划好。

### 2.4 识别一张图（2D）

```bash
python scripts/tag_detect_image.py examples/tag/example_tag_A3-01.jpg \
  --out examples/tag/example_tag_A3-01_tags.json \
  --debug examples/tag/example_tag_A3-01_debug.jpg
```

输出示例（节选）：

```text
检测到 1 个 tag36h11：场景 1 · 色板锚点 0 · 未知 0
ID 000  A3-01  丰川祥子（小祥）  黑边 200 mm  中心 (585, 748)
```

JSON 中每个检测结果包含：

```json
{
  "tag_id": 0,
  "role": "scene",
  "code": "A3-01",
  "sub_code": "A3-01",
  "character": "丰川祥子",
  "call": "小祥",
  "work": "BanG Dream! Ave Mujica",
  "black_mm": 198.5,
  "nominal_black_mm": 200.0,
  "black_w_mm": 198.5,
  "black_h_mm": 198.5,
  "quiet_mm": 24.8125,
  "scale_x": 0.9925,
  "scale_y": 0.9925,
  "compensation_applied": true,
  "compensation_source": "paper:A3",
  "center_px": [585.0, 748.0],
  "corners_px": [[...], [...], [...], [...]],
  "bbox_px": [187.0, 352.0, 977.0, 1142.0],
  "hamming": 0,
  "decision_margin": 123.4
}
```

说明：

- 上面示例是**启用打印补偿**时的值：`black_mm` = 有效尺寸 198.5，`nominal_black_mm` = 标称 200；未启用时 `black_mm = nominal_black_mm = 200`、`compensation_applied: false`。见 §2.8。
- `corners_px` 是 `pupil-apriltags` 返回的四个角点像素坐标，顺序由检测库约定；做 PnP 时请使用官方 pose 估计或按库的角点顺序对应物点，不要用 `bbox_px` 估尺度。
- 脚本只做 2D 检测 + 身份/尺寸查表；**尺度与位姿**由下游用 `black_mm` 和相机内参计算（例如 `cv2.solvePnP` 或 `pupil_apriltags` 的 `estimate_tag_pose=True`）。
- 若检测到 `role: "colorcal_anchor"`（ID 500–531）：说明画面里拍到了色板；它们只用于色彩校准，**不要写进场景坐标表**。
- 若 `role: "unknown"`：可能是补印码、别的 family、误检；不要强行当成已知 ID。

### 2.5 和 SfM / 3DGS / 多机对齐怎么接

1. **建坐标表**：给每个实际贴到墙上的 `tag_id` 记录世界坐标（或至少记录它们之间的实测距离）。A3 200 mm、A4 140 mm、小码 40 mm 是**标称**黑边物理长度，不是含白边的外框；若打印有整批缩放，用 §2.8 的 `black_mm` / `black_w_mm` / `black_h_mm`（有效值）。
2. **尺度**：在 SfM 中把 Tag 角点作为已知 3D 点/约束，把重建从“任意尺度”恢复到真实毫米；多张 Tag 的相对距离也要实测校核。
3. **跨段/跨设备**：同一 ID 在不同全景段、不同相机里出现，就提供共视约束；把每个 Tag 的 `tag_id` 和位置表对齐，而不是只靠图像特征匹配。
4. **3DGS 训练前**：为每个设备做颜色一致性校正（见第 3 节），尤其全景与微单混用的时候。
5. **清理**：如果训练后要移除 Tag，按总表找到 ID 对应的区域做 mask / inpaint；不要让彩色色板进入最终场景训练集（它只拍校色照）。

### 2.6 查编号 / 角色 / 别名

```bash
python scripts/lookup.py A301          # A3-01 丰川祥子
python scripts/lookup.py A4-S01-03     # A4-S01 第 3 枚小码，ID 074
python scripts/lookup.py 小祥          # 角色称呼
python scripts/lookup.py 祥子          # 别名
python scripts/lookup.py sakiko        # 罗马音
python scripts/lookup.py "mujica 祥子" # 多关键词
python scripts/lookup.py "#72"         # 直接按 Tag ID
```

### 2.7 常见错误

- 把 A3 和 A4 混在一起却只填一个 `tag_size` → 尺度错误。
- 打印时被自动缩放 1%–2% → 所有距离和尺度跟着错；先量 100 mm 尺。
- 白边被裁掉 / 被文字或贴纸压住 → 检测不稳定；文字都在白边外。
- 把色板锚点 ID 500+ 当成场景 Tag → 坐标表混入无效点。
- 用 `bbox_px` 直接算距离而不是角点 + 内参 → 视角倾斜时误差大。

### 2.8 打印尺寸补偿（整批偏大 / 偏小，自动生效）

**什么时候用：** 打印店整批把 A3/A4 缩放了 0.5%–1%，例如 A3 黑边标称 200 mm、实测 198.5 mm。图案、ID、相对排版都没错，只是整体尺寸差一点；重印麻烦，可以按实测值补偿。

**一句话规则：** 只缩放“打印出来的物理尺寸”；不缩放你拿卷尺量出来的墙面位置/中心距；不改 Tag ID；不改颜色。色板采样也不需要这个补偿（透视校正按 4 个锚点的相对位置，整体缩放会被自动吸收）。

**你只需要说：** “A3 黑边标称 200 mm，实测 198.5 mm。” 或者把多个类型一起说。AI 应该用下面的脚本写入，而不是自己猜一个系数。

```bash
# 实测黑边（mm，不含白边）。不给 --a4-small-actual 时，小码沿用 A4 纸的比例。
python scripts/print_compensation.py set \
  --a3-actual 198.5 \
  --a4-single-actual 139.2 \
  --a4-small-actual 39.7 \
  --note "数显卡尺，2026-12-24，纸已裱平"

python scripts/print_compensation.py show      # 看标称 → 有效黑边、比例、来源
python scripts/print_compensation.py export --out manifest/registry_effective.json
python scripts/print_compensation.py clear     # 清空补偿，恢复标称尺寸
```

- 也可以直接给比例：`--a3-scale 0.9925 --a4-single-scale 0.994286`。
- 网页计算器（不想跑命令时）：<https://deeps-touch.github.io/apriltag-print-pack/compensation.html>。填入实测值后可以下载 `print_compensation.json`，也可以复制一段“发给 AI 的话”。
- 计算：`比例 = 实测黑边 ÷ 标称黑边`；`有效黑边 = 标称黑边 × 比例`。白边、页内排版也按同一比例缩放。

**“写没写”怎么决定用不用：**

| 状态 | 行为 |
|---|---|
| `manifest/print_compensation.json` 不存在 | 按标称尺寸（A3 200 / A4 单码 140 / A4 小码 40 mm），等于没有补偿 |
| 文件存在但 `"enabled": false`（仓库默认） | 按标称尺寸 |
| 文件存在且启用（`set` 命令会写入 `enabled: true`） | **默认自动生效**：`tag_detect_image.py`、`lookup.py`、`print_compensation.py` 都按有效尺寸输出 |
| 想临时忽略 | 调用方加 `--no-compensation`（`tag_detect_image.py`），或 `print_compensation.py clear` |

**优先级：** `tag_overrides[Tag ID]` > `group_overrides[分组]` > `paper[纸张]` > 1.0。例如整批 A4 偏小、但 A4 拼版页偏得更厉害，可以单独给 `A4小码` 一个覆盖值。

```json
{
  "schema": "print_compensation/v1",
  "enabled": true,
  "paper": {
    "A3": { "scale": 0.9925, "source": "nominal 200 mm -> measured 198.5 mm" },
    "A4": { "scale": 0.994286, "source": "nominal 140 mm -> measured 139.2 mm" }
  },
  "group_overrides": {
    "A4小码": { "scale": 0.9925, "source": "nominal 40 mm -> measured 39.7 mm" }
  },
  "tag_overrides": {}
}
```

**`tag_detect_image.py` 会自动把补偿写进结果：**

- 每个 Tag 仍保留 `nominal_black_mm`（标称值），同时输出 `black_mm`（**有效印刷尺寸**）、`black_w_mm` / `black_h_mm`、`quiet_mm`、`scale_x` / `scale_y`、`compensation_applied`、`compensation_source`。
- 顶层 `compensation` 记录当前配置状态、来源、纸张/分组覆盖。
- **下游算位姿 / 尺度时用 `black_mm`（或 `black_w_mm` / `black_h_mm`）**；不要再用标称值。若 `compensation_applied: false`，`black_mm` 就是标称值，行为与以前完全一样。
- 例：`A3-01` 标称 200 mm、实测 198.5 mm（×0.9925）→ JSON 里 `nominal_black_mm: 200.0`、`black_mm: 198.5`、`scale_x: 0.9925`、`compensation_applied: true`。

**非等比 / 单张异常：**

- 如果宽高不一样：在对应 section 用 `"sx": 0.992, "sy": 0.995`（x=宽，y=高）。注意此时 Tag 在物理上不再是正方形，严格位姿解算需要分别用 `black_w_mm` / `black_h_mm`；差得多（> 0.3–0.4 mm）优先重印。
- 单张异常（例如 `A3-07 / ID 006` 黑边 197.8 × 198.3 mm，而整批是 198.5）：在 `tag_overrides` 里用字符串 Tag ID 做 key：
  ```json
  "tag_overrides": { "6": { "sx": 0.989, "sy": 0.9915 } }
  ```

**边界：**

- 偏差 ≤ 1%：直接补偿；1–2%：可以补偿，但建议检查是不是开了“适应页面”；> 2%：优先重印，不要用补偿硬拉。
- **位置/间距是实测物理量，不要乘打印比例。** 例如你量出 A3-01 与 A3-02 中心距 1850 mm，就是 1850 mm；打印比例只用于 Tag 自身黑边/白边。
- 如果是重建结果整体尺度差 1%（纯全局缩放），可以让 AI 对模型/点云乘一个全局 scale；局部漂移、墙面不平、镜头畸变不能靠这个解决。

---

## 3. ColorCal 色板怎么用

### 3.1 板上有什么

每张色板 42 个色块 + 4 个 AprilTag 锚点：

| 分组 | 数量 | 内容 |
|---|---:|---|
| `C01`–`C24` | 24 | ColorChecker 风格色块（深肤、浅肤、天蓝、叶绿、蓝花、蓝绿、橙、蓝紫、中红、紫、黄绿、橙黄、蓝、绿、红、黄、品红、青、白、灰 8/6.5/5/3.5、黑） |
| `G01`–`G12` | 12 | 灰阶 95% → 5%（RGB 三通道相等） |
| `S01`–`S06` | 6 | 高饱和红 / 绿 / 蓝 / 黄 / 青 / 品红 |

色板与锚点 ID：

| 板号 | 纸张 | 锚点 ID（TL / TR / BR / BL） | 定位 |
|---|---|---|---|
| `CC-A3-01` / `02` / `03` | A3 | 500–503 / 504–507 / 508–511 | 主色板，3 张同布局、互为备份 |
| `CC-A4-01` … `CC-A4-05` | A4 | 512–515 / 516–519 / 520–523 / 524–527 / 528–531 | 便携色板，同结构缩小 |

`manifest/colorcal_manifest.json` 里每个色板都有：

- `anchors`：4 个锚点的 `tag_id`、`role`（TL/TR/BR/BL）、单位 mm 的中心坐标（原点在页面左上角，x 向右 y 向下）；
- `patches`：每个色块的 `code`、`name`、`group`、`center_mm`、`size_mm`、`rgb`（标称 sRGB，0–255）、`hex`；
- `page_size_mm`、`anchor_black_mm`、`anchor_quiet_mm`。

### 3.2 打印与拍摄

- 3 张 A3 主色板 + 5 张 A4 便携色板按原文件彩色输出，**不要自动调色 / 锐化 / 调对比度**；同一批纸、同一台机连续印完。
- 量锚点黑边：A3 = 32 mm，A4 = 24 mm；锚点白边不能被裁掉。
- **同一组校色数据只用同一张实体色板拍完所有设备**；不要把 3 张 A3 轮换当“同一张”，也不要把 A3 和 A4 混在同一组里（印刷批次不同会引入色差）。
- 每台相机 / 每个录制模式（镜头、焦段、Log/色彩模式、曝光、白平衡不同都算不同设备）各拍一张：
  - 色板正对镜头、尽量充满画面、4 个锚点都在画面内；
  - 照明和正式拍摄一致，避免反光、阴影、过曝；固定曝光与白平衡；最好 RAW；
  - 一个 JSON 对应一台设备一次拍摄；推荐一张照片只拍一张色板（脚本支持一张里多张完整色板时分别输出，但拟合只取第一张板）。
- 如果场景里不同房间的光线差异很大，按“相机 × 照明条件”分别采样和拟合，再按片段应用。

### 3.3 自动识别与采样

```bash
python scripts/colorcal_sample.py examples/colorcal/example_colorcal_A4.jpg \
  --device "A7M4_35mm_STD" \
  --out samples/A7M4_35mm_STD.json \
  --debug samples/A7M4_35mm_STD_debug.jpg
```

脚本做的事：

1. 在整张图里检测 `tag36h11`；四个锚点 ID 同时出现 → 认出板号（`CC-A3-xx` / `CC-A4-xx`）与方向。
2. 用 4 个锚点的像素中心与 `colorcal_manifest.json` 里的 mm 坐标拟合透视变换，把色板校正到 4 px/mm 的正面网格。
3. 按每个色块的 `center_mm` / `size_mm`，取**中心 50% × 50%** 区域的中位 RGB（比单点更抗噪）。
4. 输出 `nominal_rgb`、`measured_rgb`、`nominal_lab`、`measured_lab`、`delta_e76`（相对标称 sRGB；只作采样质量参考）。

输出 JSON 顶层字段：`source_image`、`device`、`sample_fraction`、`boards[]`；每个 board 里有 `board_id`、`format`、`anchors` 检测坐标、`patches[]`。`measured_rgb` 就是后续拟合的输入。

**自测（生成 PDF 的渲染图，不是实物照片）：**

```text
A4: CC-A4-01 识别成功；42/42 色块采样；渲染图 ΔE76 平均 0.53，最大 1.47
```

实际照片的 ΔE 会更大，正常。

### 3.4 多设备校色：拟合 CCM / LUT

把每台设备采样得到的 JSON 放进同一个文件夹（文件名按“参考设备优先”命名，例如 `00_ref_A7M4.json`、`01_iphone.json`、`02_pano.json`）：

```bash
python scripts/fit_color_correction.py samples/ --out-dir calibrated/ --target first
```

- `--target first`：把第一份输入当作**参考设备**（脚本按文件名排序或按你给的参数顺序）；所有其他设备映射到参考设备的实测 RGB。适合“选一台颜色最舒服的主力机当基准”的 3DGS 工作流。
- `--target nominal`（默认）：所有设备映射到色块的标称 sRGB。更“标准化”，但打印色板本身有偏差，不等于绝对色准。
- `--lut-size 17` 可改 33；`--no-lut` 只输出矩阵 JSON。
- 输入什么色彩空间，就输出什么空间：脚本把 8-bit sRGB 采样值转线性光 → 拟合 3×3 + bias → 转回 sRGB。**（`measured_rgb` 必须来自你之后要校色的同一条图像处理链路：JPEG/PNG 导出、相机直出、或你统一的 RAW 解码输出；RAW 直接换软件/换曲线后要重新采样。）**

模型（线性光下）：

```text
rgb_lin  = srgb_to_linear(rgb_srgb / 255)
out_lin  = M @ rgb_lin + bias
out_srgb = linear_to_srgb(clip(out_lin, 0, 1)) * 255
```

每个设备输出两个文件：

- `<device>_ccm.json`：`matrix`（3×3）、`bias`（3）、`apply_order`、`metrics`、42 个色块的 `before/after` 明细。**这是给代码/AI 用的唯一真相源。**
- `<device>_ccm.cube`：17³（或 33³）Adobe `.cube`，输入 sRGB 编码 0–1、输出 sRGB 编码 0–1，R 最慢、B 最快；可直接给支持 LUT 的工具/脚本。做线性光管线时用 JSON 里的矩阵，不要重复套 LUT。
- `fit_summary.json`：所有设备的 before/after 指标。

**自测（合成示例，`verify/fit_selftest_summary.txt`）：**

```text
target=first（reference = example_clean_render）
example_clean_render     ΔE76 0.000 -> 0.000
example_warm_camera      ΔE76 7.752 -> 0.280
```

说明拟合逻辑正确；真实效果取决于拍摄质量。**如果 `after` 没有明显下降，先检查**：是否混了不同实体色板 / 是否过曝或反光 / 是否自动白平衡 / 采样是不是用了不同曝光或不同镜头模式；不要用调参掩盖输入问题。

### 3.5 怎么应用到图像 / 3DGS

- 对每台设备的**每一帧**，在送入 SfM / 3DGS 训练前应用对应的 CCM/LUT（像素级、同分辨率）。
- 顺序：**先做曝光/白平衡的基础一致性（拍摄时固定最好），再套每设备 CCM**；不要先做自动增强再校色。
- 全景与微单混用时：全景的每个镜头/每段都可能需要单独一份采样（如果镜头或曝光不同）。
- 色板只拍校色照，**不要把色板图混进场景训练图**；校色完的色板图单独存档。
- 3DGS 对多视图颜色一致性很敏感；如果某一侧颜色总是偏，先查该设备是否用了不同白平衡/曝光，再看 CCM 指标。

### 3.6 常见错误

- 用打印色板当“绝对色卡”去校准显示器/印刷 → 不行；它用于相对一致性，绝对色准需要 X-Rite/Calibrite 等出厂标定色卡。
- 多个设备各拍不同色板再拟合 → 色板间打印差异会被当成设备差异。
- 画面里 4 个锚点没拍全、严重反光、过曝 → 脚本会报“没有找到完整色板”，重拍，不要手动猜点。
- 用 `--target nominal` 却期待“颜色变得和实物一模一样” → 它只是把设备拉到同一个标称参考。
- 把 `.cube` 当线性 LUT 再用一次 → 重复校色；`.cube` 的输入输出都是 sRGB 编码。

---

## 4. 从拍摄到 3DGS 的推荐流程

1. 打印 → 量 100 mm 尺和黑边 → 裱平 → 按第 2.2 节布点并在总表登记位置。
2. 正式拍摄前，用**同一张主色板**让每台设备在各自拍摄光照下拍一张校色照（正、满、无眩光）。
3. 拍场景：按分段/房间录，保证 Tag 共视；不要中途改曝光/白平衡（如果改了，当作新“设备”重新拍色板）。
4. 每台设备：`colorcal_sample.py` → JSON；`fit_color_correction.py` → CCM/LUT；检查 `fit_summary.json` 的 before/after 指标。
5. 用对应 CCM/LUT 处理每台设备的所有场景帧；确认输入空间与拍摄/导出空间一致。
6. SfM/3DGS：用 Tag 角点 + `black_mm` + 内参恢复尺度和坐标系；用同一 ID 做跨段/跨设备约束；色板锚点 500+ 排除。
7. 重建后如需移除 Tag/色板，按总表做 mask / inpaint。

---

## 5. 数据格式速查

### `manifest/registry.json`

```json
{
  "family": "tag36h11",
  "scene_id_range": [0, 191],
  "anchor_id_range": [500, 531],
  "pages": [{"code": "A3-01", "pdf_file": "01_A3_BW_Tags_30p.pdf", "pdf_page": 1,
             "character": {"name": "丰川祥子", "call": "小祥", "work": "BanG Dream! Ave Mujica", "aliases": ["..."]},
             "tag_ids": [0], "black_mm": 200.0, "quiet_mm": 25.0}],
  "tags": [{"tag_id": 0, "group": "A3单码", "page_code": "A3-01", "sub_code": "A3-01",
            "character": {"name": "丰川祥子", "call": "小祥", "work": "...", "aliases": ["..."]},
            "black_mm": 200.0, "quiet_mm": 25.0, "pdf_file": "01_A3_BW_Tags_30p.pdf", "pdf_page": 1}]
}
```

### `colorcal_manifest.json`

```json
{
  "coordinate_system": "millimetres, origin = top-left of page, x right, y down",
  "sampling": {"sample_fraction": 0.50},
  "boards": [{
    "board_id": "CC-A3-01", "format": "A3", "page_size_mm": [297.0, 420.0],
    "anchor_black_mm": 32.0, "anchor_quiet_mm": 4.0,
    "anchors": [{"role": "TL", "tag_id": 500, "center_mm": [30.0, 30.0]}],
    "patches": [{"code": "C01", "name": "深肤", "group": "color24",
                 "center_mm": [33.5, 78.0], "size_mm": [40.0, 40.0], "rgb": [115, 82, 68]}]
  }]
}
```

### `fit_color_correction.py` 输出

```json
{
  "device": "A7M4_35mm_STD",
  "target": "first",
  "reference_device": "00_ref_A7M4",
  "model": "linear_rgb_affine_3x3_bias",
  "matrix": [[...], [...], [...]],
  "bias": [..., ..., ...],
  "lut_file": "A7M4_35mm_STD_ccm.cube",
  "metrics": {"patch_count": 42, "mean_delta_e76_before": 7.75, "mean_delta_e76_after": 0.28}
}
```

---

## 6. 给 AI Agent 的执行协议

当用户把照片 + 本包交给你时，按下面做，不要跳步：

### 6.1 先确认输入

1. 解压/打开本包，读 `README.md`（= `USAGE.md`）、`manifest/colorcal_manifest.json`、需要时读 `manifest/registry.json`。
2. 问清楚（若用户未说明）：
   - 图片属于 **Tag 场景** 还是 **色板校色**，还是两者都有；
   - 色板图对应的 `device` 标签（相机 + 镜头/模式），以及哪台是参考设备；
   - 这些图是否已经用同一套导出流程（JPEG/PNG/RAW 解码）导出；
   - **打印是否有整批缩放**：用户可能会说“A3 黑边标称 200 mm，实际 198.5 mm”。先看 `manifest/print_compensation.json` 是否已经启用；如果用户给了新的标称/实测值，用 §6.2 的脚本写入，不要让用户自己心算比例。
3. 不要把色板锚点 ID 500–531 当成场景 Tag；不要把不同实体色板的采样放进同一组 CCM。

### 6.2 打印尺寸补偿（先于 Tag 检测处理）

如果用户给了“标称黑边 → 实测黑边”：

```bash
# 单位 mm，实测的是黑色码区，不含白边；只填用户量过的类型
python scripts/print_compensation.py set --a3-actual 198.5 --a4-single-actual 139.2
python scripts/print_compensation.py show
```

- `actual` 是实测黑边长度（mm）：A3 标称 200、A4 单码 140、A4 小码 40；**不是整张纸、不是含白边的外框**。
- A4 小码未单独给实测值时，会沿用 A4 纸比例；如果用户说小码也量了、数值不同，再加 `--a4-small-actual`。
- 偏差 > 2% 时提醒用户优先检查打印设置/重印；不要用补偿掩盖 5% 以上的错误。
- 宽高不等 / 单张异常：让用户分别给宽高，手工写 `sx`/`sy` 或 `tag_overrides`；提醒此时 Tag 物理上不再正方形，严格位姿解算要用 `black_w_mm` / `black_h_mm`，差得多建议重印。
- 写入后，`tag_detect_image.py` 会自动读取 `manifest/print_compensation.json` 并把每个场景 Tag 的 `black_mm` 换成有效尺寸；如果文件不存在或 `enabled:false`，就按标称尺寸，不要自行假设缩放。
- 规则：**只缩放打印出来的物理尺寸**（Tag 黑边、白边、页内排版、色板锚点边长）；墙面实测位置/中心距不乘这个比例；颜色不变；色板采样不需要补偿。详见 §2.8。

### 6.3 Tag 图

```bash
python scripts/tag_detect_image.py <image> --out <out.json> --debug <debug.jpg>
```

- 检查输出：`count`、`scene_count`、`anchor_count`、`unknown_count`、`compensation.enabled`。
- 用 `lookup.py <code>` 交叉核对不熟悉的编号；用 `tag_id` 在 `registry.json` 中查标称尺寸；**下游用检测 JSON 里的 `black_mm`（有效值）**，不要回退到标称值；有补偿时看 `compensation_applied` / `scale_x` / `scale_y`。
- 回报给用户：检测到哪些 ID、对应哪张纸/角色、各自黑边（标称 → 有效）、是否混入色板锚点、哪些未知 ID。
- 不要从缩略图或文件名猜 ID；以检测 JSON 为准。`estimate_tag_pose=True` 或 PnP 需要相机内参，若用户没给内参，只报 2D 检测与 ID 映射，不要编造 3D 位姿。

### 6.4 色板图

```bash
python scripts/colorcal_sample.py <image> --device "<device>" --out samples/<device>.json --debug samples/<device>_debug.jpg
python scripts/fit_color_correction.py samples/ --out-dir calibrated/ --target first
```

- 若 `colorcal_sample.py` 报“没有找到完整色板”，让用户重拍；不要手动改锚点坐标或伪造采样结果。
- 检查 `boards[0].board_id`：同一批设备应当拍的是同一张实体色板（同一 `board_id`）；如果 `board_id` 不同，先提醒用户，不要直接拟合。
- 检查 `fit_summary.json`：`mean_delta_e76_before` → `after` 应明显下降或本来就接近 0。若没有，按 3.4 的排查顺序报告，不要只给出一句“已完成”。
- 交付文件：每设备的 `*_ccm.json` / `*_ccm.cube`、`fit_summary.json`，并说明 `target=first` 时哪台是参考设备、`.cube` 的输入输出是 sRGB 编码。
- 如果用户要的是“绝对色准/印刷色准”，明确说明这套打印色板只能做相对一致性，建议另购出厂标定的 ColorChecker。

### 6.5 绝不允许

- 编造未检测到的 Tag ID、位姿、色块测量值或校准指标。
- 修改 `manifest/` 里的几何去“适配”错误的照片；应重拍或重新打印。
- 把 A3/A4 混用时只用一个 `tag_size`。
- 把打印缩放比例乘到墙面实测距离/坐标上，或反过来用标称尺寸覆盖实测黑边。
- 把色板图混进 3DGS 训练集，或把锚点 500+ 写进场景坐标表。
- 宣称打印色板有“绝对色准”。

### 6.6 最小验收清单

- [ ] 若用户给了标称/实测黑边：`print_compensation.py show` 的比例与有效黑边正确；超过 2% 已提醒重印。
- [ ] 照片里的 Tag 均来自检测输出；ID → 纸页 → 角色 → `black_mm` 映射完成，且 `black_mm` 是有效值（`nominal_black_mm` 仅作对照）。
- [ ] 场景 Tag 不含 500–531；混用尺寸时逐 ID 使用各自有效黑边（标称 200 / 140 / 40 mm × 对应比例）。
- [ ] 色板：4 个锚点都检出、`board_id` 明确、42 个色块采样成功。
- [ ] 拟合：`fit_summary.json` 有 before/after，且 `after` 合理下降。
- [ ] 交付：JSON/CCM/LUT 文件路径 + 指标 + 局限说明（相对校准、非绝对色准）。

---

## 7. 验证边界

- 已验证：PDF 页面尺寸；90 页 / 224 次 Tag 检出（pupil-apriltags + OpenCV 双解码）；192 场景 ID + 32 锚点唯一；渲染图色板 42/42 采样；合成双设备 CCM 拟合；网页端筛选/合并/ZIP；**打印补偿链路**：设置 A3 实际 198.5 mm 后，`tag_detect_image.py` 输出 `black_mm 198.5 / nominal 200 / ×0.9925`；`lookup.py` 显示 `200 → 198.5 mm`；`clear` 后恢复 200 mm。网页计算器与生成的 JSON 已对照脚本验证。
- 未验证：实际打印机的缩放与色差、纸张平整度、实际拍摄光照、贴墙后的识别距离、3DGS 最终重建质量。**任何一步出问题，先量 100 mm 尺和黑边，再查拍摄与输入。**
