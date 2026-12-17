# LiveSub — 给正在播放的视频配 AI 字幕

**Windows 桌面版 1.4.0 · Android 手机版 1.0.0 · 本地语音识别**

> 仓库状态：Windows 桌面版 1.4.0（新增皮肤自定义：手账纸 / 简洁模式 / 夜读）与 Android 手机版 1.0.0 均已可用。手机版源码、构建方式与倍速适配说明见 [`mobile/README.md`](mobile/README.md)。

> 界面美化与皮肤：手绘动画 / 手账纸 · 简洁模式 · 夜读 **by：查力文**

LiveSub 不要求导入视频文件。它直接抓取 Windows 正在播放的系统声音，在本地用 Whisper 识别成文字，再把字幕投到最上层的透明悬浮窗里。浏览器、本地播放器、网盘客户端、直播和会议软件，只要声音从扬声器或耳机出来，就可以配字幕。

1.2.0 起默认**自动检测播放倍速**（约 1.5×–3×）并用流式 WSOLA 把声音还原到接近常速再识别；长句会被均衡拆成**最多两行的 KTV 式字幕**，短句则保留上一句作为上下文。还可以填入**专有名词热词**，并选择中英混合、方言口音增强或粤语等语言预设。1.3.0 新增**网课特化模式**：一个开关启用课堂提示词、课程主题、热词、自动倍速与上一句上下文，并把字幕整理成可导出的 Markdown 课堂笔记。

![LiveSub 运行界面](docs/screenshot_live.png)

悬浮字幕条出现在播放器画面下方，背景透明、不拦截鼠标操作；短句显示“上一句 + 当前句”，长句自动拆成两行：

![悬浮字幕预览](docs/overlay_preview.png)

## 桌面版 1.4.0：皮肤自定义与简洁模式

窗口顶部新增“皮肤”下拉框，三套皮肤一键切换、立即生效并自动保存：

- **手账纸**（默认）：浅米色方格纸、墨线描边、硬阴影、蝴蝶结胶带与手绘气泡，保留动漫手账气质。
- **简洁模式**：浅灰白背景 + 白色卡片 + 蓝色控件，去掉方格、硬阴影、气泡尾巴和装饰贴纸，只用细边框与留白，适合长时间看字幕或学习。
- **夜读**：深蓝灰底 + 深色卡片 + 琥珀色强调色，晚上听课时屏幕不刺眼。

皮肤会同时作用于主窗口和置顶悬浮字幕条（背景、文字、描边、圆角），并记录在 `data\config.json` 的 `skin` 字段中；`paper` / `simple` / `night` 分别对应三套皮肤。切换皮肤不会打断正在播放的字幕。标题旁的签名 **by：查力文** 在三套皮肤里都会保留。

右侧“字幕悬浮窗”卡片已做紧凑排布：两个开关并排、字号/浓度/宽度三列滑杆并排，“调整字幕位置”按钮完整显示，不再因为窗口较矮或系统缩放而被裁切。

| 手账纸 | 简洁模式 | 夜读 |
| --- | --- | --- |
| ![手账纸](docs/screenshot.png) | ![简洁模式](docs/screenshot_simple.png) | ![夜读](docs/screenshot_night.png) |

## 桌面版 1.3.0：网课特化模式、自动倍速、KTV 两行字幕与专有名词

### 网课特化模式（1.3.0 新增）

- 点击窗口右上角“网课模式”开关即可启用。开启时自动：倍速改为自动检测、显示上一句字幕、识别语言设为中文（普通话，若原为自动）；关闭时恢复。录音过程中不能切换。
- 在“AI 引擎”里填写“课程主题（可选）”与“专有名词热词”。课堂提示词只在最终识别时传入，提示模型按讲解顺序保留术语、定义、公式读法和例子；热词最多 24 个，可把课程里的人名、术语、缩写提前填好。
- 左下角按钮变为“开始网课精听”。停止后新增“导出笔记”按钮，生成 Markdown 课堂笔记（.md）：包含生成时间、字幕条数/时长、课程主题、术语热词与带 `[分:秒]` 的课堂实录，UTF-8 编码；仍可同时导出 SRT。
- 自动换速后会保持全局时间轴连续：切速时先结束旧倍速下的当前句，再用已处理样本折算真实时间偏移，后续字幕与笔记时间戳不会从 0 重新开始（真实 2× 网课模式端到端测试已验证）。
- 实测（真实主窗口 `--course --auto` + 2× 物理倍速音频）：自动检测 2×、6–7 条短字幕、上一句正确、课堂笔记导出正常，时间戳从 00:00 连续递增到 00:10 之后。
- 说明：课堂提示词和热词是解码辅助，不能保证 100% 识别每个专业术语；当前版本只改进了识别与整理流程，没有内置专门的方言/学科大模型。

