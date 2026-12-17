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

RELEASE_BODY = """## LiveSub for Windows 1.4.0

### 新增
- **三套皮肤，一键切换并自动保存**：手账纸（默认，动漫手账纸 + 墨线硬阴影）、简洁模式（浅灰白底 + 蓝色控件，去掉网格与所有装饰）、夜读（深蓝灰底 + 琥珀色强调，夜间不刺眼）。顶部“皮肤”下拉框即时生效，主窗口和置顶悬浮字幕条同步换肤，并保存在 `data\\config.json` 的 `skin` 字段。
- **界面精简**：统一使用微软雅黑 UI 字体；移除胶带、波点、星芒、气泡尾巴、英文花体副标和多余说明文字；保留手绘风格及标题旁签名 **by：查力文**。
- **修复“调整字幕位置”按钮显示不全**：右侧“字幕悬浮窗”卡片改为紧凑布局，两个开关并排、字号/浓度/宽度三列滑杆并排；默认窗口 1280×880，“调整字幕位置”按钮完整显示，不再被滚动区裁切。
- **完整保留 1.3.0 能力**：网课特化模式（课堂提示词/课程主题/热词联动、Markdown 课堂笔记导出、时间轴连续）、自动/手动倍速检测与 streaming WSOLA、KTV 两行字幕、专有名词热词、中英混合与方言口音增强预设、粤语。

### 验证
- 单元测试 49 项通过（含三套皮肤的配置持久化、运行时切换与悬浮窗同步、按钮完整显示回归测试）。
- 真实主窗口 + WASAPI loopback + 2× 物理倍速音频 + 网课模式 + 自动倍速端到端通过：自动检测 2×、7 条字幕、时间戳连续、上一句字幕正确、课堂笔记导出成功。
- 打包版启动检查通过：窗口 v1.4.0、皮肤下拉框、网课模式开关、热词输入框，内置 small 模型以 CPU int8 加载就绪。
- 三套皮肤预览见 README 截图表格。

### 下载
- `LiveSub-1.4.0-win64.zip`：583,275,031 字节（约 556.3 MB）；解压后双击 `LiveSub.exe`，无需安装 Python；内置 `small` 模型；CPU 识别版（不包含 CUDA）。
- SHA-256：`CC9ED9DB9132D9EA34DBB474E5D76453A52A65AFC5459468B965BE4017833AB7`

Android 手机版 1.0.0 及 APK 见仓库 [`mobile/`](https://github.com/Amoris0807/LiveSub/tree/main/mobile)。
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="v1.4.0")
    parser.add_argument("--name", default="LiveSub for Windows 1.4.0 · 皮肤自定义与简洁模式")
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
