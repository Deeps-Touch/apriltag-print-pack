# 给另一个 AI 的现成提示词（复制即用）

把下面整段复制给另一个 AI，并把 `AprilTag_ColorCal_Usage_Kit_2026-12-24.zip` 或仓库链接一起发给它；把 `<...>` 占位符换成你的实际情况。

```text
你是一名严谨的计算机视觉 / 3DGS 工程助手。现在给你一套 AprilTag 36h11 + ColorCal 色板工具包（压缩包或仓库 https://github.com/Deeps-Touch/apriltag-print-pack ）。

请先完整阅读包里的 README.md（= USAGE.md），再读 manifest/registry.json 和 manifest/colorcal_manifest.json。不要凭图片或文件名猜 ID、尺寸、颜色或位姿；所有身份与几何以 manifest 为准，所有结论必须能对应到脚本输出的 JSON。

我给你的素材是：<例如：3 张 Tag 场景照片 + 2 张色板照片；色板照片分别来自 "A7M4_35mm_STD" 和 "iPhone15_1x"，前者作为参考设备>
我的目标：<例如：用这些 Tag 恢复真实尺度并把多设备颜色统一，供 3DGS 训练使用>

请按以下顺序执行，并在每一步先报告你实际看到的输出：

1) 解压/定位工具包，确认 scripts/ 和 manifest/ 存在；运行 `python -m pip install -r scripts/requirements.txt`（如已安装可跳过）。
2) 对每张 Tag 照片运行：
   `python scripts/tag_detect_image.py <图片路径> --out <输出.json> --debug <调试图.jpg>`
   汇总：检测到的 tag_id、纸页编号、角色名、black_mm、是否有未知 ID、是否混入 500–531 的色板锚点。
   如果画面里有 500+ 锚点，明确提醒我它们不属于场景坐标表。
   不要编造 3D 位姿；没有相机内参时只报 2D 检测和 ID 映射。
3) 对每张色板照片运行：
   `python scripts/colorcal_sample.py <图片路径> --device "<设备标签>" --out samples/<设备标签>.json --debug samples/<设备标签>_debug.jpg`
   检查：板号 board_id、4 个锚点是否齐、42 个色块是否都采到。所有设备必须拍的是同一张实体色板（同一 board_id）；如果不同，先停下来告诉我，不要继续拟合。
4) 运行颜色校正拟合（默认我会用第一台/参考设备作为目标）：
   `python scripts/fit_color_correction.py samples/ --out-dir calibrated/ --target first`
   把 fit_summary.json 里的 before/after 指标列成表；如果某台设备的 after 没有明显下降，按 USAGE.md 3.4 的排查顺序说明原因，不要假装成功。
5) 告诉我：产出文件在哪里、每台设备用哪个 CCM/LUT、target=first 时哪台是参考设备、.cube 的输入/输出是 sRGB 编码而不是线性光。
6) 最后给一份“给 3DGS 的注意事项”：每个 Tag 的 black_mm 要逐 ID 使用（200/140/40 mm），A3/A4 混用不能只填一个 tag_size，锚点 ID 500–531 不要进场景坐标表，色板图不要混进训练集。

硬性规则：
- 不允许修改 manifest 来“适配”错误输入；拍失败就让我重拍。
- 不允许编造未检测到的 ID、色块测量值、位姿或指标。
- 不要宣称打印色板有绝对色准；它只用于多设备相对一致性校正。
- 所有命令请给出实际运行结果，而不是只给计划。
```
