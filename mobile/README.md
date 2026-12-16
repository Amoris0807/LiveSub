# LiveSub 手机版 · Android

**给手机上正在播放的视频配实时中文字幕。** 离线识别、悬浮字幕、系统声音 / 麦克风双模式，并针对 **1.25×–3× 倍速播放** 做了专门的语速还原（WSOLA）适配。

> 桌面版见仓库根目录；本目录是 Android 手机版源码与构建工具。

## 为什么是它

- **完全离线**：内置 Vosk 中文小模型，声音和字幕都留在本机，不上传云端。
- **两种拾音方式**：Android 10+ 优先用系统回放捕获（MediaProjection + AudioPlaybackCapture）；遇到禁止内录的 App、DRM 音频或旧系统，可切到麦克风模式。
- **悬浮字幕**：透明置顶、不挡操作、不抢焦点；字幕卡片 7 秒无更新自动隐藏。
- **倍速适配（重点特性）**：播放器开 1.25× / 1.5× / 1.75× / 2× / 2.5× / 3× 时，在 App 首页选同样的倍速。识别前先用流式 WSOLA 把声音还原到接近 1× 语速（保持音调），再送进识别器，避免倍速导致的漏字、吞字和错字。
- **字幕记录**：最多保留 200 条，可一键复制或分享；清空由你决定。

## 倍速适配：实测结果

测试方法：用同一段 5 句中文对话（约 26 秒原速）合成 1.5× / 2× 语速音频，对比「直接送识别」与「先过 App 里的 `TimeStretchNormalizer` 再识别」。手机端实际使用的 Vosk 小模型结果如下（CER 越低越好）：

| 播放速度 | 音频时长（原速→还原） | Vosk CER（直送→倍速适配） | Whisper small CER（直送→倍速适配） |
|---|---|---|---|
| 1.5× | 17.4s → 26.0s | 4.0% → **2.0%** | 2.0% → 2.0% |
| 2.0× | 13.0s → 26.1s | 40.6% → **0.0%** | 1.0% → 2.0% |
| 3.0× | 见下方修正说明 | 待用物理 3× 音频重测 | 7.9% → **2.0%**（桌面 1.2.0） |

- 在 2× 下，Vosk 原本会大段错乱；倍速适配后降到 0%。
- **3× 数据修正**：早期测试用 edge-tts 的 `+200%` 生成“3×”音频，后来发现被服务端钳制在约 2×，因此早期 3× 的 Vosk/Whisper CER 不能当成真实 3× 证据，已作废。桌面 1.2.0 改用正常 1× 语音 + WSOLA 物理压缩生成真正 3× 音频重测（Whisper small）：直送整段 CER 7.9%，还原后 2.0%；流式识别从 2 条/10.9% 改善为 6 条/1.0%。手机端 `TimeStretchNormalizer` Java 算法与桌面版一致，但 Vosk 3× 识别数字尚待后续复测。
- 纯算法校验（`tools/TimeStretchCheck.java`）：1.0×–3.0× 输出样本数与输入×倍速完全一致；440Hz 测试音还原后仍为 440Hz（保持音调），RMS 稳定；奇数长度分块、静音、burst 边界全部通过。
- 说明：以上是合成语音 + 桌面复现测试，不代表所有口音、BGM、噪声环境；真机效果请以实际设备为准。倍速越高，识别耗时也越高；低端机在 3× 若出现延迟，可改用 2× 或 1.5×。

开启方式：在首页「倍速适配」卡片选择与播放器一致的倍速，再点「系统声音配字幕」或「麦克风配字幕」。开始后不能切换倍速；停止后可重新选择。

## 安装

APK（随仓库提供）：[`LiveSub-Android-1.0.0.apk`](LiveSub-Android-1.0.0.apk)（在 `mobile/` 目录下；本地重新构建输出到 `dist/LiveSub-Android-1.0.0.apk`）

- 大小：51,599,197 字节（约 49.2 MiB）
- SHA-256：`AB87921EFAC23799575FF452CDD6004BA26B7DD6C8A6AAFF844ED233E8DE517B`
- 系统：Android 8.0（API 26）及以上可安装；**系统声音配字幕需要 Android 10（API 29）及以上**。目标 API 34。
- 架构：arm64-v8a、armeabi-v7a。
- 签名：本地开发密钥（v2 + v3 已校验）。首次安装需允许“安装未知应用”；后续升级必须使用同一签名密钥。
- 模型：`vosk-model-small-cn-0.22` 离线中文小模型，压缩包 43,898,754 字节，SHA-256 `3AF8B0E7E0F835AE9D414CE5DF580237A3CFB08D586C9FBBB0F7FF29AD5B14BA`。