### 自动倍速适配（不再手动切倍速）

- “播放倍速”默认是**自动检测**：程序根据语音的音节节奏估计大约 1.5× / 1.75× / 2× / 2.5× / 3×，连续两次得到相同结论后切到对应档位，之后用流式 WSOLA（波形相似叠加）把音频还原到接近 1× 语速：不改变音调，输出时长精确等于输入 × 倍速，时间戳自动映射回播放时间。
- 自动识别需要先积累约 4 秒声音，并经过约 3 次分析，通常开始播放后 7–8 秒生效；生效前这一段仍按原速识别，状态栏会显示“自动检测到 2× 倍速 · 已启用 WSOLA 语速还原（语速 11.2 音节/秒）”。
- **1.25× 默认自动不切**（与自然语速差异太接近，容易误判），想用 1.25× 适配请在“播放倍速”里手动选择。1.5×–3× 也可以随时手动锁定，方便按自己的听感校准。
- 自动检测是启发式估计：说话人本身语速差异、背景音乐和噪声都会影响结果。发现检测不准时，手动选择播放器实际倍速即可；切到手动后不会再自动改动，重启后沿用你的选择。
- 停止时会 flush 剩余 WSOLA 缓冲；录音中切换自动/手动模式会先结束当前句，不会吞字幕。

**真实倍速实测**（`tools\probe_desktop_speed.py`）：先合成正常 1× 中文语音，再用 WSOLA 物理压缩到 1.5× / 2× / 3× 作为测试音频（不再用 edge-tts 的语速参数假装 3×），比较直接识别与 WSOLA 还原后的识别。Whisper small 的结果：

| 倍速 | 整段 CER（直送 → 还原后） | 流式 VAD 切出句数（直送 → 还原后） | 还原后流式 CER |
| --- | --- | --- | --- |
| 1.5× | 2.0% → 2.0% | 6 → **8** | 1.0% → **0.0%** |
| 2.0× | 1.0% → 2.0% | 6 → **8** | 1.0% → **0.0%** |
| 3.0× | 7.9% → **2.0%** | 2 → **6** | 10.9% → **1.0%** |

3× 下直接识别会把多句并成 2 条、出现 5 连“试”等漏字错字；WSOLA 还原后恢复 6 条较短字幕，流式 CER 从 10.9% 降到 1.0%。脚本会校验输出时长精确、句数增加且流式错误率不升高，全部通过时打印 `SPEED_DESKTOP_OK`。

### KTV 两行字幕与更短切分

- VAD 的默认静音阈值从 448 ms 收紧到 **288 ms**，最长单句从 14 秒缩短到 **7 秒**，局部刷新间隔改为 0.6 秒；语速再快，也会在句间停顿处及时收句。
- 悬浮窗总高度最多 **两行**：
- 当前句较短时：上面一行淡色小字显示**上一句**，下面一行大字显示当前句（可用“上一句字幕”开关关闭）；
  - 当前句较长时：自动隐藏上一句，把当前句按标点/空格**均衡拆成两行**，避免出现省略号、行首标点或断在英文单词中间；
  - 极长句最多两行，第二行超出部分才省略；定位模式、停止会话时清空标题与上一句。
- 这解决了“字幕总是太长、切成一大坨”的问题：先前版本 2× 测试曾把 5 句并成一条 13 秒字幕；现在会拆成 6–8 条短字幕，并保留上下文。

### 专有名词热词与方言预设

