# LiveSub 开源调研与借鉴说明

调研时间：2026-12-15 / 2026-12-16。目标是在自研前先确认 GitHub 上是否已有可借鉴的现成方案，比较后只吸收适合本项目、能实际落地的设计，不直接复制不兼容许可证的代码。LiveSub 的桌面端与手机端源码均为独立实现，许可证为 MIT。

## 1. 检索方式

使用 GitHub Search API（按 star 排序），检索了以下方向的关键词：

- `live captions whisper desktop`
- `realtime speech recognition subtitles desktop`
- `system audio subtitle overlay windows`
- `wasapi loopback whisper captions`
- `playback speed speech recognition subtitles`
- `real time captions system audio`
- `live captions translator desktop`
- `system audio subtitle overlay`
- `windows live captions`
- `desktop speech to text overlay`
- `audio transcription overlay`
- `streaming asr desktop`

前两轮共获得 60+ 条结果（去重约 50 个仓库），并在第二轮检查了约 15 个候选仓库的 README。完整原始列表可由脚本重新生成；下面记录有参考价值的结果与取舍。

## 2. 候选项目对比

| 项目 | 星标 | 语言 / 许可 | 可借鉴点 | 是否落地 |
| --- | ---: | --- | --- | --- |
| [SakiRinn/LiveCaptions-Translator](https://github.com/SakiRinn/LiveCaptions-Translator) | 4252 | C# / Apache-2.0 | 基于 Windows 实时字幕的翻译与透明叠加、多句显示、字号/透明度、日志与历史导出 | 借鉴“悬浮窗同时显示多句”的思路，桌面 1.1.0 独立实现“上一句字幕”开关 |
| [niyongsheng/AudioScript](https://github.com/niyongsheng/AudioScript) | 527 | Rust + Tauri / MIT | 捕获应用/系统/麦克风/混合音频；托盘常驻、关闭不退出、单实例、开机启动；流式双语识别；悬浮窗行数/透明度/字号/彩色边框可调 | 对比了交互与捕获模型；本次未引入托盘/翻译，列为后续候选 |
| [abb128/LiveCaptions](https://github.com/abb128/LiveCaptions) | 1817 | C / GPL-3.0 | Linux 本地桌面/麦克风字幕；字体/大小/大小写可调；可选 token 级置信度渐隐 | 仅借鉴“字体可调”的交互思路，未复制 GPL 代码 |
| [emidium-science/realtime-captions-system-audio](https://github.com/emidium-science/realtime-captions-system-audio) | 47 | Python / MIT | WASAPI loopback + Whisper；partial/final 两阶段；Tk 悬浮窗；回环诊断、资源监控、实时写 txt；建议 tiny 预览 + small 定稿 | 与 LiveSub 现有 partial/final + Silero VAD 架构一致；“回环自检”列为后续候选 |
| [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | 16659 | C++/Python 等 / Apache-2.0 | 离线流式 ASR、TTS、VAD、说话人分离、翻译；Android 示例与 Zipformer 模型 | 手机端后续升级候选；本次手机版先以 Vosk 小模型稳定落地 |
| [alphacep/vosk-android-demo](https://github.com/alphacep/vosk-android-demo) | 1065 | Java / Apache-2.0 | Vosk Android 离线流式识别最小示例 | 手机版采用 Vosk 生态，自行实现采集、悬浮窗、权限与倍速适配 |
| [alphacep/vosk-android-service](https://github.com/alphacep/vosk-android-service) | 63 | Java / Apache-2.0 | 系统级 Vosk 识别服务 | 参考其服务化思路，未引入独立语言包下载服务 |
| [ggml-org/whisper.cpp](https://github.com/ggml-org/whisper.cpp) | 56130 | C/C++ / MIT | 多平台本地 Whisper 推理、Android 示例 | 非流式，手机端实时分句需额外 VAD/切块，集成成本高，未采用 |
| [chidiwilliams/buzz](https://github.com/chidiwilliams/buzz) | 23510 | Python / MIT | 桌面离线转写、模型选择与任务队列 | 面向文件转写，不是实时回环字幕，未采用 |
| [KoljaB/RealtimeSTT](https://github.com/KoljaB/RealtimeSTT) | 10285 | Python / Apache-2.0 | 低延迟 VAD/唤醒词/即时转写 | 其“先 VAD 再短句送 ASR”的思路与 LiveSub 的 Silero VAD + 分段器一致 |
| [ufal/whisper_streaming](https://github.com/ufal/whisper_streaming) | 3685 | Python / MIT | 长音频流式转写与缓冲策略 | 更适合离线长音频，LiveSub 用 Silero VAD 控制段长 |
| [thewh1teagle/vibe](https://github.com/thewh1teagle/vibe) | 8456 | Rust/Tauri / MIT | 跨平台本地转写桌面应用 | 以文件/录音转写为主，实时系统声悬浮字幕不是其核心，未采用 |
| [ratwithacompiler/OBS-captions-plugin](https://github.com/ratwithacompiler/OBS-captions-plugin) | 1357 | C++ / GPL-2.0 | OBS 实时字幕插件与浏览器源叠加 | 依赖 OBS 与云端字幕，与独立桌面应用路线不同，未采用 |

检索中还有很多 0–60 星的小型项目（如 `huanweide/live-subtitle`、`Twilight719/realtime-translate-subtitles`、`heiheiheibj/GlobalSubtitle`、`RexBearIU/bilingual-subtitle-app`、`lhdbot/live-subtitle-overlay`、`yanglong4/LiveSub-Offline`、`moonstarsky37/Sublume` 等），普遍验证了 WASAPI loopback + Whisper + 透明悬浮窗的可行性，但多缺少倍速适配、完整安装包与系统化权限/回退处理，没有形成可直接复用的完整成品。

## 3. 实际落地到 LiveSub 的改进

1. **上一句字幕（桌面 1.1.0）**：参考 LiveCaptions-Translator 的多句同显体验，悬浮窗增加一个较小的上一句字幕标签，并提供可关闭开关。该功能为独立 Java/Python/Qt 实现，没有引用其 C# 代码。
2. **倍速适配（手机版 1.0.0 → 桌面版 1.1.0）**：开源检索没有发现可直接复用的、专门解决“播放器倍速导致识别掉字”的现成方案，因此把手机版的流式 WSOLA 实现移植到桌面端 Python，并分别用整段 Whisper、Silero VAD 流式识别和 Vosk 中文小模型做了对比实测。
3. **手机端采集与悬浮窗**：Vosk 生态已验证离线流式方案可行；LiveSub 自行完成 MediaProjection/AudioPlaybackCapture、权限顺序、悬浮字幕、VAD/倍速适配与手动无 Gradle 打包流程。
4. **未采用**：托盘常驻/单实例、翻译、Token 置信度渐隐、OBS 插件与云端字幕 API。这些不是本次目标，且会显著增加依赖与平台差异。

## 4. 实测数据

测试音频：同样 5 句中文对话，edge-tts `zh-CN-XiaoxiaoNeural` 原速约 26 秒、1.5× 约 17.4 秒、2× 约 13.0 秒、3× 约 13.0 秒。

### 4.1 桌面端（Whisper small + Silero VAD 流式）

| 倍速 | 整段 CER 原声 → 适配 | 流式句数 原声 → 适配 | 适配后流式 CER | 适配后时长 |
| --- | --- | --- | --- | --- |
| 1.5× | 2.0% → 2.0% | 2 → 6 | 0.0% | 26.0 秒 |
| 2.0× | 1.0% → 2.0% | 1 → 6 | 1.0% | 26.1 秒 |
| 3.0× | 1.0% → 11.9% | 1 → 8 | 1.0% | 39.1 秒 |

### 4.2 手机端同款 Vosk 中文小模型（桌面 Python 移植版复现）

| 倍速 | 原声 CER | 倍速适配后 CER |
| --- | ---: | ---: |
| 1.5× | 4.0% | 2.0% |
| 2.0× | 39.6% | 0.0% |
| 3.0× | 39.6% | 4.0% |

### 4.3 真实回环主窗口端到端（桌面 1.1.0）

- 播放 `test_audio/long_dialogue_2x.wav`（播放器 2× 语速），在“播放倍速”选择 2×；
- H25T7-3 虚拟输出 + WASAPI loopback 采集，Silero VAD 分句，CUDA `small` 识别；
- 结果：6 条完整字幕，上一句字幕正确显示，`ADAPT 2×` 标识出现，停止后自动隐藏并成功导出 SRT；耗时约 13.5 秒处理 13 秒音频。

## 5. 边界与限制

- 倍速适配需要手动选择与播放器相同的倍速；如果不知道实际倍速，保持 1× 原样透传。
- 倍速适配使用实时 WSOLA，会增加少量 CPU（Python + NumPy 处理），3× 时输出样本数为输入 3 倍，VAD 与 ASR 工作量相应增加；端到端测试中 2× 处理仍能跟上，3× 建议在中高端 CPU 上使用。
- 手机版在没有真机/模拟器的环境完成构建、签名、清单/资源检查与桌面算法级验证，尚未进行真机运行测试；具体手机端限制见 `mobile/README.md`。
- 电脑版独立包不包含 CUDA 运行时，默认回退 CPU `int8`；需要 GPU 时请使用源码环境运行。
- 所有文字转录完全在本机完成，音频不上传。

## 6. 原始检索项目的链接清单

- https://github.com/SakiRinn/LiveCaptions-Translator
- https://github.com/niyongsheng/AudioScript
- https://github.com/abb128/LiveCaptions
- https://github.com/emidium-science/realtime-captions-system-audio
- https://github.com/k2-fsa/sherpa-onnx
- https://github.com/alphacep/vosk-android-demo
- https://github.com/alphacep/vosk-android-service
- https://github.com/ggml-org/whisper.cpp
- https://github.com/chidiwilliams/buzz
- https://github.com/KoljaB/RealtimeSTT
- https://github.com/ufal/whisper_streaming
- https://github.com/thewh1teagle/vibe
- https://github.com/ratwithacompiler/OBS-captions-plugin