## 使用方法

1. 打开 **LiveSub 字幕**，在「倍速适配」选好播放器当前倍速（原速保持默认）。
2. 选择模式：
   - **系统声音配字幕**（推荐，Android 10+）：按提示授予“悬浮窗”和“录音”权限，确认系统录屏/音频捕获弹窗（选择共享整个屏幕，音频捕获由系统处理）。授权后切到视频 App 播放即可；需要停止时点通知栏的「停止字幕」或回到 App。
   - **麦克风配字幕**（备用）：权限流程更短，适合旧手机或禁止内录的 App。请用扬声器外放视频/音乐，麦克风会拾取声音；戴耳机时麦克风听不到视频声，请改用系统声音模式或摘下耳机。
3. 字幕出现：屏幕底部显示半透明悬浮字幕；开始阶段会有“正在聆听…”提示。悬浮窗不接收触摸，不会挡住视频控制。
4. 字幕记录：App 内「字幕记录」可查看、复制、分享和清空；历史保存在本机 SharedPreferences。
5. 通知栏常驻「正在配字幕」通知（带「停止字幕」按钮）；App 内点「停止配字幕」也会停止。

### 常见情况

- **系统模式没有字幕**：部分 App/DRM 内容禁止被捕获，或需要播放器开始播放后才有音频；先切到麦克风模式验证，确认模型与识别正常。
- **切到后台/锁屏后停止**：Android 可能回收后台；请保持通知存在，必要时关闭电池优化。系统录屏被系统状态栏取消时服务也会停止。
- **首次启动略慢**：首次会把 68MB 模型从 APK 释放到应用目录并加载 Vosk，通常几秒到十几秒。
- **悬浮窗权限**：首次使用会跳到系统“显示在其他应用上层”设置页，授权后返回即可。

## 权限说明

| 权限 | 用途 |
|---|---|
| `RECORD_AUDIO` | 系统音频回放捕获 / 麦克风拾音，以及前台服务类型 microphone |
| `FOREGROUND_SERVICE`、`FOREGROUND_SERVICE_MICROPHONE`、`FOREGROUND_SERVICE_MEDIA_PROJECTION` | 在后台持续识别并保持通知 |
| `POST_NOTIFICATIONS` | 显示常驻通知与「停止字幕」按钮（Android 13+） |
| `SYSTEM_ALERT_WINDOW` | 显示悬浮字幕窗 |

所有识别在本机完成，无网络上传；App 不上传语音或字幕。

## 与其他开源方案对比

调研时比较了三类方案：

| 方案 | 特点 | 本项目的取舍 |
|---|---|---|
| **Vosk**（`alphacep/vosk-android-demo` 等） | AAR 现成、流式、中文小模型约 42MB、离线成熟 | **选作 1.0 基线**：能满足实时悬浮字幕，资源占用可控 |
| **sherpa-onnx**（16.6k★） | 模型更新、准确率上限更高、支持流式 zipformer/VAD | 调研时 `android/SherpaOnnxAar` 仍是需自行 Gradle 构建的工程，未拿到即用 AAR；列为后续升级候选 |
| **whisper.cpp**（56k★） | 准确率高、生态大 | 非流式，手机端要分块/VAD 缓存，延迟和集成成本高，适合离线转写而非实时悬浮字幕 |

在 Vosk Android 示例基础上，本项目补齐了：系统回放 + 麦克风双模式、悬浮字幕与权限流程、离线模型随 APK 释放、字幕历史/复制/分享、前台服务通知停止，以及**倍速语音还原适配**（开源 demo 未内置）。

## 从源码构建

环境要求：

- Python 3.10+（仅标准库 + `requests`）
- JDK 17+（本项目用 JDK 24 构建；`javac`、`keytool` 可用）
- Android SDK：platform `android-35`、build-tools `35.0.0`（同时兼容 36）；设置 `ANDROID_HOME`（Windows 默认会找 `G:\Android`）
- 不需要 Gradle / AndroidX；Windows 下 `aapt2.exe` 等工具路径含中文时使用相对 ASCII 路径（`build_apk.py` 已处理）

