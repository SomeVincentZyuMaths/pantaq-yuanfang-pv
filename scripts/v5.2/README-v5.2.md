# 竖屏 V5.2 · 深色手记

投稿选 `output/v5.2/` 根目录的 P1、P2 两个 MP4。P1 按原试听的 12 个音频选段，画面直接取对应完整阅读时间线，因此两分钟内可以看到手记。P2 不重新编辑音乐或文案，沿用 V5.1 的 42 页、12 章和同一条连续 AAC；所有阅读页使用 `v52_palette.py` 的深色调色板，不对封面、歌词或整片压暗。

复现（在项目根目录，使用新的外置 `$work`；Python、FFmpeg、GPU、字体及原始资产与 V5.1 相同）：

```powershell
python scripts/v5.2/v52_prepare.py . $work
python scripts/v5.2/vertical_v52_p2.py --root . --work $work --proof
python scripts/v5.2/vertical_v52_p1.py --root . --work $work
python scripts/v5.2/vertical_v52_p2.py --root . --work $work
python scripts/v5.2/v52_verify.py . $work
```

V5.1 的原有两支 MP4 用于拷贝 AAC、比对章节和检查；V5.1 的基础排版、时间表和歌词模块保持只读。验收从成片取样，而非仅检查排版源文件。发布目录 `审片参考/验收.json` 记录结果，时间轴用于投稿定位。
