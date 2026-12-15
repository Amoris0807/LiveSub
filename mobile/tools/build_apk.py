"""Build LiveSub for Android without Gradle.

Usage (from the LiveSubMobile folder, after tools\fetch_deps.py):
    python tools\build_apk.py

Requires the Android SDK (build-tools + platform 35) and a JDK 17+ on PATH.
Missing AARs are extracted automatically. The output APK is signed with a
local development key in keystore/livesub.jks.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "app" / "src" / "main"
BUILD = ROOT / "build"
GEN = BUILD / "gen"
CLASSES = BUILD / "classes"
DEX_DIR = BUILD / "dex"
DIST = ROOT / "dist"
KEYSTORE = ROOT / "keystore" / "livesub.jks"
KEY_ALIAS = "livesub"
KEY_PASS = "livesub123"
ABIS = ("arm64-v8a", "armeabi-v7a")
APP_VERSION = "1.0.0"
VERSION_CODE = "1"
MIN_SDK = "26"
TARGET_SDK = "34"


def sdk_root() -> Path:
    for candidate in (
        os.environ.get("ANDROID_HOME"),
        os.environ.get("ANDROID_SDK_ROOT"),
        r"G:\Android",
    ):
        if candidate and Path(candidate).is_dir():
            return Path(candidate)
    raise SystemExit("找不到 Android SDK，请设置 ANDROID_HOME")


def find_sdk_parts(sdk: Path) -> tuple[Path, Path]:
    platform = None
    for name in ("android-35", "android-36"):
        candidate = sdk / "platforms" / name / "android.jar"
        if candidate.is_file():
            platform = candidate
            break
    if platform is None:
        raise SystemExit("找不到 android-35/android-36 的 android.jar")

    build_tools = None
    for name in ("35.0.0", "36.0.0"):
        candidate = sdk / "build-tools" / name
        if (candidate / "aapt2.exe").is_file() and (candidate / "d8.bat").is_file():
            build_tools = candidate
            break
    if build_tools is None:
        raise SystemExit("找不到 build-tools 35.0.0/36.0.0")
    return platform, build_tools


def find_jdk_tool(name: str) -> str:
    found = shutil.which(name) or shutil.which(name + ".exe")
    if found:
        return found
    for home in (
        os.environ.get("JAVA_HOME"),
        r"C:\Program Files\Java\jdk-24",
        r"C:\Program Files\Java\jdk-21",
        r"C:\Program Files\Java\jdk-17",
    ):
        if home:
            candidate = Path(home) / "bin" / (name + ".exe")
            if candidate.is_file():
                return str(candidate)
    raise SystemExit(f"找不到 JDK 工具 {name}，请设置 JAVA_HOME 或加入 PATH")


def run(cmd: list[str], *, description: str, cwd: Path = ROOT) -> subprocess.CompletedProcess:
    print(f"\n== {description}")
    print("   " + " ".join(str(part) for part in cmd))
    completed = subprocess.run(cmd, cwd=str(cwd), text=True, encoding="utf-8", errors="replace")
    if completed.returncode != 0:
        raise SystemExit(f"步骤失败（退出码 {completed.returncode}）：{description}")
    return completed


def rel(path: Path) -> str:
    """Return a workspace-relative ASCII-safe path for tools that mishandle Unicode paths."""
    return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()


def make_jar(source_dir: Path, target: Path) -> None:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source_dir.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(source_dir).as_posix())


def ensure_aar_extracted(aar: Path, target_dir: Path) -> None:
    """Unpack classes.jar and jni/ from an AAR when the extracted folder is missing."""
    if (target_dir / "classes.jar").is_file():
        return
    if not aar.is_file():
        raise SystemExit(f"缺少 AAR：{aar}，请先运行 tools/fetch_deps.py")
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True)
    with zipfile.ZipFile(aar) as archive:
        archive.extractall(target_dir)
    print(f"已解包 {aar.name} -> {target_dir.name}")


def append_apk_entries(base_apk: Path, target_apk: Path, entries: list[tuple[Path, str]]) -> None:
    shutil.copyfile(base_apk, target_apk)
    with zipfile.ZipFile(target_apk, "a", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        existing = set(archive.namelist())
        for source, arcname in entries:
            if arcname in existing:
                raise SystemExit(f"APK 条目重复：{arcname}")
            archive.write(source, arcname)


def main() -> int:
    sdk = sdk_root()
    android_jar, build_tools = find_sdk_parts(sdk)
    aapt2 = str(build_tools / "aapt2.exe")
    zipalign = str(build_tools / "zipalign.exe")
    d8_bat = str(build_tools / "d8.bat")
    apksigner_bat = str(build_tools / "apksigner.bat")
    javac = find_jdk_tool("javac")
    keytool = find_jdk_tool("keytool")

    vosk_aar = ROOT / "libs" / "vosk-android-0.3.47-aar"
    jna_aar = ROOT / "libs" / "jna-5.13.0-aar"
    ensure_aar_extracted(ROOT / "libs" / "vosk-android-0.3.47.aar", vosk_aar)
    ensure_aar_extracted(ROOT / "libs" / "jna-5.13.0.aar", jna_aar)
    vosk_jar = vosk_aar / "classes.jar"
    jna_jar = jna_aar / "classes.jar"
    for path in (vosk_jar, jna_jar):
        if not path.is_file():
            raise SystemExit(f"缺少依赖 jar：{path}")

    if not (MAIN / "assets" / "model-cn" / "conf" / "model.conf").is_file():
        raise SystemExit("缺少离线中文模型，请先运行：python tools/fetch_deps.py")

    if BUILD.exists():
        shutil.rmtree(BUILD)
    for folder in (GEN, CLASSES, DEX_DIR, DIST, KEYSTORE.parent):
        folder.mkdir(parents=True, exist_ok=True)

    compiled_res = BUILD / "compiled_res.zip"
    run([aapt2, "compile", "--dir", "app/src/main/res", "-o", rel(compiled_res)],
        description="aapt2 编译资源")

    base_apk = BUILD / "base-unsigned.apk"
    run([
        aapt2, "link",
        "-o", rel(base_apk),
        "-I", str(android_jar),
        "--manifest", rel(MAIN / "AndroidManifest.xml"),
        "--java", rel(GEN),
        "-A", rel(MAIN / "assets"),
        "--min-sdk-version", MIN_SDK,
        "--target-sdk-version", TARGET_SDK,
        "--version-code", VERSION_CODE,
        "--version-name", APP_VERSION,
        "--auto-add-overlay",
        rel(compiled_res),
    ], description="aapt2 链接资源与清单")

    sources = sorted((MAIN / "java").rglob("*.java")) + sorted(GEN.rglob("*.java"))
    source_list = BUILD / "sources.txt"
    source_list.write_text(
        "\n".join(rel(path) for path in sources) + "\n",
        encoding="utf-8",
    )
    javac_ok = False
    last_error = None
    for release in ("8", "11"):
        cmd = [
            javac, "--release", release, "-encoding", "UTF-8", "-Xlint:none",
            "-cp", os.pathsep.join([str(android_jar), rel(vosk_jar), rel(jna_jar)]),
            "-d", rel(CLASSES), f"@{rel(source_list)}",
        ]
        try:
            run(cmd, description=f"javac 编译 Java 源码（--release {release}）")
            javac_ok = True
            break
        except SystemExit as error:
            last_error = error
            print(f"javac --release {release} 失败，尝试下一个版本")
    if not javac_ok:
        raise SystemExit(f"javac 编译失败：{last_error}")

    classes_jar = BUILD / "app-classes.jar"
    make_jar(CLASSES, classes_jar)
    run([
        "cmd", "/c", d8_bat,
        "--release", "--lib", str(android_jar), "--min-api", MIN_SDK,
        "--output", rel(DEX_DIR),
        rel(classes_jar), rel(vosk_jar), rel(jna_jar),
    ], description="d8 转换 dex")
    dex_files = sorted(DEX_DIR.glob("classes*.dex"))
    if not dex_files:
        raise SystemExit("d8 没有生成 classes.dex")

    native_entries: list[tuple[Path, str]] = []
    for abi in ABIS:
        for source, name in (
            (vosk_aar / "jni" / abi / "libvosk.so", "libvosk.so"),
            (jna_aar / "jni" / abi / "libjnidispatch.so", "libjnidispatch.so"),
        ):
            if not source.is_file():
                raise SystemExit(f"缺少原生库：{source}")
            native_entries.append((source, f"lib/{abi}/{name}"))

    entries = [(dex, dex.name) for dex in dex_files] + native_entries
    unsigned_apk = BUILD / "app-unsigned-unaligned.apk"
    append_apk_entries(base_apk, unsigned_apk, entries)
    print("\n== 打包内容")
    for source, arcname in entries:
        print(f"   {arcname}  {source.stat().st_size / 1024 / 1024:.2f} MB")

    aligned_apk = BUILD / "app-unsigned-aligned.apk"
    run([zipalign, "-f", "-p", "4", rel(unsigned_apk), rel(aligned_apk)],
        description="zipalign 对齐")

    if not KEYSTORE.is_file():
        run([
            keytool, "-genkeypair", "-v",
            "-keystore", rel(KEYSTORE),
            "-storepass", KEY_PASS, "-keypass", KEY_PASS,
            "-alias", KEY_ALIAS, "-keyalg", "RSA", "-keysize", "2048",
            "-validity", "10000",
            "-dname", "CN=LiveSub, OU=Mobile, O=LiveSub, L=Local, C=CN",
        ], description="生成本地签名密钥")

    out_apk = DIST / f"LiveSub-Android-{APP_VERSION}.apk"
    if out_apk.exists():
        out_apk.unlink()
    run([
        "cmd", "/c", apksigner_bat, "sign",
        "--ks", rel(KEYSTORE), "--ks-key-alias", KEY_ALIAS,
        "--ks-pass", f"pass:{KEY_PASS}", "--key-pass", f"pass:{KEY_PASS}",
        "--out", rel(out_apk), rel(aligned_apk),
    ], description="apksigner 签名 APK")

    run(["cmd", "/c", apksigner_bat, "verify", "--verbose", "--print-certs", rel(out_apk)],
        description="apksigner 校验签名")
    badging = run([aapt2, "dump", "badging", rel(out_apk)], description="检查 APK 清单与权限")
    digest = hashlib.sha256(out_apk.read_bytes()).hexdigest().upper()
    print("\n== 构建完成")
    print(f"   APK: {out_apk}")
    print(f"   大小: {out_apk.stat().st_size / 1024 / 1024:.1f} MB")
    print(f"   SHA256: {digest}")
    print(f"   包名/版本: {APP_VERSION} (code {VERSION_CODE}), minSdk {MIN_SDK}, targetSdk {TARGET_SDK}")
    print(f"   ABI: {', '.join(ABIS)}")
    if badging.returncode == 0:
        print("   badging 检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
