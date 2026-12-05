"""Quantize LightOnOCR-3-4B with llm-compressor, calibrated on train invoice pages; the vision tower and lm_head stay bf16.

Usage: python quantize.py <scheme> <calib dir from calib_pages.py> <out dir> [--model DIR] [--samples N]
Schemes: int8 (SmoothQuant + GPTQ W8A8), fp8-static (FP8 W8A8, static per-tensor activation scales),
w8a16-gptq (GPTQ int8 weights, bf16 activations), w4a16-gptq (GPTQ, group 128, symmetric), w4a16-awq (AWQ, group 128, asymmetric).
Each sample is a page image plus its bf16 transcription as the answer, in the chat format vLLM serves.
"""
import argparse
import json
import shutil
from pathlib import Path

import torch
from huggingface_hub import snapshot_download
from PIL import Image
from torch.utils.data import DataLoader
from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration

from llmcompressor import oneshot
from llmcompressor.modifiers.gptq import GPTQModifier
from llmcompressor.modifiers.quantization import QuantizationModifier
from llmcompressor.modifiers.transform.awq import AWQModifier
from llmcompressor.modifiers.transform.smoothquant import SmoothQuantModifier

MODEL = "lightonai/LightOnOCR-3-4B"
REVISION = "b71010f095dc3735de7ee6b9969bff8f8f50b39a"
# in_proj_a/b feed the linear-attention gates: tiny (32 rows) and kept in bf16.
IGNORE = ["re:.*lm_head", "re:.*visual.*", "re:.*linear_attn\\.in_proj_[ab]$"]
MAX_TOKENS = 8192


def recipe(scheme: str) -> list:
    if scheme == "int8":
        return [SmoothQuantModifier(smoothing_strength=0.8),
                GPTQModifier(targets="Linear", scheme="W8A8", ignore=IGNORE)]
    if scheme == "fp8-static":
        return [QuantizationModifier(targets="Linear", scheme="FP8", ignore=IGNORE)]
    if scheme == "w8a16-gptq":
        return [GPTQModifier(targets="Linear", scheme="W8A16", ignore=IGNORE)]
    if scheme == "w4a16-gptq":
        return [GPTQModifier(targets="Linear", scheme="W4A16", ignore=IGNORE)]
    if scheme == "w4a16-awq":
        return [AWQModifier(duo_scaling="both"),
                QuantizationModifier(targets="Linear", scheme="W4A16_ASYM", ignore=IGNORE)]
    raise SystemExit(f"unknown scheme {scheme}")


def calibration_samples(processor, calib_dir: Path, count: int) -> list[dict]:
    records = [json.loads(line) for line in (calib_dir / "calib.jsonl").read_text().splitlines()]
    prompt = processor.apply_chat_template([{"role": "user", "content": [{"type": "image"}]}], tokenize=False,
                                           add_generation_prompt=True, enable_thinking=False)
    samples = []
    for record in records:
        if record["finish_reason"] != "stop":
            continue
        image = Image.open(calib_dir / record["image"]).convert("RGB")
        inputs = processor(text=[prompt + record["text"] + "<|im_end|>"], images=[image], return_tensors="pt")
        if inputs["input_ids"].shape[1] > MAX_TOKENS:
            continue
        samples.append(dict(inputs))
        if len(samples) == count:
            break
    print(f"{len(samples)} calibration samples from {len(records)} pages, "
          f"{sum(s['input_ids'].shape[1] for s in samples)} tokens", flush=True)
    if len(samples) < min(count, 100):
        raise SystemExit("too few calibration samples")
    return samples


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scheme")
    parser.add_argument("calib_dir", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--model", type=Path, help="a local model dir instead of the pinned base (for dry runs)")
    parser.add_argument("--samples", type=int, default=400)
    args = parser.parse_args()

    source = args.model or Path(snapshot_download(MODEL, revision=REVISION))
    model = Qwen3_5ForConditionalGeneration.from_pretrained(source, dtype=torch.bfloat16)
    processor = AutoProcessor.from_pretrained(source)
    samples = calibration_samples(processor, args.calib_dir, args.samples)
    loader = DataLoader(samples, batch_size=1, collate_fn=lambda batch: batch[0])
    oneshot(model=model, processor=processor, dataset=loader, recipe=recipe(args.scheme),
            sequential_targets=["Qwen3_5DecoderLayer"])
    model.save_pretrained(args.out_dir, save_compressed=True)
    # The base model's tokenizer, processor and chat template files, unchanged.
    for path in source.iterdir():
        if path.is_file() and path.suffix != ".safetensors" \
                and path.name not in ("config.json", "model.safetensors.index.json"):
            shutil.copy(path, args.out_dir / path.name)
    (args.out_dir / "BASE.txt").write_text(f"{MODEL}@{REVISION}\n{args.scheme}, {len(samples)} train pages\n")


if __name__ == "__main__":
    main()
