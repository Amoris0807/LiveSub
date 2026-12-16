from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    key: str
    title: str
    repo: str
    size_mb: int
    blurb: str
    files: tuple[str, ...]
    bin_bytes: int


MODEL_SPECS: dict[str, ModelSpec] = {
    "base": ModelSpec(
        key="base",
        title="极速 · base",
        repo="Systran/faster-whisper-base",
        size_mb=140,
        blurb="占用最小，适合快速对白和低配电脑。",
        files=("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"),
        bin_bytes=145_217_532,
    ),
    "small": ModelSpec(
        key="small",
        title="均衡 · small",
        repo="Systran/faster-whisper-small",
        size_mb=465,
        blurb="速度与准确度的平衡，适合大多数视频。",
        files=("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"),
        bin_bytes=483_546_902,
    ),
    "medium": ModelSpec(
        key="medium",
        title="精准 · medium",
        repo="Systran/faster-whisper-medium",
        size_mb=1460,
        blurb="更稳的长句和口音，对显卡有一定要求。",
        files=("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"),
        bin_bytes=1_527_906_378,
    ),
    "large-v3-turbo": ModelSpec(
        key="large-v3-turbo",
        title="旗舰 · large-v3-turbo",
        repo="mobiuslabsgmbh/faster-whisper-large-v3-turbo",
        size_mb=1550,
        blurb="多语言最强档，适合 RTX 显卡。",
        files=(
            "config.json",
            "model.bin",
            "preprocessor_config.json",
            "tokenizer.json",
            "vocabulary.json",
        ),
        bin_bytes=1_617_884_929,
    ),
}

MODEL_ORDER = ("base", "small", "medium", "large-v3-turbo")

LANGUAGES: tuple[tuple[str, str], ...] = (
    ("auto", "自动识别"),
    ("zh", "中文（普通话）"),
    ("zh_mix", "中文（中英混合）"),
    ("zh_dialect", "中文（方言口音增强）"),
    ("en", "English"),
    ("ja", "日本語"),
    ("ko", "한국어"),
    ("yue", "粤语"),
)

LANGUAGE_LABELS = dict(LANGUAGES)

ZH_PROMPT = "以下是视频中的人物对话，请使用简体中文转写，并加上标点符号。"
MIXED_PROMPT = "以下是中英混合对话，保留英文单词与缩写，请转写为简体中文。"
DIALECT_PROMPT = "以下是带有方言口音的对话，请结合语境准确转写为简体中文。"
CANTONESE_PROMPT = "以下是粤语对话，请保留粤语口语用字转写。"
COURSE_PROMPT_ZH = (
    "这是一段网课或讲座录音，请准确保留老师讲解的术语、定义、公式读法、"
    "英文缩写与例子，并按讲解顺序用简体中文转写。"
)
COURSE_PROMPT_EN = (
    "This is a recorded online lecture. Transcribe accurately in order, "
    "preserving technical terms, definitions, formulas, abbreviations and examples."
)

LANGUAGE_PROMPTS = {
    "zh_mix": MIXED_PROMPT,
    "zh_dialect": DIALECT_PROMPT,
    "yue": CANTONESE_PROMPT,
}


def language_prompt(language: str) -> str | None:
    return LANGUAGE_PROMPTS.get(language)


def course_prompt(language: str, topic: str = "") -> str | None:
    """Extra transcription hint used by the lecture/course mode.

    The language-specific prompt is still supplied by ``language_prompt``;
    this text only adds lecture context and the optional course topic.
    """
    clean_topic = " ".join(str(topic or "").split())[:60]
    if language in ("auto", "zh", "zh_mix", "zh_dialect", "yue"):
        base = COURSE_PROMPT_ZH
        return base + (f"课程主题：{clean_topic}。" if clean_topic else "")
    if language == "en":
        base = COURSE_PROMPT_EN
        return base + (f" Lecture topic: {clean_topic}." if clean_topic else "")
    return None
