# LiveSub — 给正在播放的视频配 AI 字幕

**Windows 桌面版 1.1.0 · Android 手机版 1.0.0 · 本地语音识别**

> 仓库状态：Windows 桌面版 1.1.0（新增倍速适配与上一句字幕）与 Android 手机版 1.0.0 均已可用。桌面版见下方说明；手机版源码、构建方式与倍速适配说明见 [`mobile/README.md`](mobile/README.md)。

LiveSub 不要求导入视频文件。它直接抓取 Windows 正在播放的系统声音，在本地用 Whisper 识别成文字，再把字幕投到最上层的透明悬浮窗里。浏览器、本地播放器、网盘客户端、直播和会议软件，只要声音从扬声器或耳机出来，就可以配字幕。看倍速视频时可选 1.25×–3× 倍速适配，识别前先用 WSOLA 把声音还原到接近常速并保持音调，减少漏字和整段粘连。

![LiveSub 运行界面](docs/screenshot_live.png)

悬浮字幕条出现在播放器画面下方，背景透明、不拦截鼠标操作：

![悬浮字幕预览](docs/overlay_preview.png)

## 桌面版 1.1.0：倍速适配与上一句字幕

**倍速适配**：播放器开 1.25×、1.5×、1.75×、2×、2.5× 或 3× 时，在“声音来源”卡片的“播放倍速”里选择同样倍速。LiveSub 会在 VAD 分句和识别之前用流式 WSOLA（波形相似叠加）把音频还原到接近 1× 语速：不改变音调，输出时长精确等于输入 × 倍速，时间戳自动映射回原播放时间；停止时会把剩余缓冲冲刷完整。原速播放保持 1×，不增加任何处理。

同一段 5 句中文对话的倍速实测（`tools\probe_desktop_speed.py`，整段与 Silero VAD 流式两种方式）：

| 倍速 | 整段 Whisper CER（原声 → 适配） | 流式 VAD 句数（原声 → 适配） | 适配后流式 CER | Vosk 小模型 CER（原声 → 适配） |
| --- | --- | --- | --- | --- |
| 1.5× | 2.0% → 2.0% | 2 → **6** | 0.0% | 4.0% → **2.0%** |
| 2.0× | 1.0% → 2.0% | 1 → **6** | 1.0% | 39.6% → **0.0%** |
| 3.0× | 1.0% → 11.9% | 1 → **8** | 1.0% | 39.6% → **4.0%** |

整段 Whisper 对合成清晰语音本来就较鲁棒，3× 时整段识别还会被 30 秒窗口截断；更贴近实时字幕的收益在**流式 VAD 分句**：原声 2×/3× 会把 5 句并成一条 13 秒长字幕，开启适配后恢复为逐句显示，流式 CER 不升高；手机端同款 Vosk 小模型的字错率也从 39.6% 降到 0%–4%。实测脚本会打印每个倍速的长度、句数与 CER，并以 `SPEED_DESKTOP_OK` 表示通过。

**上一句字幕（开源借鉴）**：悬浮窗默认在正文上方多显示一行较小的上一句最终字幕，长对话读起来更连贯，可在“字幕悬浮窗”卡片里用“显示上一句字幕”开关关闭；临时字幕更新时保留上一句，停止会话或进入定位模式时清空。

## 开源调研与借鉴

做手机版与电脑版前都先在 GitHub 做了开源检索和功能对比（脚本在一次调研中检索了 30+ 个相关仓库），结论与落地情况：

