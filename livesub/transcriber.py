from __future__ import annotations

import gc
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote

import numpy as np

from .catalog import LANGUAGE_PROMPTS, MODEL_ORDER, MODEL_SPECS, course_prompt
from .config import MODELS_DIR

try:  # Traditional -> Simplified conversion for Chinese output.
    from opencc import OpenCC

    _T2S = OpenCC("t2s")
except Exception:  # pragma: no cover - optional dependency fallback
    _T2S = None

_DLL_HANDLES: list[object] = []
_CJK = r"\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff"
_CJK_SPACE_RE = re.compile(rf"(?<=[{_CJK}])\s+(?=[{_CJK}])")
_LONG_CHAR_RUN_RE = re.compile(r"(.)\1{7,}", re.DOTALL)
_PHRASE_LOOP_RE = re.compile(r"(.{2,8}?)\1{5,}")
_PUNCT_RUN_RE = re.compile(r"([,，.。!！?？;；:：、])\1+")


class TranscriberError(RuntimeError):
    pass


class DownloadCancelled(TranscriberError):
    pass


@dataclass
class ModelDownloadProgress:
    downloaded: int
    total: int
    filename: str
    speed_bps: float

    @property
    def fraction(self) -> float:
        if self.total <= 0:
            return 0.0
        return max(0.0, min(1.0, self.downloaded / self.total))


@dataclass
class TranscriptionResult:
    text: str
    language: str = ""
    language_probability: float = 0.0


DownloadCallback = Callable[[ModelDownloadProgress], None]
CancelEvent = Optional[threading.Event]


def model_dir(model_key: str) -> Path:
    spec = MODEL_SPECS[model_key]
    return MODELS_DIR / spec.repo.split("/")[-1]


def model_ready(model_key: str) -> bool:
    spec = MODEL_SPECS.get(model_key)
    if spec is None:
        return False
    folder = model_dir(model_key)
    for name in spec.files:
        target = folder / name
        if not target.is_file() or target.stat().st_size <= 0:
            return False
    bin_path = folder / "model.bin"
    try:
        return bin_path.stat().st_size == spec.bin_bytes
    except OSError:
        return False


def installed_models() -> list[str]:
    return [key for key in MODEL_ORDER if model_ready(key)]


def model_exists_on_disk(model_key: str) -> bool:
    folder = model_dir(model_key)
    return folder.is_dir() and any(folder.glob("model.bin*"))


def _endpoints() -> list[str]:
    override = os.environ.get("LIVESUB_HF_ENDPOINT", "").strip()
    if override:
        return [override.rstrip("/")]
    return ["https://hf-mirror.com", "https://huggingface.co"]


def _download_url(endpoint: str, repo: str, filename: str) -> str:
    return f"{endpoint}/{repo}/resolve/main/{quote(filename)}"


def _session():
    try:
        import requests
    except Exception as exc:  # pragma: no cover
        raise TranscriberError(f"缺少网络下载组件 requests：{exc}") from exc
    session = requests.Session()
    session.headers.update({"User-Agent": "LiveSub/1.0 (+local subtitle app)"})
    return session


def _download_one(
    url: str,
    part: Path,
    expected_size: Optional[int],
    on_bytes: Callable[[int], None],
    cancel: CancelEvent,
) -> int:
    """Download to *part*, resuming from its current size when possible."""
    import requests

    part.parent.mkdir(parents=True, exist_ok=True)
    existing = part.stat().st_size if part.exists() else 0
    if expected_size is not None and existing > expected_size:
        part.unlink(missing_ok=True)
        existing = 0

    headers = {"Range": f"bytes={existing}-"} if existing else {}
    try:
        response = _session().get(
            url, headers=headers, stream=True, timeout=(15, 60), allow_redirects=True
        )
    except requests.RequestException as exc:
        raise TranscriberError(f"连接下载源失败：{exc}") from exc

    with response:
        status = response.status_code
        if status == 416 and expected_size is not None and existing == expected_size:
            return existing
        if status not in (200, 206):
            hint = "该文件不存在" if status == 404 else f"HTTP {status}"
            raise TranscriberError(f"下载失败：{hint}")

        append = status == 206 and existing > 0
        if status == 200 and existing:
            # Server ignored Range: restart from zero.
            existing = 0
            append = False
        content_length = response.headers.get("Content-Length")
        try:
            http_size = int(content_length) if content_length else None
        except ValueError:
            http_size = None
        expected = expected_size or (existing + http_size if http_size else None)
        if expected_size is not None and existing > expected_size:
            existing = 0
            append = False

        mode = "ab" if append else "wb"
        offset = existing
        written = 0
        try:
            with open(part, mode) as handle:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if cancel is not None and cancel.is_set():
                        raise DownloadCancelled("下载已取消")
                    if not chunk:
                        continue
                    handle.write(chunk)
                    written += len(chunk)
                    on_bytes(written)
        except requests.RequestException as exc:
            raise TranscriberError(f"下载中断：{exc}") from exc

    final_size = offset + written
    if expected is not None and final_size != expected:
        raise TranscriberError(
            f"文件大小不匹配（得到 {final_size} 字节，应为 {expected} 字节）"
        )
    return final_size


