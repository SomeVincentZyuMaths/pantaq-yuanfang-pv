# 愿终聚向远方 · 月相手记 PV

Panta.Q 郭曲《愿终聚向远方》的非官方竖屏全专辑歌词 PV 制作工程。V5.4.2 按专辑顺序呈现 12 首作品，频谱由实际音轨驱动，并加入「展开光幕」双进度条。AI 用于部分插图和 PV 制作，歌曲不是 AI 生成的。

## 在线观看

[![在哔哩哔哩播放](docs/images/watch-on-bilibili.svg)](https://www.bilibili.com/video/BV1h7ktzXEPK)

[![B 站播放实拍：左侧为竖屏 PV，右侧可切换 P1 两分钟样片与 P2 完整成片](docs/images/bilibili-playback-v5.4.2.png)](https://www.bilibili.com/video/BV1h7ktzXEPK)

## 成片下载

[**V5.4.2 Release · ABi 展开光幕**](https://github.com/SomeVincentZyuMaths/pantaq-yuanfang-pv/releases/tag/v5.4.2) 收录四个文件，视频不进入 Git 历史：

| 文件 | 内容 |
|---|---|
| `P1-preview-v5.4.2.mp4` | 两分钟纯试听，12 首各 10 秒；进度显示为 `片段 ss / ss` |
| `P2-full-album-v5.4.2.mp4` | 全专辑，47:14.97；含逐句渐显的创作手记与完整单曲进度 |
| `cover-v5.4.2-4x3.jpg` | 1440×1080，首页推荐版 |
| `cover-v5.4.2-16x9.jpg` | 1920×1080，个人空间版 |

两支视频均为 1080×1920、60 fps。频谱是 16 Hz–23.5 kHz 的 100 个对数频带；P2 在手记展开后把频谱移到小封面右侧，正文和歌词各自保留阅读空间。上一版仍可从 [V5.4.1 Release](https://github.com/SomeVincentZyuMaths/pantaq-yuanfang-pv/releases/tag/v5.4.1) 下载。

## 外挂歌词字幕 · SRT

- [P1 两分钟样片字幕（24 条）](subtitles/P1-preview-v5.4.1.srt)：按实际试听剪辑和画面分句对齐。
- [P2 全专辑字幕（349 条）](subtitles/P2-full-album-v5.4.1.srt)：按完整视频的 12 章和源 YRC 时码对齐。

两份只包含歌词，不含手记或制作署名。器乐段没有歌词时留空；少数由来源把字均匀拖入长间奏的行，只短暂显示。字幕可独立导入播放器或剪辑软件，无需重编码视频。准备好 `music/album.json`、YRC 和两支 V5.4.1 成片后，在项目根目录运行 `python scripts/v5.4.1/make_srt.py` 即可复现（需要 `ffprobe`）。

## 成片实帧

下图都截自 **P2 完整版**。12 首按专辑顺序展示，每组从左到右看，再往下读下一组。每格底部是该帧在正片中的时间码。

### 01–03 · In-fishwarp ／ 一事无成的我们 ／ 中央广场

![第 1–3 首：《In-fishwarp》《一事无成的我们》《中央广场》实帧](docs/images/p2-tracks-01-03.jpg)

### 04–06 · 无耻混蛋 ／ 小地球 ／ 暧昧

![第 4–6 首：《无耻混蛋》《小地球》《暧昧》实帧](docs/images/p2-tracks-04-06.jpg)

### 07–09 · Green Symphony ／ 神圣 ／ 我觉得冷🥶

![第 7–9 首：《Green Symphony》《神圣》《我觉得冷》实帧](docs/images/p2-tracks-07-09.jpg)

### 10–12 · 虽远无处行 ／ 重构 ／ Out-愿终聚向远方

![第 10–12 首：《虽远无处行》《重构》《Out-愿终聚向远方》实帧](docs/images/p2-tracks-10-12.jpg)

### 大封面与手记布局对照

上排是歌曲开场的大封面，下排是手记展开后的小封面与频谱。以第 2、7、12 首为例，手记和底部歌词各有独立空间。

![三首曲目的两种频谱布局：大封面与手记实帧对照](docs/images/p2-layout-comparison.jpg)

## 逐曲风格与音乐标签

整张专辑可概括为 **华语流行 × 电子音乐**，不宜整体标为 Dubstep。《一事无成的我们》更突出摇滚与低音音乐的融合；《神圣》则以流行歌曲为主体，用管弦、叠录人声和史诗低音营造庄严感。下表是对照曲目手记、演奏署名及媒体分析整理的投稿参考，**不是官方逐曲流派表**；乐器、题材和人声编排是描述标签，不等于流派。

| # | 曲目 | 风格与编配 | 可用音乐标签 |
|---|---|---|---|
| 01 | In-fishwarp | Bass Music 取向的电子序曲；Drop 里突出电吉他泛音。 | Bass Music · 电吉他泛音 · Drop · 电子序曲 |
| 02 | 一事无成的我们 | 华语流行与 Rocktronic 融合；媒体指出有 Epic Dubstep 和 Deep Dubstep 元素。 | 华语流行 · Rocktronic · Epic Dubstep · Deep Dubstep |
| 03 | 中央广场 | 描写广场来去人群的都市叙事流行；都市题材不等于 City Pop。 | 华语流行 · 都市叙事 · 城市群像 · 唱作 |
| 04 | 无耻混蛋 | 带姜鹏吉他编配的华语唱作；带着自嘲写给前任。 | 华语唱作 · 吉他 · 自嘲情歌 |
| 05 | 小地球 | 以旋律传递跨时空思念的抒情流行，歌词反复回到夜空和月光。 | 抒情流行 · 思念 · 华语情歌 |
| 06 | 暧昧 | 郭曲在大学吉他社时期写下的第一首歌，与余佳运合唱；不因合作对象直接归为 R&B。 | 双男声 · 华语情歌 · 余佳运 · 校园创作 |
| 07 | Green Symphony | 东方旋律与管弦跨界；弦乐、木管和铜管之外，还有郭曲的吉他与龚爽的女声。 | 管弦跨界 · 东方旋律 · 器乐合奏 · 女声 |
| 08 | 神圣 | 管弦流行，带有 Epic Bass／Epic Dubstep 元素；唱诗班般的人声来自郭曲自己的多轨叠录。 | 管弦流行 · 人声叠录 · 唱诗班质感 · Epic Bass |
| 09 | 我觉得冷🥶 | 以虚构音乐王国为背景的戏剧叙事；署名中的圆号演奏是刘人玮。 | 戏剧叙事 · 概念歌曲 · 圆号 · 寓言 |
| 10 | 虽远无处行 | 带姜鹏吉他的自白式抒情流行，写给一路留下来的听众。 | 抒情流行 · 吉他 · 自白式唱作 · 写给听众 |
| 11 | 重构 | 郭曲自称为 **Acoustic Dance Music（声学舞曲）** 的探索，铜管声部不断向上推进。 | Acoustic Dance Music · 声学舞曲 · 铜管 |
| 12 | Out-愿终聚向远方 | 钢琴主导的尾声，保留琴凳和拖鞋的声音；制作署名另有圆号，并非纯钢琴独奏。 | 钢琴 · 器乐尾声 · 环境声 · 圆号 |

参考：[网易云音乐专辑页与创作手记](https://music.163.com/album?id=275835942) · [《电子音乐资讯》对先行曲的分析](https://electronicmusicinformation.com/gw/index/article_details.html?drysaltery_id=5678) · [郭曲访谈](https://www.xiaoyuzhoufm.com/episode/685fe14508d8fd858672487a)。演奏署名来自曲目附带的歌词／制作信息。

## 素材获取与渲染

- **下载完成品：** 安装 GitHub CLI 后运行 `node scripts/download-release.mjs`。若只看效果，直接下载 Release，无需搭建渲染环境。
- **获取音乐素材：** 项目根目录运行 `node scripts/fetch.mjs`（Node.js 22+ 和 `ffprobe`）。脚本获取网易云的专辑元数据、公开返回的完整标准 MP3、LRC/YRC 和官方封面。如果平台未提供完整可用音轨，脚本会报错；请使用已有的合法本地素材，不需要提交账号或密钥。
- **生成视频：** Python 依赖见 [`scripts/requirements.txt`](scripts/requirements.txt)。各版渲染参数、输入与输出见 [V5.1](scripts/v5.1/README-v5.1.md)、[V5.2](scripts/v5.2/README-v5.2.md)、[V5.3](scripts/v5.3/README-v5.3.md)、[V5.4.1 P2](scripts/v5.4.1/README-P2.md)。V5.4.1 的 P1 使用 [`spectrum.cjs`](scripts/v5.4.1/spectrum.cjs)，P2 使用 [`p2_full.py`](scripts/v5.4.1/p2_full.py)，封面使用 [`release_cover.py`](scripts/v5.4.1/release_cover.py)。
- **与原版一致的重渲染**需要另备 `local-assets/` 中的插图和字体、`music/专辑简介.txt` 原文，以及脚本所需的早期中间成片和阅读时间表；只克隆仓库不会获得这些文件。核心渲染依赖 FFmpeg、Python 图像库及相关版本所列的 OpenGL/NVENC 环境。

Git 跟踪源代码、脚本、配置、文档、少量 README 配图与两份成片字幕；原始曲目、原始 LRC/YRC、制作素材和成片均单独管理。歌曲、歌词、手记与官方封面的相关权利归原权利人，本仓库不授予这些素材的二次使用许可。
