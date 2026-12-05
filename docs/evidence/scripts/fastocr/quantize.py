"""Quantize LightOnOCR-3-4B with llm-compressor, keeping the vision tower, its projector and lm_head in bf16.

Usage: python quantize.py fp8 <out dir>
       python quantize.py gptq-w4a16 <out dir> <train pdf dir> <train text dir> [samples]
fp8 is FP8_DYNAMIC (per-channel weights, per-token activations) and needs no data. gptq-w4a16 is GPTQ
calibrated on single-page train invoices, each fed as page image plus its OCR text as the answer.
"""
import random
import shutil
import sys
from pathlib import Path

import pymupdf
import torch
from huggingface_hub import snapshot_download
from PIL import Image
from torch.utils.data import DataLoader
from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration

from llmcompressor import oneshot
from llmcompressor.modifiers.gptq import GPTQModifier
from llmcompressor.modifiers.quantization import QuantizationModifier

MODEL = "lightonai/LightOnOCR-3-4B"
REVISION = "b71010f095dc3735de7ee6b9969bff8f8f50b39a"
IGNORE = ["re:.*lm_head", "re:.*visual.*"]
MAX_TOKENS = 8192


def render(pdf: Path) -> Image.Image:
    pixmap = pymupdf.open(pdf)[0].get_pixmap(dpi=300)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    image.thumbnail((2048, 2048))
    return image


def calibration_samples(processor, pdf_dir: Path, text_dir: Path, count: int) -> list[dict]:
    found = sorted(pdf_dir.glob("*.pdf"))
    print(f"debug {pdf_dir} {len(found)} pdfs; first {found[:1]} pages "
          f"{len(pymupdf.open(found[0])) if found else None}; text dir {text_dir} {len(list(text_dir.glob('*.txt')))}", flush=True)
    pdfs = sorted(p for p in pdf_dir.glob("*.pdf") if len(pymupdf.open(p)) == 1 and (text_dir / f"{p.stem}.txt").exists())
    random.Random(0).shuffle(pdfs)
    samples = []
    for pdf in pdfs:
        messages = [{"role": "user", "content": [{"type": "image"}]},
                    {"role": "assistant", "content": (text_dir / f"{pdf.stem}.txt").read_text()}]
        text = processor.apply_chat_template(messages, tokenize=False, enable_thinking=False)
        inputs = processor(text=[text], images=[render(pdf)], return_tensors="pt")
        if inputs["input_ids"].shape[1] > MAX_TOKENS:
            continue
        samples.append(dict(inputs))
        if len(samples) == count:
            break
    print(f"{len(samples)} calibration pages from {len(pdfs)} single-page train invoices", flush=True)
    return samples


def main():
    mode, out = sys.argv[1], Path(sys.argv[2])
    source = Path(snapshot_download(MODEL, revision=REVISION))
    model = Qwen3_5ForConditionalGeneration.from_pretrained(source, dtype=torch.bfloat16)
    processor = AutoProcessor.from_pretrained(source)
    if mode == "fp8":
        oneshot(model=model, recipe=QuantizationModifier(targets="Linear", scheme="FP8_DYNAMIC", ignore=IGNORE))
    elif mode == "gptq-w4a16":
        count = int(sys.argv[5]) if len(sys.argv) > 5 else 128
        samples = calibration_samples(processor, Path(sys.argv[3]), Path(sys.argv[4]), count)
        recipe = GPTQModifier(targets="Linear", scheme="W4A16", ignore=IGNORE)
        loader = DataLoader(samples, batch_size=1, collate_fn=lambda batch: batch[0])
        oneshot(model=model, processor=processor, dataset=loader, recipe=recipe,
                sequential_targets=["Qwen3_5DecoderLayer"])
    else:
        sys.exit(f"unknown mode {mode}")
    model.save_pretrained(out, save_compressed=True)
    # The base model's tokenizer, processor and chat template files, unchanged.
    for path in source.iterdir():
        if path.suffix != ".safetensors" and path.name not in ("config.json", "model.safetensors.index.json") \
                and path.is_file():
            shutil.copy(path, out / path.name)
    (out / "BASE.txt").write_text(f"{MODEL}@{REVISION}\n")


if __name__ == "__main__":
    main()
