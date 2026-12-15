"""下载 Android 构建所需依赖（一次性开发脚本）。"""
from __future__ import annotations

import sys
import time
import zipfile
import shutil
import hashlib
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
LIBS = ROOT / "libs"
MODEL_DL = ROOT / "model_dl"
ASSETS = ROOT / "app" / "src" / "main" / "assets"

DOWNLOADS = {
    "vosk-android-0.3.47.aar": "https://repo1.maven.org/maven2/com/alphacephei/vosk-android/0.3.47/vosk-android-0.3.47.aar",
    "jna-5.13.0.aar": "https://repo1.maven.org/maven2/net/java/dev/jna/jna/5.13.0/jna-5.13.0.aar",
}
MODEL_NAME = "vosk-model-small-cn-0.22"
MODEL_SHA256 = "3AF8B0E7E0F835AE9D414CE5DF580237A3CFB08D586C9FBBB0F7FF29AD5B14BA"
# 官方 alphacephei.com 直连可能很慢；使用 GitHub 公开镜像与加速代理按 Range 分块抓取，
# 并用官方压缩包的 SHA-256 校验完整性。
MODEL_RAW = f"https://raw.githubusercontent.com/kercre123/vosk-models/main/{MODEL_NAME}.zip"
MODEL_URLS = [f"https://gh-proxy.com/{MODEL_RAW}", f"https://ghfast.top/{MODEL_RAW}", MODEL_RAW]


def download(url: str, target: Path, expected: int | None = None) -> None:
    if target.exists() and target.stat().st_size > 0 and (expected is None or target.stat().st_size == expected):
        print(f"skip {target.name} ({target.stat().st_size} bytes)")
        return
    part = target.with_suffix(target.suffix + ".part")
    started = time.time()
    with requests.get(url, stream=True, timeout=(20, 120)) as response:
        response.raise_for_status()
        total = int(response.headers.get("content-length") or 0)
        done = 0
        with open(part, "wb") as handle:
            for chunk in response.iter_content(1024 * 256):
                if not chunk:
                    continue
                handle.write(chunk)
                done += len(chunk)
                if total and done % (4 * 1024 * 1024) < 1024 * 256:
                    print(f"  {target.name}: {done / 1048576:.1f}/{total / 1048576:.1f} MB")
    part.replace(target)
    print(f"ok {target.name}: {target.stat().st_size} bytes in {time.time() - started:.1f}s")


def extract_aar(aar: Path, target_dir: Path) -> None:
    """Extract classes.jar and jni/<abi>/*.so for build_apk.py."""
    if (target_dir / "classes.jar").is_file():
        print(f"skip {target_dir.name} (already extracted)")
        return
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True)
    with zipfile.ZipFile(aar) as archive:
        archive.extractall(target_dir)
    print(f"extracted {aar.name} -> {target_dir.name}")


def download_ranged(urls: list[str], target: Path, total: int, chunk: int = 2 * 1024 * 1024) -> None:
    """本机网络对整文件 GET 会卡住，用 Range 分块抓取，并在多个镜像代理间回退。"""
    if target.exists() and target.stat().st_size == total:
        print(f"skip {target.name} ({total} bytes)")
        return
    part = target.with_suffix(target.suffix + ".part")
    started = time.time()
    with open(part, "wb") as handle:
        pos = 0
        while pos < total:
            end = min(total, pos + chunk) - 1
            last_error: Exception | None = None
            for attempt in range(1, 7):
                url = urls[(attempt - 1) % len(urls)]
                try:
                    response = requests.get(
                        url,
                        headers={"Range": f"bytes={pos}-{end}", "Accept-Encoding": "identity"},
                        timeout=(15, 60),
                    )
                    if response.status_code != 206:
                        raise RuntimeError(f"HTTP {response.status_code}")
                    data = response.content
                    if len(data) != end - pos + 1:
                        raise RuntimeError(f"short chunk {len(data)} != {end - pos + 1}")
                    handle.seek(pos)
                    handle.write(data)
                    pos += len(data)
                    if pos % (8 * 1024 * 1024) < chunk:
                        print(f"  {target.name}: {pos / 1048576:.1f}/{total / 1048576:.1f} MB", flush=True)
                    last_error = None
                    break
                except Exception as exc:  # noqa: BLE001
                    last_error = exc
                    time.sleep(2 * attempt)
            if last_error is not None:
                raise RuntimeError(f"下载 {target.name} 失败于 {pos}/{total}: {last_error}")
    if part.stat().st_size != total:
        raise RuntimeError(f"size mismatch: {part.stat().st_size} != {total}")
    part.replace(target)
    print(f"ok {target.name}: {target.stat().st_size} bytes in {time.time() - started:.1f}s", flush=True)


def main() -> int:
    LIBS.mkdir(parents=True, exist_ok=True)
    MODEL_DL.mkdir(parents=True, exist_ok=True)
    for name, url in DOWNLOADS.items():
        aar = LIBS / name
        download(url, aar)
        extract_aar(aar, LIBS / (name[:-4] + "-aar"))

    model_zip = MODEL_DL / f"{MODEL_NAME}.zip"
    download_ranged(MODEL_URLS, model_zip, total=43_898_754)
    if hashlib.sha256(model_zip.read_bytes()).hexdigest().upper() != MODEL_SHA256:
        raise RuntimeError("模型压缩包 SHA-256 不匹配，请删除 model_dl 下的文件后重试")
    dest_parent = ASSETS
    dest = dest_parent / "model-cn"
    if not (dest / "conf" / "model.conf").exists():
        print("extracting model zip ...")
        with zipfile.ZipFile(model_zip) as archive:
            names = archive.namelist()
            print("entries:", len(names), "first:", names[:3])
            archive.extractall(dest_parent)
        extracted = dest_parent / MODEL_NAME
        if extracted.exists() and extracted != dest:
            if dest.exists():
                import shutil
                shutil.rmtree(dest)
            extracted.rename(dest)
    total = sum(p.stat().st_size for p in dest.rglob("*") if p.is_file())
    count = sum(1 for p in dest.rglob("*") if p.is_file())
    print(f"model ready: {dest} files={count} bytes={total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