```powershell
cd mobile
python -m pip install requests
python tools/fetch_deps.py      # 下载 2 个 AAR 并解包 + 下载/校验/解压中文小模型
python tools/build_apk.py       # 输出 dist/LiveSub-Android-1.0.0.apk 并签名、校验
```

说明：

- `fetch_deps.py` 从 Maven Central 下载 `vosk-android-0.3.47.aar` 与 `jna-5.13.0.aar`，从 `kercre123/vosk-models` 镜像按 Range 抓取官方 `vosk-model-small-cn-0.22.zip`，并校验 SHA-256；解包后的 AAR 在 `libs/*-aar/`，模型在 `app/src/main/assets/model-cn/`。
- `build_apk.py` 会自动解包缺失的 AAR；首次构建会在 `keystore/livesub.jks` 生成本地签名密钥（默认口令写在脚本里，仅供本地/分享使用）。
- 复现倍速实验（需要 edge-tts、faster-whisper、vosk；桌面版 `LiveSub/.venv` 已装）：
  `python tools/probe_speed_wsola.py`，脚本会调用 `tools/TimeStretchCheck.java` 并输出原始/适配后识别结果与 CER。

## 项目结构

```
mobile/
├── app/src/main/
│   ├── AndroidManifest.xml
│   ├── assets/model-cn/             # 由 fetch_deps.py 生成（不提交）
│   ├── java/com/livesub/mobile/
│   │   ├── MainActivity.java        # 主界面、权限流程、倍速选择
│   │   ├── SubtitleService.java     # 前台服务：回环/麦克风 → WSOLA → Vosk → 悬浮字幕
│   │   ├── TimeStretchNormalizer.java # 流式 WSOLA 倍速还原
│   │   ├── OverlayController.java   # 悬浮字幕窗
│   │   ├── TranscriptStore.java     # 历史与状态
│   │   └── TextClean.java           # Vosk JSON 提取与轻量整理
│   └── res/                         # 字符串、主题、图标
├── tools/
│   ├── fetch_deps.py                # 依赖/模型获取（带 SHA-256 校验）
│   ├── build_apk.py                 # aapt2 + javac + d8 + zipalign + apksigner
│   ├── TimeStretchCheck.java        # 纯 Java 算法边界与音高校验
│   └── probe_speed_wsola.py         # 倍速识别 CER 复现实验
├── dist/LiveSub-Android-1.0.0.apk   # 构建产物（不提交 git）
└── 使用说明.txt
```

## 已验证 / 未验证

已验证：

- `TimeStretchCheck`：1.0×–3.0× 输出长度、音调、RMS、分块/静音/边界全部通过。
- 倍速识别实验：上表 Vosk / Whisper CER 结果可复现。
- APK 构建与签名：v2/v3 校验通过；包名/版本/权限/中文应用名/两种 ABI 的 `libvosk.so` 与 `libjnidispatch.so`/14 个模型文件均经 `aapt2` 与 zip 清单检查；`classes.dex` 正常生成。
- 代码走查：Android 14 的 MediaProjection 授权顺序（先前台服务 → 再 `getMediaProjection`）、回调注册、停止时 `AudioRecord.stop()` 解锁阻塞读、静音期间服务停止等。

未验证（如实说明）：

- 构建环境没有 Android 真机，也没有安装模拟器/system image，因此 **APK 未在设备上实际安装运行**。悬浮字幕的实际系统兼容性、不同厂商的音频捕获策略、真机识别延迟与耗电需在手机上进一步测试。
- 不同 App（尤其 DRM/版权内容、私有音频通道）对系统回放捕获的支持不同，故保留麦克风模式作为兜底。

## 许可与致谢

- 本项目源码：MIT（见仓库根目录 `LICENSE`）。
- [Vosk](https://github.com/alphacep/vosk-api) / [vosk-android-demo](https://github.com/alphacep/vosk-android-demo)：离线语音识别（Apache-2.0）；模型 `vosk-model-small-cn-0.22` 源自 Vosk 官方发布，以其原始许可为准。
- [JNA](https://github.com/java-native-access/jna)：Vosk Android 的本地库绑定（Apache-2.0 / LGPL-2.1 双许可）。
- WSOLA、Android 悬浮字幕、系统回放捕获与倍速识别评测为本项目自行实现与整理。
