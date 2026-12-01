"""GPU validation gate for the pinned Wan model (run on the CUDA host).

Runs the demo preset (480p, 49 frames, 30 steps, guidance 5.0) with model CPU
offload OFF and ON, recording `torch.cuda.max_memory_allocated()` for each.
Passes when the offload-ON peak is at most --limit-gib (24 GiB by default)
and the offload-OFF peak is below OFFLOAD_AUTO_BELOW_GB. This checks the
24 GB minimum configuration and the default auto-offload threshold: auto
enables offload below 40 GB. Nothing is written to B2.

    python scripts/gpu_preflight.py [--model wan2.2-ti2v-5b] [--limit-gib 24]

Prints one Markdown table row for the README "GPU validation" table.
"""

import argparse
import json
import time
from datetime import UTC, datetime

from _bootstrap import out

from app.config.models import DEMO_PRESET, get_model
from app.repo.wan_pipeline import OFFLOAD_AUTO_BELOW_GB, WanGenerator
from app.types.generation import GenerationSpec

PROMPT = "A red fox trotting through fresh snow at dawn, cinematic"


def check_peaks(off_peak: float, on_peak: float, limit_gib: float) -> tuple[bool, bool]:
    """Return the minimum-GPU and auto-threshold check results, respectively."""
    return on_peak <= limit_gib, off_peak < OFFLOAD_AUTO_BELOW_GB


def _measure(model_id: str, offload: str) -> dict:
    import torch

    model = get_model(model_id)
    if model is None:
        raise SystemExit(f"unknown model {model_id!r}")
    preset = model.resolution(DEMO_PRESET["resolution"])
    spec = GenerationSpec(
        model_id=model.id,
        hf_repo=model.hf_repo,
        revision=model.revision,
        prompt=PROMPT,
        negative_prompt=None,
        seed=42,
        width=preset.width,
        height=preset.height,
        num_frames=DEMO_PRESET["num_frames"],
        num_inference_steps=DEMO_PRESET["num_inference_steps"],
        guidance_scale=DEMO_PRESET["guidance_scale"],
    )
    generator = WanGenerator(device_preference="cuda", cpu_offload=offload)
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    started = time.monotonic()
    video = generator.generate(spec, lambda step, total: None)
    seconds = time.monotonic() - started
    peak = torch.cuda.max_memory_allocated() / 1024**3
    generator.unload()
    return {
        "offload": offload,
        "peak_gib": round(peak, 2),
        "seconds": round(seconds, 1),
        "frames": len(video.frames),
        "torch": video.torch_version,
        "diffusers": video.diffusers_version,
        "gpu": torch.cuda.get_device_name(0),
        "revision": model.revision,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure peak VRAM of the demo preset.")
    parser.add_argument("--model", default="wan2.2-ti2v-5b")
    parser.add_argument("--limit-gib", type=float, default=24.0)
    args = parser.parse_args()

    import torch

    if not torch.cuda.is_available():
        out("gpu_preflight: no CUDA device visible; run this on the GPU host.")
        return 2

    runs = [_measure(args.model, "off"), _measure(args.model, "on")]
    out(json.dumps(runs, indent=2))

    first, second = runs
    preset = (
        f"{DEMO_PRESET['resolution']}, {DEMO_PRESET['num_frames']} frames, "
        f"{DEMO_PRESET['num_inference_steps']} steps"
    )
    out(
        f"| {datetime.now(UTC).date()} | {first['gpu']} | `{first['revision'][:12]}` | {preset} "
        f"| {first['peak_gib']} GiB offload off; {second['peak_gib']} GiB offload on "
        f"| {first['seconds']} s off; {second['seconds']} s on | | |"
    )
    minimum_ok, threshold_ok = check_peaks(
        first["peak_gib"], second["peak_gib"], args.limit_gib
    )
    out(
        f"{'PASS' if minimum_ok else 'FAIL'} (offload on): "
        f"{second['peak_gib']} GiB {'<=' if minimum_ok else '>'} {args.limit_gib} GiB"
    )
    out(
        f"{'PASS' if threshold_ok else 'FAIL'} (offload off, auto threshold): "
        f"{first['peak_gib']} GiB {'<' if threshold_ok else '>='} {OFFLOAD_AUTO_BELOW_GB} GB"
    )
    return 0 if minimum_ok and threshold_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
