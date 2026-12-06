"""패션 이미지 모델의 라벨 텍스트 임베딩을 미리 계산해 `con/data/clip_labels.npz` 로 저장한다.

앱 실행 중에는 이미지 인코더만 쓰므로 텍스트 인코더·토크나이저가 필요 없다.
라벨(`con/vision_labels.py`)을 바꿨을 때만 개발 환경에서 한 번 실행한다.

    pip install tokenizers
    python scripts/build_clip_labels.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
import requests
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from con.vision import MODEL_DIR, REPO_URL  # noqa: E402
from con.vision_labels import (  # noqa: E402
    CATEGORY_LABELS, CATEGORY_PROMPT, COLOR_LABELS, COLOR_PROMPT, label_signature,
)

FILES = {"text_model_quantized.onnx": "onnx/text_model_quantized.onnx", "tokenizer.json": "tokenizer.json"}


def fetch(name: str) -> Path:
    path = MODEL_DIR / name
    if not path.exists():
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        print("download", name)
        with requests.get(f"{REPO_URL}/{FILES[name]}", stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(path, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
    return path


def main() -> None:
    tok = Tokenizer.from_file(str(fetch("tokenizer.json")))
    sess = ort.InferenceSession(str(fetch("text_model_quantized.onnx")), providers=["CPUExecutionProvider"])

    def encode(prompts: list[str]) -> np.ndarray:
        ids = np.zeros((len(prompts), 77), dtype=np.int64)
        for i, p in enumerate(prompts):
            e = tok.encode(p).ids[:77]
            ids[i, : len(e)] = e
        out = sess.run(None, {"input_ids": ids})[0]
        return out / np.linalg.norm(out, axis=1, keepdims=True)

    cat = encode([CATEGORY_PROMPT.format(noun=n) for _, n, _ in CATEGORY_LABELS])
    color = np.stack(
        [encode([COLOR_PROMPT.format(color=c, noun=n) for _, c in COLOR_LABELS]) for _, n, _ in CATEGORY_LABELS]
    )
    out = ROOT / "con" / "data" / "clip_labels.npz"
    np.savez_compressed(out, cat=cat.astype(np.float16), color=color.astype(np.float16), signature=np.array(label_signature()))
    print("saved", out, cat.shape, color.shape, f"{out.stat().st_size / 1e3:.0f} KB")


if __name__ == "__main__":
    main()