def download_model(
    model_key: str,
    progress: Optional[DownloadCallback] = None,
    cancel: CancelEvent = None,
) -> Path:
    """Download one Whisper model from the configured mirror with resume support."""
    if model_key not in MODEL_SPECS:
        raise TranscriberError(f"未知的模型：{model_key}")
    spec = MODEL_SPECS[model_key]
    folder = model_dir(model_key)
    folder.mkdir(parents=True, exist_ok=True)
    endpoints = _endpoints()

    # The bin dominates the download; small support files are budgeted together.
    total_budget = spec.bin_bytes + 2_000_000
    completed_small = 0

    for filename in spec.files:
        target = folder / filename
        expected = spec.bin_bytes if filename == "model.bin" else None

        if target.is_file():
            size = target.stat().st_size
            if expected is None and size > 0:
                if filename != "model.bin":
                    completed_small += size
                continue
            if expected is not None and size == expected:
                continue

        part = target.with_suffix(target.suffix + ".part")
        if target.is_file():
            # Reuse an interrupted file as the resume seed.
            if expected is not None and (0 < target.stat().st_size < expected) and not part.exists():
                os.replace(target, part)
            else:
                target.unlink(missing_ok=True)

        file_completed = 0

        def on_bytes(written: int, _is_bin: bool = (filename == "model.bin")) -> None:
            nonlocal file_completed
            file_completed = written
            if progress is None:
                return
            if _is_bin:
                done = written + completed_small
            else:
                done = completed_small + written
            progress(
                ModelDownloadProgress(
                    downloaded=min(done, total_budget),
                    total=total_budget,
                    filename=filename,
                    speed_bps=0.0,
                )
            )

        last_error: Optional[Exception] = None
        for endpoint in endpoints:
            try:
                url = _download_url(endpoint, spec.repo, filename)
                final_size = _download_one(url, part, expected, on_bytes, cancel)
                if expected is not None and final_size != expected:
                    raise TranscriberError(
                        f"{filename} 校验失败：{final_size} != {expected}"
                    )
                if expected is None and final_size <= 0:
                    raise TranscriberError(f"{filename} 下载结果为空")
                os.replace(part, target)
                last_error = None
                break
            except DownloadCancelled:
                raise
            except Exception as exc:
                last_error = exc
                # Try the next mirror, keeping the .part for resume.
                continue

        if last_error is not None:
            raise TranscriberError(
                f"模型文件 {filename} 下载失败：{last_error}。可稍后重试，已下载部分会保留。"
            )

        if filename != "model.bin":
            completed_small += target.stat().st_size
        if progress is not None:
            done = spec.bin_bytes + completed_small if filename == "model.bin" else completed_small
            progress(
                ModelDownloadProgress(
                    downloaded=min(done, total_budget),
                    total=total_budget,
                    filename=filename,
                    speed_bps=0.0,
                )
            )

    if not model_ready(model_key):
        raise TranscriberError("模型文件校验未通过，请删除 models 目录后重新下载")
    if progress is not None:
        progress(
            ModelDownloadProgress(
                downloaded=total_budget,
                total=total_budget,
                filename="完成",
                speed_bps=0.0,
            )
        )
    return folder


