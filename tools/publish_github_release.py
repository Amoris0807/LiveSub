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

RELEASE_BODY = """## LiveSub for Windows 1.3.0

### 新增
- **网课特化模式**：窗口右上角“网课模式”开关；开启后自动使用自动倍速、显示上一句字幕、中文普通话，并显示“课程主题（可选）”。课堂提示词只加在最终识别上，提示模型保留术语、定义、公式读法与例子。左下角可一键“导出笔记”，生成含课程主题、热词、生成时间与 `[分:秒]` 课堂实录的 Markdown 文件。
- **自动换速时间轴连续**：修复自动切换倍速后分段器时间戳归零的问题；课堂笔记与字幕时间正常累加。
- **继续保留 1.2.0 特性**：默认自动检测 1.5×–3× 播放倍速、KTV 两行字幕（VAD 288 ms / 最长单句 7 秒）、专有名词热词（最多 24 个、200 字）、中英混合/方言口音增强/粤语语言预设、上一句字幕。
- **开源调研**：可借鉴项目、hotwords/方言方案与落地说明见 [docs/open-source-notes.md](https://github.com/Amoris0807/LiveSub/blob/main/docs/open-source-notes.md)。

### 验证
- 单元测试 44 项通过（含网课模式预设、课堂提示词合并、课堂笔记导出、时间轴偏移）。
- 真实主窗口 + WASAPI loopback + 2× 倍速测试音频 + 网课模式端到端通过：自动检测 2×，6–7 条短字幕，上一句字幕正确，课堂笔记导出成功，换速后时间戳从 00:00 连续递增至 00:10 之后。
- 打包版启动检查通过：窗口 v1.3.0、网课模式开关、自动倍速与热词输入框、内置 small 模型以 CPU int8 加载就绪。

### 下载
- `LiveSub-1.3.0-win64.zip`：解压后双击 `LiveSub.exe`，无需安装 Python；内置 `small` 模型；CPU 识别版（不包含 CUDA）。
- SHA-256：`C35B7498745792F0CC8F83600A9CA4027D632D63FF95DD6DED8E57ED5DBFDF67`

Android 手机版 1.0.0 及 APK 见仓库 [`mobile/`](https://github.com/Amoris0807/LiveSub/tree/main/mobile)。
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="v1.3.0")
    parser.add_argument("--name", default="LiveSub for Windows 1.3.0 · 网课特化模式")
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
