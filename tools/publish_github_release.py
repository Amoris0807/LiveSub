"""Create the GitHub release and upload its assets (uses the local gh CLI token)."""

from __future__ import annotations

import argparse
import json
import mimetypes
import subprocess
import sys
import time
from pathlib import Path

import requests


REPO = "Amoris0807/LiveSub"
API = "https://api.github.com"
UPLOAD = "https://uploads.github.com"

RELEASE_BODY = """## LiveSub for Windows 1.2.0

### 新增
- **倍速自动检测（默认）**：从系统声音本身的音节节奏估计约 1.5×–3× 播放倍速，连续两次判断一致后自动用 WSOLA 还原语速；1.25× 保留手动选择。开始后约 7–8 秒生效，状态栏会显示检测结果。
- **KTV 两行字幕 + 更短切分**：VAD 静音阈值 448→288 ms，最长单句 14→7 秒；长句均衡拆成最多两行，短句显示“上一句 + 当前句”，不再出现十几秒长字幕。
- **专有名词热词**：AI 引擎卡片可填人名/品牌/缩写，最多 24 个、200 字，持久化保存，最终识别每窗偏置、下一句生效。
- **方言/语言预设**：新增“中文（中英混合）”“中文（方言口音增强）”，配合粤语、自动、英语、日语、韩语；强方言建议后续换大模型或 SenseVoice/FunASR 专门方案。
- **真实倍速实测更正**：早期 edge-tts 的“+200%”实际被钳制到约 2×，已改用正常 1× 语音 + WSOLA 物理压缩生成真正 3× 测试音频。Whisper small 流式结果：1.5× CER 1.0%→0.0%（6→8 句），2× 1.0%→0.0%（6→8 句），3× 10.9%→1.0%（2→6 句且恢复短句）。
- **开源调研**：持续记录了可借鉴项目与 hotwords/方言方案，见 [docs/open-source-notes.md](https://github.com/Amoris0807/LiveSub/blob/main/docs/open-source-notes.md)。

### 验证
- 单元测试 38 项通过（自动倍速检测、热词解析、VAD、KTV 两行字幕、WSOLA、配置迁移、回环、SRT 导出）。
- 真实主窗口 + WASAPI loopback + 2× 倍速测试音频端到端通过：自动检测 2× 后共 7 条短字幕，上一句字幕正确，停止回 idle。
- 打包版启动检查通过：窗口 v1.2.0、默认“自动检测”播放倍速、热词输入框、内置 small 模型以 CPU int8 加载就绪。

### 下载
- `LiveSub-1.2.0-win64.zip`：解压后双击 `LiveSub.exe`，无需安装 Python；内置 `small` 模型；CPU 识别版（不包含 CUDA）。
- SHA-256：`13103CF880E37D3240BC4FE3DDE511D5FAAD9E08C4B2CC0EDE5FA1573518F018`

Android 手机版 1.0.0 及 APK 见仓库 [`mobile/`](https://github.com/Amoris0807/LiveSub/tree/main/mobile)。
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="v1.2.0")
    parser.add_argument("--name", default="LiveSub for Windows 1.2.0 · 自动倍速与两行字幕")
    parser.add_argument("--asset", action="append", default=[])
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()

    token = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    session = requests.Session()
    session.headers.update(
        {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "LiveSub-release-uploader",
        }
    )

    release = None
    response = session.get(f"{API}/repos/{REPO}/releases/tags/{args.tag}", timeout=30)
    if response.status_code == 200:
        release = response.json()
    elif args.create:
        payload = {
            "tag_name": args.tag,
            "target_commitish": "main",
            "name": args.name,
            "body": RELEASE_BODY,
            "draft": False,
            "prerelease": False,
        }
        response = session.post(f"{API}/repos/{REPO}/releases", json=payload, timeout=60)
        print("create_release", response.status_code)
        if response.status_code >= 300:
            print(response.text[:1000])
            return 1
        release = response.json()
    if release is None:
        print("release_not_found")
        return 1
    print("release", release["id"], release["html_url"], "upload_url", release["upload_url"])
    existing = {asset["name"]: asset for asset in release.get("assets", [])}

    for raw_asset in args.asset:
        path = Path(raw_asset).resolve()
        name = path.name
        if name in existing:
            print("asset_exists", name, existing[name]["browser_download_url"])
            continue
        content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
        upload_url = f"{UPLOAD}/repos/{REPO}/releases/{release['id']}/assets"
        params = {"name": name}
        started = time.monotonic()
        with path.open("rb") as handle:
            headers = {
                "Content-Type": content_type,
                "Content-Length": str(path.stat().st_size),
                "Accept": "application/vnd.github+json",
            }
            print(f"uploading {name} ({path.stat().st_size / 1048576:.1f} MiB)…", flush=True)
            response = session.post(
                upload_url,
                params=params,
                data=handle,
                headers=headers,
                timeout=(30, 1800),
                allow_redirects=True,
            )
        elapsed = time.monotonic() - started
        print("upload", response.status_code, f"{elapsed:.1f}s", response.text[:400])
        if response.status_code >= 300:
            return 2
        asset = response.json()
        print("uploaded", asset["name"], asset["size"], asset["browser_download_url"], asset["state"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