def _prepare_cuda_dll_path() -> None:
    """Expose torch's bundled CUDA/cuDNN DLLs when torch is already installed."""
    try:
        import torch
    except Exception:
        return
    try:
        lib_dir = Path(torch.__file__).resolve().parent / "lib"
        if not lib_dir.is_dir():
            return
        if hasattr(os, "add_dll_directory"):
            try:
                _DLL_HANDLES.append(os.add_dll_directory(str(lib_dir)))
            except OSError:
                pass
        current = os.environ.get("PATH", "")
        if str(lib_dir).casefold() not in current.casefold():
            os.environ["PATH"] = f"{lib_dir}{os.pathsep}{current}"
    except Exception:
        pass


def cuda_device_count() -> int:
    try:
        import ctranslate2

        return int(ctranslate2.get_cuda_device_count())
    except Exception:
        return 0


def clean_text(raw: str) -> str:
    text = " ".join(part.strip() for part in raw.splitlines() if part.strip())
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = _CJK_SPACE_RE.sub("", text)
    text = _PUNCT_RUN_RE.sub(r"\1", text)
    return text.strip()


def looks_degenerate(text: str) -> bool:
    """Detect Whisper's repetition/hallucination loops on short or noisy clips."""
    compact = re.sub(r"\s+", "", text)
    if len(compact) > 200:
        return True
    if _LONG_CHAR_RUN_RE.search(compact):
        return True
    if _PHRASE_LOOP_RE.search(compact):
        return True
    return False


def to_simplified(text: str) -> str:
    if _T2S is None or not text:
        return text
    try:
        return _T2S.convert(text)
    except Exception:
        return text


