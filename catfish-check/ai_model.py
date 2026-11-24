#!/usr/bin/env python3
"""Run a local AI-image detector over a case's photos.

Usage: ai_model.py CASE_DIR

Writes results/ai_model.json. Needs torch + transformers (setup --with-ai).
The model is a weak signal: detectors miss new generators and sometimes flag
heavily filtered real photos. Treat a high score as a reason to look closer.
"""

import json
import os
import sys

DEFAULT_MODEL = "Organika/sdxl-detector"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}
AI_WORDS = ("artificial", "fake", "ai", "generated", "synthetic", "sd", "dalle", "midjourney")
REAL_WORDS = ("human", "real", "authentic", "natural", "photo")


def ai_probability(preds):
    """Map a classifier's labels onto P(AI). Returns None if labels are unrecognised."""
    for p in preds:
        label = p["label"].lower().replace("-", "_")
        if any(label == w or label.startswith(w + "_") or w in label.split("_") for w in AI_WORDS) \
                or "artificial" in label or "fake" in label:
            return float(p["score"])
    for p in preds:
        if any(w in p["label"].lower() for w in REAL_WORDS):
            return 1.0 - float(p["score"])
    return None


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    case_dir = os.path.abspath(sys.argv[1])
    img_dir = os.path.join(case_dir, "images")
    model_id = os.environ.get("CATFISH_AI_MODEL", DEFAULT_MODEL)

    from PIL import Image
    from transformers import pipeline

    clf = pipeline("image-classification", model=model_id, device=-1)
    results = {}
    for name in sorted(os.listdir(img_dir)):
        path = os.path.join(img_dir, name)
        if not os.path.isfile(path) or os.path.splitext(name)[1].lower() not in IMAGE_EXT:
            continue
        try:
            with Image.open(path) as im:
                preds = clf(im.convert("RGB"), top_k=5)
        except Exception as exc:  # unreadable image or model failure on one file
            results[name] = {"error": str(exc)}
            continue
        results[name] = {"ai_probability": ai_probability(preds),
                         "labels": [{"label": p["label"], "score": round(float(p["score"]), 4)} for p in preds]}
        print(f"{name}: {results[name]['ai_probability']}")

    out = {"model": model_id, "results": results}
    with open(os.path.join(case_dir, "results", "ai_model.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    main()