- **热词（专有名词）**：在“AI 引擎”卡片下方填入人名、公司名、产品名、缩写等，用逗号或换行分隔，最多 24 个、200 个字符，自动保存。热词只加在最终识别上（每窗偏置，不污染临时字幕），下一句生效；适合 `DeepSeek, LiveSub, WSOLA, 项思远` 这类专有名词。切换模型、重开程序后仍保留。
- 实测同一句标准中文 TTS（“欢迎使用 DeepSeek 和 LiveSub，WSOLA 负责倍速语速还原。项思远在渝北区测试方言增强。”）：不加词时识别出“Deep Seat / Lives Up / Busola / 向思远”；加入 `DeepSeek, LiveSub, WSOLA, 项思远, 渝北区` 后，这些名字全部正确（“渝北区”仍误成“与北区”，说明热词不是万能的）。
- **语言预设**新增“中文（中英混合）”和“中文（方言口音增强）”，加上原有自动、中文（普通话）、粤语、英语、日语、韩语。中英混合预设会提示模型保留英文单词和缩写，适合技术视频和课程；方言口音增强预设给中文识别一点口音提示。
- 需要诚实说明：Whisper 对普通话/粤语以外的强方言支持有限，语言预设和热词只是解码提示，无法把完全听不懂的方言变成标准普通话。真要提高四川话、闽南语等强方言，建议切换到 `large-v3-turbo` 并试用方言微调模型，或关注 SenseVoiceSmall、FunASR、VoxLect 这类专门方案（见 [`docs/open-source-notes.md`](docs/open-source-notes.md)）。本次没有把大模型推理引擎打进安装包。

## 开源调研与借鉴

做手机版与电脑版前都先在 GitHub 做了开源检索和功能对比（脚本检索了 60 多个相关仓库），并查了 faster-whisper 的热词机制。结论与落地情况：

