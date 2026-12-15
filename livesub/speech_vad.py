from __future__ import annotations

import os

import numpy as np


class SileroSpeechDetector:
    """Streaming wrapper around faster-whisper's bundled Silero v6 ONNX model.

    One call consumes exactly one 512-sample (32 ms) 16 kHz mono frame.  The
    recurrent state (h/c) and 64-sample context are kept between calls, so the
    probabilities match a batched Silero pass over the whole utterance.
    """

    def __init__(self) -> None:
        import onnxruntime as ort
        from faster_whisper.vad import get_assets_path

        path = os.path.join(get_assets_path(), "silero_vad_v6.onnx")
        if not os.path.exists(path):
            raise FileNotFoundError("Silero VAD 模型文件缺失")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        options.log_severity_level = 4
        self._session = ort.InferenceSession(
            path, providers=["CPUExecutionProvider"], sess_options=options
        )
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._context = np.zeros((1, 64), dtype=np.float32)

    def __call__(self, frame: np.ndarray) -> float:
        frame = np.asarray(frame, dtype=np.float32).reshape(-1)
        if frame.size == 0:
            return 0.0
        if frame.size != 512:
            padded = np.zeros(512, dtype=np.float32)
            padded[: min(512, frame.size)] = frame[:512]
            frame = padded
        inputs = np.concatenate(
            (self._context, frame.reshape(1, 512)), axis=1
        ).astype(np.float32, copy=False)
        outputs = self._session.run(
            None, {"input": inputs, "h": self._h, "c": self._c}
        )
        probs = np.asarray(outputs[0], dtype=np.float32).reshape(-1)
        self._h = outputs[1]
        self._c = outputs[2]
        self._context = frame[-64:].reshape(1, 64).copy()
        return float(probs[0]) if probs.size else 0.0