def _plain(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", text, flags=re.UNICODE).casefold()


def strip_prompt_echo(text: str, prompt: Optional[str], hotwords: list[str]) -> str:
    """Drop results that only parrot our decoding prompt or hotword list."""
    plain_text = _plain(text)
    if not plain_text:
        return ""
    if prompt:
        plain_prompt = _plain(prompt)
        if plain_prompt and (
            plain_text == plain_prompt
            or plain_text.startswith(plain_prompt[:12])
        ):
            return ""
    if hotwords:
        hotword_text = _plain(" ".join(hotwords))
        if hotword_text and plain_text == hotword_text:
            return ""
    return text


class Transcriber:
    """Thread-safe wrapper around a lazily loaded faster-whisper model."""

    def __init__(
        self,
        model_key: str = "small",
        language: str = "auto",
        prefer_gpu: bool = True,
        hotwords: Optional[list[str]] = None,
        course_mode: bool = False,
        course_topic: str = "",
    ) -> None:
        self.model_key = model_key
        self.language = language
        self.prefer_gpu = prefer_gpu
        self.hotwords = list(hotwords or [])
        self.course_mode = bool(course_mode)
        self.course_topic = " ".join(str(course_topic or "").split())[:60]
        self.model = None
        self.device_label = ""
        self.fallback_note = ""
        self._lock = threading.Lock()

    def set_hotwords(self, terms: list[str]) -> None:
        self.hotwords = [term for term in terms if term]

    def set_course_mode(self, enabled: bool, topic: str = "") -> None:
        self.course_mode = bool(enabled)
        self.course_topic = " ".join(str(topic or "").split())[:60]

    def _prompt_for(self, choice: str) -> Optional[str]:
        parts: list[str] = []
        base = LANGUAGE_PROMPTS.get(choice)
        if base:
            parts.append(base)
        if self.course_mode:
            lecture = course_prompt(choice, self.course_topic)
            if lecture and lecture not in parts:
                parts.append(lecture)
        return " ".join(parts) if parts else None

    @property
    def loaded(self) -> bool:
        return self.model is not None

    def unload(self) -> None:
        with self._lock:
            self.model = None
        gc.collect()
        try:
            import ctranslate2

            if hasattr(ctranslate2, "release_cuda_memory"):
                ctranslate2.release_cuda_memory()  # type: ignore[attr-defined]
        except Exception:
            pass

    def _try_load(self, device: str, compute_type: str):
        from faster_whisper import WhisperModel

        candidate = WhisperModel(
            str(model_dir(self.model_key)),
            device=device,
            compute_type=compute_type,
            cpu_threads=max(2, min(8, (os.cpu_count() or 4) - 2)),
            num_workers=1,
            local_files_only=True,
        )
        # Decode a tiny silent clip to force CUDA kernels / CPU backends to
        # initialize; catches missing cuBLAS/cuDNN before the user goes live.
        probe = np.zeros(8000, dtype=np.float32)
        segments, _info = candidate.transcribe(
            probe,
            language="en",
            beam_size=1,
            vad_filter=False,
            without_timestamps=True,
            condition_on_previous_text=False,
        )
        list(segments)
        return candidate

    def load(self) -> None:
        if not model_ready(self.model_key):
            raise TranscriberError(
                f"模型「{MODEL_SPECS[self.model_key].title}」尚未下载完整"
            )

        self.unload()
        self.fallback_note = ""
        errors: list[str] = []

        if self.prefer_gpu and cuda_device_count() > 0:
            _prepare_cuda_dll_path()
            try:
                candidate = self._try_load("cuda", "float16")
                with self._lock:
                    self.model = candidate
                    self.device_label = "CUDA · float16"
                return
            except Exception as exc:
                errors.append(f"CUDA: {type(exc).__name__}: {exc}")
                gc.collect()

        for compute_type in ("int8", "float32"):
            try:
                candidate = self._try_load("cpu", compute_type)
                with self._lock:
                    self.model = candidate
                    self.device_label = f"CPU · {compute_type}"
                    self.fallback_note = "；".join(errors)
                return
            except Exception as exc:
                errors.append(f"CPU {compute_type}: {type(exc).__name__}: {exc}")
                gc.collect()

        detail = "；".join(errors[-2:]) if errors else "未知错误"
        raise TranscriberError(f"语音模型加载失败：{detail}")

    def _run(self, audio: np.ndarray, partial: bool) -> TranscriptionResult:
        model = self.model
        if model is None:
            raise TranscriberError("语音模型尚未就绪")
        choice = self.language
        # "zh_mix" and "zh_dialect" are presets on top of Whisper's Chinese
        # decoder: they keep language="zh" but add a short final-only prompt.
        effective_language = "zh" if choice in ("zh_mix", "zh_dialect") else choice
        prompt = self._prompt_for(choice)
        lang_code = None if effective_language == "auto" else effective_language
        kwargs: dict = dict(
            language=lang_code,
            task="transcribe",
            beam_size=1 if partial else 3,
            best_of=1 if partial else 5,
            patience=1.0,
            temperature=0.0 if partial else [0.0, 0.2, 0.4],
            compression_ratio_threshold=2.4,
            log_prob_threshold=-1.0,
            no_speech_threshold=0.6,
            condition_on_previous_text=False,
            without_timestamps=True,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 220, "speech_pad_ms": 120},
        )
        # A prompt containing Chinese text is echoed verbatim by Whisper on
        # very short/noisy clips (the decoding falls back to the prompt), so
        # language="zh" is used alone to request simplified Chinese output.
        attempts = [kwargs]
        if not partial:
            biased = dict(kwargs)
            if prompt:
                biased["initial_prompt"] = prompt
            if self.hotwords:
                biased["hotwords"] = ", ".join(self.hotwords)
            attempts = [biased]
            retry = dict(biased)
            retry.update(beam_size=5, best_of=5, temperature=[0.2, 0.4, 0.6])
            attempts.append(retry)
        text = ""
        info = None
        for attempt in attempts:
            segments, info = model.transcribe(audio, **attempt)
            chunks = [segment.text for segment in segments if segment.text]
            candidate = clean_text(" ".join(chunks))
            attempt_lang = getattr(info, "language", "") or (lang_code or "")
            if attempt_lang.startswith("zh") or choice in (
                "zh",
                "yue",
                "zh_mix",
                "zh_dialect",
            ):
                candidate = to_simplified(candidate)
            if not partial:
                candidate = strip_prompt_echo(candidate, prompt, self.hotwords)
            text = candidate
            if not looks_degenerate(candidate):
                break
            text = ""
        detected = getattr(info, "language", "") or (lang_code or "")
        probability = float(getattr(info, "language_probability", 0.0) or 0.0)
        return TranscriptionResult(text=text, language=detected, language_probability=probability)

    def transcribe(self, audio: np.ndarray, partial: bool = False) -> TranscriptionResult:
        audio = np.asarray(audio, dtype=np.float32).reshape(-1)
        if audio.size < 1600:
            return TranscriptionResult("")
        with self._lock:
            return self._run(audio, partial=partial)