- [alphacep/vosk-android-demo](https://github.com/alphacep/vosk-android-demo)（1065★）与 [alphacep/vosk-android-service](https://github.com/alphacep/vosk-android-service)：验证 Vosk 离线流式 Android 方案的成熟度，手机版采用 Vosk 中文小模型并自行实现采集、悬浮窗、权限与倍速链路。
- [SakiRinn/LiveCaptions-Translator](https://github.com/SakiRinn/LiveCaptions-Translator)（4252★，Apache-2.0）：Windows 实时字幕的悬浮窗多句显示、字号/透明度/历史导出等体验值得参考。电脑版借此采用“上下文连读”思路，独立实现“上一句字幕”，没有复制其代码。
- [niyongsheng/AudioScript](https://github.com/niyongsheng/AudioScript)（527★，MIT）：系统/应用/麦克风捕获、流式离线识别、悬浮窗行数可调、托盘常驻与单实例。对比后本轮优先落地自动倍速、两行字幕与热词，托盘常驻列为后续候选。
- [emidium-science/realtime-captions-system-audio](https://github.com/emidium-science/realtime-captions-system-audio)（47★，MIT）：WASAPI loopback + Whisper、partial/final 两阶段、回环诊断。其思路与 LiveSub 的 Silero VAD + 两阶段识别一致，后续可增加“回环自检”页。
- [abb128/LiveCaptions](https://github.com/abb128/LiveCaptions)（1817★，GPL-3.0，Linux）：本地桌面字幕、可调字体与 Token 置信度渐隐；仅参考交互思路，未复制 GPL 代码。
- [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper) 的 hotwords 机制（[PR #731](https://github.com/SYSTRAN/faster-whisper/pull/731)）：热词在每个解码窗口生效，专有名词纠正明显优于只作用于首窗的 initial_prompt；本版热词与 prompt echo 防护借鉴了这些公开经验。
- 方言方向的后续候选：[SenseVoiceSmall](https://github.com/FunAudioLLM/SenseVoice)（中文/粤语/英语/日语/韩语，带方言与情感事件能力）、[FunASR](https://github.com/modelscope/FunASR)、[VoxLect](https://huggingface.co/tiantiaf/voxlect-mandarin-cantonese-dialect-whisper-large-v3)。
- 其他对比过的项目包括 [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)（流式 Zipformer，手机端后续升级候选）、[ggml-org/whisper.cpp](https://github.com/ggml-org/whisper.cpp)、[chidiwilliams/buzz](https://github.com/chidiwilliams/buzz)、[KoljaB/RealtimeSTT](https://github.com/KoljaB/RealtimeSTT)、[ufal/whisper_streaming](https://github.com/ufal/whisper_streaming)、[thewh1teagle/vibe](https://github.com/thewh1teagle/vibe)。详细对比见 [`docs/open-source-notes.md`](docs/open-source-notes.md)。

## 手机版（Android）

LiveSub 手机版把离线字幕带到 Android 8.0+：用系统回放捕获（Android 10+）或麦克风拾音，本机 Vosk 中文小模型实时识别，字幕以透明悬浮窗显示，不挡视频操作。

**倍速适配（手机版重点特性）**：看 1.25×–3× 倍速视频时，在 App 首页选同样的倍速。识别前先用流式 WSOLA 把声音还原到接近 1× 语速并保持音调，再送识别。手机端 Vosk 小模型在 1.5×/2× 的实测 CER 为 4.0%→**2.0%**、40.6%→**0.0%**；3× 的早期 TTS 样本后来发现被服务端钳制到约 2×，已从手机版文档中删除该数字。手机版 Java WSOLA 与桌面版 Python WSOLA 算法一致，桌面版用物理 3× 音频的实测把整段 CER 从 7.9% 降到 2.0%、流式 CER 从 10.9% 降到 1.0%。

手机版源码、构建脚本与可安装 APK 位于 [`mobile/`](mobile/README.md)：APK 文件为 `mobile/LiveSub-Android-1.0.0.apk`（使用说明见 `mobile/使用说明.txt`；本地重新构建输出到 `mobile/dist/LiveSub-Android-1.0.0.apk`）。构建环境无 Android 真机或模拟器，手机版通过了构建、签名、清单/资源/模型检查及桌面端倍速识别复现，尚未做真机运行测试。

## 获取与运行

- **直接使用**：在 [Releases](https://github.com/Amoris0807/LiveSub/releases/tag/v1.4.0) 下载 `LiveSub-1.4.0-win64.zip`，解压后双击 `LiveSub.exe`（内置 `small` 模型，免安装 Python）。
- **本机源码版**：双击桌面的 `LiveSub AI 字幕.lnk` 或项目目录的 `LiveSub.lnk`，无需手动开命令行；需要看输出时用 `LiveSub-debug.bat`。源码环境已安装好依赖与模型。
- **从源码运行**：安装 Python 3.10+ 后运行 `setup.bat` 创建 `.venv` 并安装依赖；首次运行会自动下载 `small` 模型（约 465 MB）。之后双击 `LiveSub.bat` 无控制台启动；运行日志在 `logs\livesub.log`。
- 分享给没有 Python 的朋友：发 `LiveSub-1.4.0-win64.zip` 即可，具体见下文“分享给朋友（独立包）”。

### 三步开始配字幕

1. 先播放要看的视频，并确认它从哪个设备出声。
2. 打开 LiveSub。在右侧“声音来源”选中**视频实际使用的播放设备**（默认已经选中系统默认输出）；播放倍速保持“自动检测”即可。
3. 点左下角“开始配字幕”，或按 `Ctrl+Alt+S`。开始播放视频，透明字幕条会出现在屏幕下方；按 `Ctrl+Alt+P` 后拖动字幕条可调整位置。

> 电脑有多个输出设备时，选错设备会听不到声音、也就不会出字幕。本机默认输出是 `扬声器 (Misiom-Shooter)`，另有 `H25T7-3 (NVIDIA High Definition Audio)` 和 `Realtek(R) Audio`。打开“声音来源”的下拉框，选正在播放视频的那个即可。

## 功能

- **系统声回环采集**：基于 WASAPI loopback（PyAudioWPatch），按设备原生 48 kHz 采集后流式重采样到 16 kHz，耳机和外放都适用，无需虚拟声卡。
- **本地 AI 识别**：faster-whisper + Silero VAD。自动跳过音乐、静音和空白片段，只把有人声的片段送去识别。
- **网课特化模式**：头部一键开启；自动整理倍速/上下文/语言设置，显示课程主题与热词输入，课堂提示词只加在最终识别，停止后可导出带时间戳的 Markdown 课堂笔记。
- **自动/手动倍速适配 1.25×–3×**：自动根据音节节奏判断约 1.5×–3× 倍速（7–8 秒内生效），流式 WSOLA 将音频还原到接近常速并保持音调，恢复句间停顿与分句；1.25× 和特殊场景可手动选择。
- **KTV 两行字幕**：最长单句 7 秒，语音停顿 288 ms 收句；短句显示上一句+当前句，长句自动均衡拆两行（最多两行），支持用“上一句字幕”开关关闭。
- **专有名词热词**：最多 24 个词、200 字，持久化保存，最终识别窗口偏置，下一句生效；带提示词回声过滤，避免把热词表当成字幕显示。
- **多语言与方言预设**：自动识别、中文（普通话）、中文（中英混合）、中文（方言口音增强）、粤语、英语、日语、韩语；中文结果自动转简体。
- **NVIDIA GPU 加速**：优先 CUDA `float16`，初始化失败自动回退 CPU `int8` / `float32`，并在状态栏说明。
- **悬浮字幕窗**：始终置顶、透明背景、鼠标穿透，不挡播放器操作；无新字幕约 7 秒后自动隐藏。字号、背景浓度、最大宽度实时可调，可切换输出屏幕。
- **字幕记录与导出**：左下角保存本次会话所有最终字幕，可清除或导出为 SRT 文件（UTF-8 BOM）。
- **本地优先**：音频和字幕都留在本机；只有首次下载模型时需要联网。模型目录 `models\faster-whisper-small` 已下载完成，离线可用。

## AI 引擎与模型

| 模型 | 体积 | 适合场景 |
| --- | --- | --- |
| 极速 · base | 约 140 MB | 快速对白、低配电脑 |
| 均衡 · small（默认，已安装） | 约 465 MB | 速度与准确度平衡，大多数视频 |
| 精准 · medium | 约 1.46 GB | 长句、口音，建议独显 |
| 旗舰 · large-v3-turbo | 约 1.55 GB | 多语言与方言最强档，建议 RTX 显卡 |

未安装的模型可以在“AI 引擎”卡片里点“下载并加载”，或直接点开始配字幕，让程序自动下载后开始。下载支持断点续传，镜像按 `hf-mirror.com` → `huggingface.co` 顺序尝试，进度和速度显示在卡片里。

识别语言默认是“自动识别”。中文视频优先选“中文（普通话）”；有英文术语时用“中文（中英混合）”；粤语选“粤语”；口音明显时选“中文（方言口音增强）”或换更大的模型。热词填在语言下方，逗号或换行分隔，例如 `DeepSeek, LiveSub, WSOLA, 项思远`。

## 设置说明

| 设置 | 作用 |
| --- | --- |
| 网课模式 | 一键启用课堂提示词，自动检测倍速、显示上一句、中文普通话；可填课程主题；停止后可导出 Markdown 课堂笔记 |
| 人声灵敏度 1–10 | 越大越容易把轻声当成语音，环境嘈杂时调低。默认 5 |
| 播放倍速 | **自动检测（默认）** / 1× 原速 / 1.25× / 1.5× / 1.75× / 2× / 2.5× / 3×。自动检测约 1.5×–3×；1.25× 需手动选择，手动后不再自动改动 |
| 识别语言 | 自动 / 中文（普通话）/ 中文（中英混合）/ 中文（方言口音增强）/ 粤语 / 英语 / 日语 / 韩语 |
| 专有名词热词 | 逗号或换行分隔，最多 24 个、200 字；只加在最终识别上，下一句生效 |
| GPU 加速 | 关闭后强制使用 CPU；切换时会重新加载模型 |
| 字幕字号 20–84 px | 悬浮字幕的字体大小，可实时滑动调整 |
| 背景浓度 25–95% | 字幕卡片背景的不透明度 |
| 最大宽度 35–98% | 字幕条最多占当前屏幕宽度的比例，长句在此宽度内均衡折成两行 |
| 字幕显示屏幕 | 多显示器时选择悬浮窗落在哪块屏幕 |
| 上一句字幕 | 当前句较短时在正文上方多显示一行上一句最终字幕；当前句需要两行时自动让位 |
| 调整字幕位置 | 进入可拖动模式；拖到目标位置松手即保存，再次点击或按 `Ctrl+Alt+P` 退出 |

全局热键：

- `Ctrl+Alt+S`：开始 / 停止配字幕
- `Ctrl+Alt+P`：进入 / 退出调整字幕位置

如果其他软件占用了这两个热键，底部的快捷键提示会变成“全局快捷键未注册”，用按钮操作即可。

## 常见问题

**点了开始但没有字幕**

- 检查“声音来源”是不是视频实际出声的设备，这是最常见的原因。
- 检查播放器是否启用了 WASAPI 独占模式或 ASIO 输出；LiveSub 只能捕获共享模式下的系统声。
- 把“人声灵敏度”调到 7–8 再试；纯音乐或无人声片段不会产生字幕，这是有意过滤。
- 确认视频本身有声音，系统音量不是 0，也没有静音。

**识别有错字、专有名词不准**

- 先把人名、品牌、缩写填进“专有名词热词”，下一句就会生效；最多 24 个词，别把整段台词塞进去。
- 切到 `medium` 或 `large-v3-turbo`，显卡可用时速度仍然足够。
- 中文视频尽量把识别语言固定为“中文（普通话）”；有英文术语时选“中文（中英混合）”。
- 背景音乐太响、多人抢话或口音很重时，识别质量会下降。强方言建议换大模型或专门的 SenseVoice/FunASR 方案（未内置）。

**自动检测的倍速不准 / 要等多久**

- 自动检测需要约 4 秒声音、3 次分析，开始后约 7–8 秒生效；生效前按原速识别，随后状态栏显示检测到的倍速。
- 说话人本身语速很慢（每分钟约 180–220 字）时可能被当成 1×；说得特别快也可能被高估。发现不准时在“播放倍速”里手动选择播放器实际倍速，手动设置优先。
- 1.25× 默认不会自动检测（和自然差异太接近），请手动选 1.25×。
- 背景音乐很响或音效密集时，节奏估计会受影响；状态栏没有出现“自动检测到 X×”时直接手动指定即可。

**倍速看剧时漏字，或一大段并成一条字幕**

- 1.3.0 默认自动适配；如果没有识别出倍速，手动选择相同倍速（如 2×）。倍速越高，原声的停顿越短，不开启适配时 VAD 容易把多句并成一条；WSOLA 会把停顿和语速一起还原到接近常速，分句和识别都会更稳。
- 3× 真实测试中，直送时 5 句并成 2 条且有错字，适配后恢复为 6 条、流式 CER 1.0%。
- 倍速适配只改变识别前的音频，不改变播放器速度、不改变音调，也不会上传音频。

**字幕还是太长怎么办**

- 1.2.0 起已把最长单句从 14 秒缩到 7 秒，并把长句均衡拆成两行；如果仍然偏长，可把“最大宽度”调小一点，让每行更短、更早折行。
- 连续说话不停顿、语速极快时，单句仍可能接近 7 秒上限；这是为了防止频繁打断句子故意留的上限，可配合 2×/3× 倍速适配使用。

**下载模型失败**

模型页镜像偶发超时。重新点“下载并加载”会从已下载的部分继续。公司网络或代理环境可以设置环境变量 `LIVESUB_HF_ENDPOINT` 指向可访问的镜像地址。手动下载时，把对应仓库的文件放进 `models\faster-whisper-<模型名>` 即可（例如 `small` 需要 `config.json`、`model.bin`、`tokenizer.json`、`vocabulary.txt`）。

**显卡明明可用，状态栏却提示已回退 CPU**

通常是 CUDA 运行库或 cuDNN 与显卡驱动不匹配，或显存被其他程序占满。程序会自动回退，不影响使用；日志 `logs\livesub.log` 里有原始报错。更新显卡驱动和 CUDA 运行库后重启 LiveSub 即可再次尝试。

**字幕条被播放器的全屏窗口盖住**

LiveSub 每 1.8 秒会重新置顶一次。个别游戏或独占全屏播放器会强制占据顶层；把播放器改为“无边框全屏”或“窗口化全屏”即可。悬浮窗在定位模式下会临时恢复鼠标响应，松手后又恢复穿透。

**换了一台电脑怎么安装**

最省事的方式是直接把打包好的独立分享文件夹 `dist\LiveSub`（或 `LiveSub-1.4.0-win64.zip`）发给对方，对方解压后双击 `LiveSub.exe` 即可，无需安装 Python。独立包说明见下一节。

如果希望用自己的 Python 环境运行源码版：

1. 安装 64 位 Python 3.10–3.12，安装时勾选 “Add python.exe to PATH”。
2. 双击 `setup.bat`，脚本会创建 `.venv` 并安装 `requirements.txt`。
3. 双击 `LiveSub.bat`。首次选择未安装的模型时，程序会自动下载。

## 分享给朋友（独立包）

`dist\LiveSub\` 是 PyInstaller 打出的免安装分享目录，`LiveSub-1.4.0-win64.zip` 是对应的压缩包。整个目录可以拷到没有安装 Python 的 Windows 10/11 x64 电脑上直接运行：

- `LiveSub.exe` + `_internal\`：程序与运行库；
- `models\faster-whisper-small\`：内置的 `small` 语音模型，首次打开即可离线识别；
- `使用说明.txt`：给收件人的简明操作说明。

当前成品：`dist\LiveSub\`（约 795 MB）与 `dist\LiveSub-1.4.0-win64.zip`（约 556.3 MB，583,275,031 字节，SHA-256 `CC9ED9DB9132D9EA34DBB474E5D76453A52A65AFC5459468B965BE4017833AB7`，见文末“版本与校验”）。打包版已验证可直接启动，并在无配置首次启动时自动以 CPU `int8` 加载内置 `small` 模型；1.4.0 的三套皮肤、网课模式、自动倍速、两行字幕与热词会随独立包一起提供。

注意：

- 独立包**不包含 CUDA 运行库**（未打包 PyTorch），因此运行时会自动回退 CPU `int8`，首次加载模型约 10~25 秒。CPU 识别已经足够日常视频字幕，若需要 GPU 加速，请用源码目录的 `.venv` + `LiveSub.bat`。
- 程序没有数字签名，通过浏览器或聊天软件接收的压缩包/可执行文件可能触发 Windows SmartScreen“已保护你的电脑”，需要点“更多信息 → 仍要运行”。
- 不要把开发目录整体发给别人：`.venv\`、`test_audio\`、`tools\`、快捷方式和批处理脚本都是本机开发用的，发给别人只需 `dist\LiveSub` 或压缩包。
- `config.py` 在冻结状态下会把 `ROOT` 设为 `LiveSub.exe` 所在目录，所以模型、配置、日志都在包内相对路径下，整个文件夹可以整体移动。

如需重新打包，在项目目录运行（先激活 `.venv`）：

```powershell
python -m PyInstaller --noconfirm --clean --name LiveSub --windowed --icon assets\livesub.ico --paths . `
  --collect-all faster_whisper --collect-all ctranslate2 --collect-all av `
  --collect-all onnxruntime --collect-all opencc --collect-all pyaudiowpatch `
  --collect-all tokenizers --collect-all huggingface_hub --hidden-import _portaudiowpatch `
  --exclude-module torch --exclude-module torchaudio --exclude-module torchvision `
  --exclude-module numba --exclude-module llvmlite --exclude-module scipy --exclude-module pandas `
  --exclude-module PIL --exclude-module lxml --exclude-module win32 --exclude-module win32com `
  --exclude-module cryptography --exclude-module aiohttp --exclude-module matplotlib `
  --exclude-module IPython --exclude-module pytest run_livesub.py
```

构建完成后把 `models\faster-whisper-small` 复制到 `dist\LiveSub\models\`，再把 `使用说明.txt` 复制到 `dist\LiveSub\`，删除测试生成的 `dist\LiveSub\data`、`dist\LiveSub\logs`。最后在项目根目录运行：

```powershell
python tools\make_share_zip.py
```

它会根据 `config.APP_VERSION` 生成带 UTF-8 文件名标志的 `dist\LiveSub-1.4.0-win64.zip`。不要用 Windows 自带的 `tar.exe` 压缩这个目录，它会把中文文件名按本地代码页写入，解压后 `使用说明.txt` 会变成乱码文件名。

## 项目结构

```text
LiveSub\
├─ LiveSub.bat           无控制台启动
├─ LiveSub-debug.bat     控制台式启动（排错用）
├─ setup.bat             在新电脑创建 .venv 并安装依赖
├─ LiveSub.lnk           本机一键启动快捷方式
├─ 使用说明.txt           随分享包一起发给别人的操作说明
├─ requirements.txt      运行依赖（版本已按本机验证锁定）
├─ livesub\
│  ├─ audio_capture.py   WASAPI 回环采集、流式重采样
│  ├─ vad.py             流式分段器（Silero 概率 + 能量兜底，默认 288ms/7s）
│  ├─ speech_vad.py      Silero VAD ONNX 流式推理
│  ├─ speed_detect.py    自动倍速检测（音节节奏 + 中位数滤波）
│  ├─ timescale.py       流式 WSOLA 倍速还原（1.25×–3×）
│  ├─ transcriber.py     模型下载/加载/转写/简体转换/热词与提示词
│  ├─ catalog.py         模型、语言预设与提示词
│  ├─ engine.py          采集线程、自动切速、识别线程与 Qt 信号桥
│  ├─ overlay.py         置顶、透明、穿透的 KTV 两行字幕悬浮窗
│  ├─ widgets.py         自定义控件、字幕舞台与 SRT 导出
│  ├─ ui.py              主窗口与全部交互逻辑
│  └─ app.py / __main__.py  程序入口
├─ models\               本地模型（faster-whisper-small 已就绪）
├─ assets\               应用图标
├─ docs\                 运行截图、SRT/课堂笔记示例与开源调研笔记
├─ tests\                49 项自动化测试
├─ test_audio\           自带中文测试语音
└─ tools\                截图、图标与端到端验证脚本
```

## 验证与开发

在本目录运行全部自动化测试（49 项，覆盖 VAD 分段、Silero 一致性、配置与旧版迁移、自动倍速检测与热词解析、倍速 WSOLA 长度/音高/分块一致性、上一句与 KTV 两行字幕、网课模式预设/课堂提示词/课堂笔记导出、皮肤配置/主题注册/运行时切换与保存/按钮完整显示、转写文本清理、WASAPI 回环静音不挂起、悬浮窗穿透/拖动、SRT 导出）：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

查看版本：

```powershell
.\.venv\Scripts\python.exe -m livesub --version
```

真实验证脚本：

- `tools\probe_ui_e2e.py`：启动真实主窗口，从独立虚拟输出端点 `H25T7-3` 回放测试音频，验证字幕、悬浮窗、停止与 SRT 导出。默认 6 句原速；`--wav test_audio\long_dialogue_2x.wav --speed 200` 验证手动 2× 适配、上一句字幕与状态栏倍速标识；`--auto --wav test_audio\long_dialogue_2x.wav --expected 4 --screenshot docs\screenshot_live.png` 验证自动检测 2×（字幕、上一句、停止回 idle）；`--course --auto --wav test_audio\long_dialogue_2x.wav --expected 4 --screenshot docs\screenshot_live.png` 验证网课模式、课堂笔记与换速后时间戳连续。
- `tools\probe_desktop_speed.py`：合成 1× 正常语音→WSOLA 物理压缩到 1.5×/2×/3×→还原，对整段和 Silero VAD 流式两种方式算 CER，校验长度、句数与流式 CER 提升，应打印 `SPEED_DESKTOP_OK`。
- 测试用的 `edge-tts`、`Pillow`、`vosk` 只在开发验证时使用，不是运行必需。

主要运行数据都在项目目录内：

- 配置：`data\config.json`
- 日志：`logs\livesub.log`
- 模型：`models\`
- 导出的字幕：由“导出 SRT”自行选择保存位置

## 版本与校验

- 桌面版 1.4.0：新增三套皮肤（手账纸 / 简洁模式 / 夜读）与顶部皮肤选择器，主窗口与悬浮字幕即时换肤、自动保存；界面精简为统一微软雅黑 UI 字体；移除胶带、波点、星芒、气泡尾巴等装饰；签名 by：查力文；右侧卡片紧凑化，“调整字幕位置”按钮完整显示；单元测试 49 项通过（含皮肤配置、主题注册、运行时切换与保存、按钮可见性回归测试）。
- 桌面版 1.3.0：网课特化模式（课堂提示词+课程主题+热词联动、自动倍速/上一句默认、Markdown 课堂笔记导出、换速后时间轴连续）、自动/手动倍速适配、自动倍速检测、KTV 两行字幕与更短 VAD 阈值、专有名词热词与方言预设；单元测试 44 项通过，网课模式真实 2× 主窗口端到端通过（6–7 条字幕、笔记时间戳连续）。
- 桌面版独立包：`dist\LiveSub-1.4.0-win64.zip`，583,275,031 字节（约 556.3 MB），SHA-256 `CC9ED9DB9132D9EA34DBB474E5D76453A52A65AFC5459468B965BE4017833AB7`。
- 手机版 1.0.0：`mobile\LiveSub-Android-1.0.0.apk`（SHA-256 `AB87921EFAC23799575FF452CDD6004BA26B7DD6C8A6AAFF844ED233E8DE517B`），详见 [`mobile/README.md`](mobile/README.md)。