- [alphacep/vosk-android-demo](https://github.com/alphacep/vosk-android-demo)（1065★）与 [alphacep/vosk-android-service](https://github.com/alphacep/vosk-android-service)：验证了 Vosk 离线流式 Android 方案的成熟度，手机版采用 Vosk 中文小模型并自行实现采集、悬浮窗、权限与倍速链路。
- [SakiRinn/LiveCaptions-Translator](https://github.com/SakiRinn/LiveCaptions-Translator)（4252★，Apache-2.0）：Windows 实时字幕的悬浮窗多句显示、字号/透明度/历史导出等体验值得参考。电脑版 1.1.0 借鉴其“上下文连读”思路，独立实现了“显示上一句字幕”开关，没有复制其代码。
- [niyongsheng/AudioScript](https://github.com/niyongsheng/AudioScript)（527★，MIT）：系统/应用/麦克风捕获、流式离线识别、悬浮窗行数/颜色可调、托盘常驻与单实例。对比后本次优先落地倍速适配与上一句字幕，托盘常驻列为后续候选。
- [emidium-science/realtime-captions-system-audio](https://github.com/emidium-science/realtime-captions-system-audio)（47★，MIT）：WASAPI loopback + Whisper、partial/final 双阶段、回环诊断与实时写文本。其分段与 partial/final 思路与 LiveSub 的 Silero VAD + 两阶段识别一致，后续可增加“回环自检”页。
- [abb128/LiveCaptions](https://github.com/abb128/LiveCaptions)（1817★，GPL-3.0，Linux）：本地桌面/麦克风字幕与可调字体、可选 Token 置信度渐隐；仅参考交互思路，未复制 GPL 代码。
- 其他对比过的项目包括 [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)（16659★，流式 Zipformer Android APK 可自行构建，作为手机端后续升级候选）、[ggml-org/whisper.cpp](https://github.com/ggml-org/whisper.cpp)（非流式，手机实时分句成本高）、[chidiwilliams/buzz](https://github.com/chidiwilliams/buzz)、[KoljaB/RealtimeSTT](https://github.com/KoljaB/RealtimeSTT)、[ufal/whisper_streaming](https://github.com/ufal/whisper_streaming)、[thewh1teagle/vibe](https://github.com/thewh1teagle/vibe)。详细对比与完整检索结果见 [`docs/open-source-notes.md`](docs/open-source-notes.md)。

## 手机版（Android）

LiveSub 手机版把离线字幕带到 Android 8.0+：用系统回放捕获（Android 10+）或麦克风拾音，本机 Vosk 中文小模型实时识别，字幕以透明悬浮窗显示，不挡视频操作。

**倍速适配（手机版重点特性）**：看 1.25×–3× 倍速视频时，在 App 首页选同样的倍速。识别前先用流式 WSOLA 把声音还原到接近 1× 语速并保持音调，再送识别，解决倍速导致的大段漏字/错字。同一段 5 句中文对话的实测（手机端所用的 Vosk 小模型，字符错误率 CER）：

| 倍速 | 直送识别 | 开启倍速适配 |
|---|---|---|
| 1.5× | 4.0% | **2.0%** |
| 2.0× | 40.6% | **0.0%** |
| 3.0× | 39.6% | **4.0%** |

手机版源码、构建脚本与可安装 APK 位于 [`mobile/`](mobile/README.md)：APK 文件为 `mobile/LiveSub-Android-1.0.0.apk`（使用说明见 `mobile/使用说明.txt`；本地重新构建输出到 `mobile/dist/LiveSub-Android-1.0.0.apk`）。构建环境无 Android 真机或模拟器，手机版通过了构建、签名、清单/资源/模型检查及桌面端倍速识别复现，尚未做真机运行测试。

## 获取与运行

- **直接使用**：在 [Releases](https://github.com/Amoris0807/LiveSub/releases/tag/v1.1.0) 下载 `LiveSub-1.1.0-win64.zip`，解压后双击 `LiveSub.exe`（内置 `small` 模型，免安装 Python）。
- **从源码运行**：安装 Python 3.10+ 后运行 `setup.bat` 创建 `.venv` 并安装依赖；首次运行会自动下载 `small` 模型（约 465 MB）。之后双击 `LiveSub.bat` 无控制台启动；需要看输出时用 `LiveSub-debug.bat`；运行日志在 `logs\livesub.log`。
- 分享给没有 Python 的朋友：发 `LiveSub-1.1.0-win64.zip` 即可，具体见下文“分享给朋友（独立包）”。

### 三步开始配字幕

1. 先播放要看的视频，并确认它从哪个设备出声。
2. 打开 LiveSub。在右侧“声音来源”选中**视频实际使用的播放设备**（默认已经选中系统默认输出）。
3. 点左下角“开始配字幕”，或按 `Ctrl+Alt+S`。开始播放视频，透明字幕条会出现在屏幕下方；按 `Ctrl+Alt+P` 后拖动字幕条可调整位置。

> 电脑有多个输出设备时，选错设备会听不到声音、也就不会出字幕。本机默认输出是 `扬声器 (Misiom-Shooter)`，另有 `H25T7-3 (NVIDIA High Definition Audio)` 和 `Realtek(R) Audio`。打开“声音来源”的下拉框，选正在播放视频的那个即可。

## 功能

- **系统声回环采集**：基于 WASAPI loopback（PyAudioWPatch），按设备原生 48 kHz 采集后流式重采样到 16 kHz，耳机和外放都适用，无需虚拟声卡。
- **本地 AI 识别**：faster-whisper + Silero VAD。自动跳过音乐、静音和空白片段，只把有人声的片段送去识别。
- **实时字幕与断句**：说话过程中即时显示临时字幕（带省略号），句间停顿后给出最终字幕。默认最多 14 秒一段，避免长句失控。
- **倍速适配 1.25×–3×**：流式 WSOLA 将倍速音频还原到接近常速并保持音调，恢复句间停顿与分句，时间戳按倍速映射回播放时间。
- **上一句字幕**：悬浮窗可多显示一行上一句最终字幕，默认开启，可随时关闭；用于长对话连读，不影响鼠标穿透。
- **NVIDIA GPU 加速**：优先 CUDA `float16`，初始化失败自动回退 CPU `int8` / `float32`，并在状态栏说明。
- **简体中文**：识别语言可选自动、中文普通话、英语、日语、韩语、粤语；中文结果自动转换为简体。
- **悬浮字幕窗**：始终置顶、透明背景、鼠标穿透，不挡播放器操作；无新字幕约 7 秒后自动隐藏。字号、背景浓度、最大宽度实时可调，可切换输出屏幕。
- **字幕记录与导出**：左下角保存本次会话所有最终字幕，可清除或导出为 SRT 文件（UTF-8 BOM）。
- **本地优先**：音频和字幕都留在本机；只有首次下载模型时需要联网。模型目录 `models\faster-whisper-small` 已下载完成，离线可用。

## AI 引擎与模型

| 模型 | 体积 | 适合场景 |
| --- | --- | --- |
| 极速 · base | 约 140 MB | 快速对白、低配电脑 |
| 均衡 · small（默认，已安装） | 约 465 MB | 速度与准确度平衡，大多数视频 |
| 精准 · medium | 约 1.46 GB | 长句、口音，建议独显 |
| 旗舰 · large-v3-turbo | 约 1.55 GB | 多语言最强档，建议 RTX 显卡 |

未安装的模型可以在“AI 引擎”卡片里点“下载并加载”，或直接点开始配字幕，让程序自动下载后开始。下载支持断点续传，镜像按 `hf-mirror.com` → `huggingface.co` 顺序尝试，进度和速度显示在卡片里。

识别语言默认是“自动识别”。如果视频主要是中文，直接选“中文（普通话）”通常更快、更稳定；“粤语”会借助自动识别判断，再转成简体。

## 设置说明

| 设置 | 作用 |
| --- | --- |
| 人声灵敏度 1–10 | 越大越容易把轻声当成语音，环境嘈杂时调低。默认 5 |
| 播放倍速 | 1× 原速 / 1.25× / 1.5× / 1.75× / 2× / 2.5× / 3×，看倍速视频时选与播放器相同的倍速。默认 1× |
| GPU 加速 | 关闭后强制使用 CPU。切换时会重新加载模型 |
| 字幕字号 20–84 px | 悬浮字幕的字体大小，可实时滑动调整 |
| 背景浓度 25–95% | 字幕卡片背景的不透明度 |
| 最大宽度 35–98% | 字幕条最多占当前屏幕宽度的比例，超过自动换行 |
| 字幕显示屏幕 | 多显示器时选择悬浮窗落在哪块屏幕 |
| 显示上一句字幕 | 在正文上方多显示一行上一句最终字幕，默认开启；关闭后悬浮窗只显示当前句 |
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

- 切到 `medium` 或 `large-v3-turbo`，显卡可用时速度仍然足够。
- 中文视频尽量把识别语言固定为“中文（普通话）”。
- 背景音乐太响、多人抢话或口音很重时，识别质量会下降。这是语音模型本身的边界。

**倍速看剧时漏字，或一大段并成一条字幕**

- 在“声音来源”卡片把“播放倍速”选成和播放器相同的倍速（如 2×）。倍速越高，原声的句间停顿越短，不开启适配时 VAD 容易把多句并成一条；开启后 WSOLA 会把停顿和语速一起还原到接近常速，分句和识别都会更稳。
- 实测 2× 时 5 句并成 1 条，开启后恢复为 6 条字幕且完整识别；2× 真实回环端到端测试已通过。倍速适配只改变识别前的音频，不改变播放器速度、不改变音调，也不会上传音频。
- 如果切换了倍速，请先停止字幕再改倍速，然后重新开始；倍速在录音中会锁定，防止音频与设置错位。

**下载模型失败**

模型页镜像偶发超时。重新点“下载并加载”会从已下载的部分继续。公司网络或代理环境可以设置环境变量 `LIVESUB_HF_ENDPOINT` 指向可访问的镜像地址。手动下载时，把对应仓库的文件放进 `models\faster-whisper-<模型名>` 即可（例如 `small` 需要 `config.json`、`model.bin`、`tokenizer.json`、`vocabulary.txt`）。

**显卡明明可用，状态栏却提示已回退 CPU**

通常是 CUDA 运行库或 cuDNN 与显卡驱动不匹配，或显存被其他程序占满。程序会自动回退，不影响使用；日志 `logs\livesub.log` 里有原始报错。更新显卡驱动和 CUDA 运行库后重启 LiveSub 即可再次尝试。

**字幕条被播放器的全屏窗口盖住**

LiveSub 每 1.8 秒会重新置顶一次。个别游戏或独占全屏播放器会强制占据顶层；把播放器改为“无边框全屏”或“窗口化全屏”即可。悬浮窗在定位模式下会临时恢复鼠标响应，松手后又恢复穿透。

**换了一台电脑怎么安装**

最省事的方式是直接把打包好的独立分享文件夹 `dist\LiveSub`（或 `LiveSub-1.1.0-win64.zip`）发给对方，对方解压后双击 `LiveSub.exe` 即可，无需安装 Python。独立包说明见下一节。

如果希望用自己的 Python 环境运行源码版：

1. 安装 64 位 Python 3.10–3.12，安装时勾选 “Add python.exe to PATH”。
2. 双击 `setup.bat`，脚本会创建 `.venv` 并安装 `requirements.txt`。
3. 双击 `LiveSub.bat`。首次选择未安装的模型时，程序会自动下载。

## 分享给朋友（独立包）

`dist\LiveSub\` 是 PyInstaller 打出的免安装分享目录，`LiveSub-1.1.0-win64.zip` 是对应的压缩包。整个目录可以拷到没有安装 Python 的 Windows 10/11 x64 电脑上直接运行：

- `LiveSub.exe` + `_internal\`：程序与运行库；
- `models\faster-whisper-small\`：内置的 `small` 语音模型，首次打开即可离线识别；
- `使用说明.txt`：给收件人的简明操作说明。

当前成品：`dist\LiveSub\`（约 794 MB）与 `dist\LiveSub-1.1.0-win64.zip`（约 556 MB，SHA-256 见文末“版本与校验”）。打包版已验证可直接启动，并在无配置首次启动时自动以 CPU `int8` 加载内置 `small` 模型；独立包在 1.0.0 通过了真实回环识别的 6 句字幕端到端测试，1.1.0 新增的倍速适配与上一句字幕已通过真实主窗口 2× 端到端测试。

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

它会生成带 UTF-8 文件名标志的 `dist\LiveSub-1.1.0-win64.zip`。不要用 Windows 自带的 `tar.exe` 压缩这个目录，它会把中文文件名按本地代码页写入，解压后 `使用说明.txt` 会变成乱码文件名。

## 项目结构

```text
LiveSub\
├─ LiveSub.bat           无控制台启动
├─ LiveSub-debug.bat     控制台式启动（排错用）
├─ setup.bat             在新电脑创建 .venv 并安装依赖
├─ 使用说明.txt           随分享包一起发给别人的操作说明
├─ requirements.txt      运行依赖（版本已按本机验证锁定）
├─ livesub\
│  ├─ audio_capture.py   WASAPI 回环采集、流式重采样
│  ├─ vad.py             流式分段器（Silero 概率 + 能量兜底）
│  ├─ speech_vad.py      Silero VAD ONNX 流式推理
│  ├─ timescale.py       流式 WSOLA 倍速还原（1.25×–3×）
│  ├─ transcriber.py     模型下载/加载/转写/简体转换
│  ├─ engine.py          采集线程、识别线程与 Qt 信号桥
│  ├─ overlay.py         置顶、透明、穿透的字幕悬浮窗
│  ├─ widgets.py         自定义控件、字幕舞台与 SRT 导出
│  ├─ ui.py              主窗口与全部交互逻辑
│  └─ app.py / __main__.py  程序入口
├─ models\               本地模型（faster-whisper-small 已就绪）
├─ assets\               应用图标
├─ docs\                 运行截图与 SRT 示例
├─ tests\                31 项自动化测试
├─ test_audio\           自带中文测试语音
└─ tools\                截图、图标与端到端验证脚本
```

## 验证与开发

在本目录运行全部自动化测试（31 项，覆盖 VAD 分段、Silero 一致性、配置、倍速 WSOLA 长度/音高/分块一致性/缓冲上限、上一句字幕、转写文本清理、WASAPI 回环静音不挂起、悬浮窗穿透/拖动、SRT 导出）：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

查看版本：

```powershell
.\.venv\Scripts\python.exe -m livesub --version
```

`tools\probe_ui_e2e.py` 会启动真实主窗口，从独立的虚拟输出端点 `H25T7-3` 回放 `test_audio\long_dialogue.wav`，验证 6 句字幕识别、悬浮窗显示、停止后隐藏与 SRT 导出；加 `--wav test_audio\long_dialogue_2x.wav --speed 200 --screenshot docs\screenshot_live.png` 则验证 2× 倍速适配、上一句字幕与状态栏倍速标识。`tools\probe_desktop_speed.py` 对 1.5×/2×/3× 进行整段与 Silero VAD 流式两种方式的 CER 对比，并应打印 `SPEED_DESKTOP_OK`。它们要求本机存在相应播放端点与测试音频；普通使用时不需要运行。测试用的 `edge-tts`、`Pillow`、`vosk` 只在开发验证时使用，不是运行必需。

主要运行数据都在项目目录内：

- 配置：`data\config.json`
- 日志：`logs\livesub.log`
- 模型：`models\`
- 导出的字幕：由“导出 SRT”自行选择保存位置

## 版本与校验

- 桌面版 1.1.0：新增倍速 WSOLA 适配（1.25×–3×）、上一句字幕开关、Windows 窗口与状态栏倍速提示；单元测试 31 项通过；2× 真实回环主窗口端到端通过（6 条字幕、上一句字幕与 SRT 导出）。
- 桌面版独立包：`dist\LiveSub-1.1.0-win64.zip`，582,756,791 字节（约 555.8 MB），SHA-256 `14436AFEC147C30644A6C8221D209B40849289CFF7FC11C46C386710B2AAB8FF`。
- 手机版 1.0.0：`mobile\LiveSub-Android-1.0.0.apk`（SHA-256 `AB87921EFAC23799575FF452CDD6004BA26B7DD6C8A6AAFF844ED233E8DE517B`），详见 [`mobile/README.md`](mobile/README.md)。
