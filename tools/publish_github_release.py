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

RELEASE_BODY = """## LiveSub for Windows 1.1.0

### 新增
- **倍速音频适配 1.25×–3×**：用流式 WSOLA 把倍速视频声音还原到接近 1× 语速并保持音调，再交给 VAD 与识别；时间戳映射回原播放时间。
  - Vosk 小模型对比：1.5× CER 4.0% → 2.0%，2× 39.6% → 0.0%，3× 39.6% → 4.0%。
  - 流式 Whisper 分句：2× / 3× 原本 5 句并成 1 条，开启后恢复为 6 / 8 条，适配后 CER 0%–1%。
- **悬浮窗“上一句字幕”**：参考开源项目 [LiveCaptions-Translator](https://github.com/SakiRinn/LiveCaptions-Translator) 的多句显示思路，独立实现可关闭的上一句字幕行。
- 新增开源调研笔记：[docs/open-source-notes.md](https://github.com/Amoris0807/LiveSub/blob/main/docs/open-source-notes.md)。

### 验证
- 单元测试 31 项通过（含 WSOLA 长度/音高/分块一致性/缓冲上限、上一句字幕、VAD、WASAPI 回环、SRT 导出）。
- 真实主窗口 + WASAPI loopback + 2× 倍速测试音频端到端通过（6 条字幕、上一句字幕、SRT 导出）。
- 打包版验证可启动，并在无配置首次启动时以 CPU int8 加载内置 small 模型。

### 下载
- `LiveSub-1.1.0-win64.zip`：解压后双击 `LiveSub.exe`，无需安装 Python；内置 `small` 模型；CPU 识别版（不包含 CUDA）。
- SHA-256：`14436AFEC147C30644A6C8221D209B40849289CFF7FC11C46C386710B2AAB8FF`

Android 手机版 1.0.0 及 APK 见仓库 [`mobile/`](https://github.com/Amoris0807/LiveSub/tree/main/mobile)。
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="v1.1.0")
    parser.add_argument("--name", default="LiveSub for Windows 1.1.0 · 倍速适配")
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
