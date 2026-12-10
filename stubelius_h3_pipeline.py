# Stubelius Ultimate H3 · Setup, Models and Finish nodes
"""Stubelius H3 pipeline nodes: Setup, Models and Finish.

Setup   decides HOW the video is generated (mode presets, seed count, optional overrides).
Output  decides what comes OUT: final resolution (Speed up to 2K, the other modes up to 4K; the
        mode decides how it gets there), final FPS, upscaler and the Quality polish. It feeds only Finish, never the Director, so changing it after a seed
        hunt re-runs only the finish.
Models  loads the H3 checkpoints, text encoder and VAEs, and applies the speedup LoRA, extra
        LoRAs and speed/memory patches. It returns a lazy bundle: a checkpoint is only loaded
        when the Director actually needs it (ref2va for Reference, fl2va for First/Last Frame
        and for Extend; FastH3 Omni for every chunk in its own mode; TurboH3 for every chunk in its own
        mode; in Pika H3 Flex mode a Reference video stays on ref2va), so no model switch is needed in the graph.
Finish  turns the Director's takes into the final video with the Output settings: picks the
        WINNER, runs the Quality polish, RIFE to the final FPS, and the upscale (RTX VSR,
        DLSS5 + Color Lock, Regenerate 2K, which renders the take again at 1440p in place of
        the polish, or RelayVSR 2x / 4x, which upscales the take as it is, before RIFE and also in
        place of the polish). WINNER is the only thing left to choose after a seed hunt; the
        Quality polish is memoised, so FPS/upscaler changes don't repeat it either.
Speed/memory patches and the DLSS5/VSR/GGUF loaders are called by class name at runtime and
are skipped (or reported clearly) when their pack isn't installed.
"""
import logging
import os
import re
import time
import types

import comfy.model_management
import comfy.samplers
import comfy.sd
import folder_paths
import torch

from .muse_minimax_director import _execute_comfy_node, _unpack_node_result
from .stubelius_compiler import compiler_paused
from .stubelius_regen import NAME as REGEN
from .stubelius_regen import LORAS as REGEN_LORAS, STRENGTH as REGEN_STRENGTH, STRENGTHS as REGEN_STRENGTHS
from .stubelius_relayvsr import DETAIL as RELAY_DETAIL, NAMES as RELAY
from .stubelius_rtx_framegen import DEFAULT as FRAME_DEFAULT, ENGINES as FRAME_ENGINES, NEW_DEFAULT as FRAME_NEW

log = logging.getLogger(__name__)

OMNI = "FastH3 Omni"        # the mode, named after its checkpoint ("Reference (Omni)" is the Director's input mode)
FLEX = "Pika H3 Flex"       # one LoRA per branch (ref2va, fl2va) on H3's own models
TURBOH3 = "TurboH3"         # the First/Last model distilled to 4 steps, a checkpoint of its own
MODES = ["Speed", "Hybrid", "Quality", "PDMD", OMNI, FLEX, TURBOH3]
# The Director input a mode renders (the rest render both): FastH3 Omni is the Reference model, TurboH3 the First/Last
# one. The Setup window shows only the modes that fit the Director's input (js/stubelius_director_shared.js MODE_INPUT).
MODE_INPUT = {OMNI: "ref", TURBOH3: "fl"}
# H3's own flow shift (ComfyUI's MiniMax H3 default): every mode starts on it, and picking a mode puts it back.
# Some speed-up LoRAs are trained on another one: LightX2V's 768p turbo LoRAs on 6 / 3 (their model card).
SHIFT_VIDEO, SHIFT_AUDIO = 12.0, 3.0
_SHIFT = dict(shift_video=SHIFT_VIDEO, shift_audio=SHIFT_AUDIO)
PRESETS = {
    "Speed":   dict(steps=8,  sampler="res_multistep", scheduler="simple", megapixels=0.4,  speedup_strength=1.0, **_SHIFT),
    "Hybrid":  dict(steps=10, sampler="euler",         scheduler="beta",   megapixels=0.5,  speedup_strength=0.75, **_SHIFT),
    "Quality": dict(steps=20, sampler="euler",         scheduler="beta",   megapixels=0.98, speedup_strength=0.0, **_SHIFT),
    # PDMD's 4-step student (Projected Distribution Matching Distillation, Apache-2.0): Euler on H3's own
    # 12/3 shift with the simple scheduler is its 4-step grid; H3 has no CFG anyway
    "PDMD":    dict(steps=4,  sampler="euler",         scheduler="simple", megapixels=0.98, speedup_strength=1.0, **_SHIFT),
    # FastH3 Omni (FastVideo, MiniMax-H3 community licence): the Reference model distilled to 8 steps, a checkpoint
    # of its own (no speedup LoRA). Its template's settings: Euler, simple, H3's 12 / 3, and VSA sparse attention
    OMNI:      dict(steps=8,  sampler="euler",         scheduler="simple", megapixels=0.98, speedup_strength=0.0, **_SHIFT),
    # Pika H3 Flex (Pika, MiniMax-H3 community licence): H3 tuned and distilled to 6 steps, as a LoRA per branch. Its
    # templates' settings: LCM on the 6 steps of FLEX_SIGMAS (the scheduler isn't used), H3's 12 / 3, strength 1
    FLEX:      dict(steps=6,  sampler="lcm",           scheduler="simple", megapixels=0.98, speedup_strength=1.0, **_SHIFT),
    # TurboH3 (thu-ml's TurboDiffusion, Kijai's int8 file): the whole First/Last model distilled to 4 steps
    # (DMD, trained on first-frame 768p clips), no LoRA. Its maker's settings: simple 4 on H3's 12 / 3, cfg 1. Our A/B
    # (11-15): the same ~81 s per step as the LoRAs at 15 s, clean, every word kept, both keyframes hit in First/Last
    TURBOH3:   dict(steps=4,  sampler="euler",         scheduler="simple", megapixels=0.98, speedup_strength=0.0, **_SHIFT),
}
# Comfy's Flex templates (ManualSigmas): Pika's knots 1000/750/500/250/100/40/0 on shift 12. Every chunk samples on these
FLEX_SIGMAS = [1.0, 0.972973, 0.923077, 0.8, 0.571429, 0.333333, 0.0]
PDMD_LORA_HELP = ("PDMD mode needs the PDMD 4-step LoRA: download lora_model_0.safetensors from "
                  "huggingface.co/pdmd2026/pdmd_4NFE_lora into models/loras (e.g. as pdmd_4nfe_lora.safetensors) "
                  "and pick it as pdmd_lora on the Models node.")
OMNI_HELP = ("FastH3 Omni mode needs its checkpoint: download fasth3_omniref_8step_pruned_int8_convrot.safetensors "
             "(22.2 GB) from huggingface.co/FastVideo/FastH3-Omni-Comfy into models/diffusion_models and pick it as "
             "omni_model on the Models node. It needs ComfyUI 0.42 or newer.")
OMNI_REF_ONLY = ("FastH3 Omni mode renders in Reference mode only: FastH3 Omni has no first or last frame. Switch the "
                 "Director to Reference, or pick another mode for First/Last Frame.")
FLEX_HELP = ("Pika H3 Flex mode needs its two LoRAs, one per branch: download pika_h3_flex_ref2va_v1_bf16.safetensors "
             "and pika_h3_flex_fl2va_v1_bf16.safetensors (1.96 GB each) from huggingface.co/Comfy-Org/MiniMax-H3 (the loras "
             "folder) into models/loras and pick them as flex_ref_lora and flex_fl_lora on the Models node.")
TURBOH3_HELP = ("TurboH3 mode needs its checkpoint: download minimax_h3_fl2va_turboh3_i2va_pruned_int8_convrot.safetensors "
                "(21 GB) from huggingface.co/Kijai/MiniMax-H3_comfy (the diffusion_models folder) into "
                "models/diffusion_models and pick it as turboh3_model on the Models node.")
TURBOH3_FL_ONLY = ("TurboH3 mode renders in First/Last Frame mode only: TurboH3 is the First/Last model distilled to 4 "
                   "steps and has no Reference model. Switch the Director to First/Last Frame, or pick another mode for "
                   "Reference.")
FLEX_SWAPPED = ("Pika H3 Flex mode: flex_ref_lora and flex_fl_lora are swapped. The two files have the same keys and "
                "different weights, so each has to go on its own branch: ref2va on flex_ref_lora, fl2va on flex_fl_lora.")
# The template's "required settings": the checkpoint is trained with VSA (video sparse attention, 10 % of the video
# cubes) and carries its own gating layers for it. Measured on an RTX 5090 (video 019's test): without it 5 s clips
# took ~1.3x longer and looked different; with it a 15 s clip rendered ~10 % faster than PDMD.
OMNI_VSA = dict(keep_percent=10.0, start_percent=0.0, end_percent=1.0, min_tokens=12288,
                sink_conditioning="exact_kv_and_rows")
# REGEN: the take rendered again at 1440p; RELAY: RelayVSR 2x / 4x (stubelius_relayvsr.py)
UPSCALERS = ["RTX VSR", "DLSS5 + Color Lock", REGEN, *RELAY]
DLSS5_FACTORS = {1.5: "1.5x (Quality)", 1.724: "1.724x (Balanced)", 2.0: "2x (Performance)",
                 3.0: "3x (Ultra Performance)"}
VSR_MAX_SCALE = 4.0     # RTX VSR per pass; more (Speed to 4K = 4.5x) runs in two passes
POLISH_ABOVE = 1.1      # Quality polishes when the chosen size is >10% above what it rendered
POLISH_SCALES = {"1.5x": 1.5, "2x": 2.0}    # how much bigger than the take the polish renders
SOURCE_FPS = 24.0
# Final resolution: the value is the exact short side in pixels (None = keep the render size).
# js/stubelius_h3_setup.js narrows the list to the sizes the Setup mode offers.
RESOLUTIONS = {
    "native (no upscale)": None,
    "720p": 720,
    "1080p": 1080,
    "2K (1440p)": 1440,
    "4K (2160p)": 2160,
}
SIZES_BY_MODE = {
    "Speed":   ["native (no upscale)", "720p", "1080p", "2K (1440p)"],             # ~480p render: 2K at most
    "Hybrid":  list(RESOLUTIONS),
    "Quality": ["native (no upscale)", "1080p", "2K (1440p)", "4K (2160p)"],       # native is ~768p already
    "PDMD":    ["native (no upscale)", "1080p", "2K (1440p)", "4K (2160p)"],       # the Quality size, no polish
    OMNI:      ["native (no upscale)", "1080p", "2K (1440p)", "4K (2160p)"],       # the same
    FLEX:      ["native (no upscale)", "1080p", "2K (1440p)", "4K (2160p)"],       # the same
    TURBOH3:   ["native (no upscale)", "1080p", "2K (1440p)", "4K (2160p)"],       # the same
}
# a size the mode doesn't offer -> the one it gets instead (switching mode, or an older workflow)
SIZE_FALLBACK = {"Speed": {"4K (2160p)": "2K (1440p)"}, "Quality": {"720p": "native (no upscale)"},
                 "PDMD": {"720p": "native (no upscale)"}, OMNI: {"720p": "native (no upscale)"},
                 FLEX: {"720p": "native (no upscale)"}, TURBOH3: {"720p": "native (no upscale)"}}


def _cls(name):
    from nodes import NODE_CLASS_MAPPINGS
    return NODE_CLASS_MAPPINGS.get(name)


def _run(name, **kwargs):
    cls = _cls(name)
    if cls is None:
        raise RuntimeError(f"[Stubelius] node '{name}' is not installed")
    return _unpack_node_result(_execute_comfy_node(cls, **kwargs))


def _patch(model, name, label, **kwargs):
    """Apply an optional model patch node; skip with a warning if its pack is missing."""
    if _cls(name) is None:
        log.warning("[StubeliusH3Models] %s skipped: node '%s' not installed", label, name)
        return model
    return _run(name, model=model, **kwargs)[0]


def _first_match(options, *needles):
    for needle in needles:
        for o in options:
            if needle in o.lower():
                return o
    return options[0] if options else ""


def _gguf(folder):
    try:
        return [f for f in folder_paths.get_filename_list(folder) if f.lower().endswith(".gguf")]
    except Exception:
        return []


# ---------------------------------------------------------------- Setup

class StubeliusH3Setup:
    """Choosing a mode fills steps/sampler/scheduler/megapixels/speedup strength with that mode's
    preset (js/stubelius_h3_setup.js reads PRESETS from the 'presets' option below); the widgets
    always hold the real values used, so any of them can be tweaked afterwards."""

    @classmethod
    def INPUT_TYPES(cls):
        h = PRESETS["Hybrid"]
        return {
            "required": {
                "mode": (MODES, {"default": "Hybrid", "presets": PRESETS, "tooltip":
                    "HOW the video is made; the Output node decides the size (Speed up to 2K, the other "
                    "modes up to 4K). Picking a mode fills the settings below with its preset. Speed: 0.4 MP, "
                    "8 steps, turbo 1.0. Hybrid: 0.5 MP, 10 steps, turbo 0.75. Quality: 0.98 MP, 20 steps, "
                    "no turbo, plus a polish when the Output size is above what it rendered. PDMD: the Quality "
                    "size in 4 steps with the PDMD LoRA (pdmd_lora on the Models node), no polish; the "
                    "upscaler takes it to the Output size. FastH3 Omni: the Quality size in 8 steps on FastH3 Omni "
                    "(omni_model on the Models node) with its sparse attention, Reference mode only, every "
                    "chunk on it, no polish. Pika H3 Flex: the Quality size in 6 steps with its two LoRAs "
                    "(flex_ref_lora and flex_fl_lora on the Models node), no polish; its steps, sampler, "
                    "strength and shift are fixed. TurboH3: the Quality size in 4 steps on TurboH3 (turboh3_model on "
                    "the Models node), First/Last Frame mode only, every chunk on it, no polish."}),
                "seeds": ("INT", {"default": 1, "min": 1, "max": 4, "tooltip":
                    "How many full videos (with sound) to render. Pick one with WINNER on the Finish node "
                    "(WINNER 0 = hold after the seeds)."}),
                "steps": ("INT", {"default": h["steps"], "min": 1, "max": 100}),
                "sampler": (list(comfy.samplers.KSampler.SAMPLERS), {"default": h["sampler"]}),
                "scheduler": (list(comfy.samplers.KSampler.SCHEDULERS), {"default": h["scheduler"]}),
                "megapixels": ("FLOAT", {"default": h["megapixels"], "min": 0.1, "max": 4.0, "step": 0.02,
                    "tooltip": "Render size before the Finish upscale."}),
                "speedup_lora_strength": ("FLOAT", {"default": h["speedup_strength"], "min": 0.0, "max": 2.0,
                    "step": 0.05, "tooltip": "Strength of the speedup LoRA chosen on the Models node. "
                                             "0 = off (Quality preset)."}),
            },
            "optional": {
                "shift_video": ("FLOAT", {"default": SHIFT_VIDEO, "min": 0.5, "max": 30.0, "step": 0.5, "tooltip":
                    "Where the sampler spends its steps on the picture: higher = more steps on the rough "
                    "shapes, lower = more on the fine detail. H3's own is 12. Use what a speed-up LoRA or "
                    "checkpoint was trained on: LightX2V's 768p turbo LoRAs want 6. Picking a mode sets 12."}),
                "shift_audio": ("FLOAT", {"default": SHIFT_AUDIO, "min": 0.5, "max": 30.0, "step": 0.5, "tooltip":
                    "The same for the sound. H3's own is 3, and the turbo LoRAs were trained on 3."}),
                "reference_pictures": (["render size", "large (up to 2048 px)"], {"default": "render size", "tooltip":
                    "How big H3 sees your reference pictures in Reference mode: character slots, the background and "
                    "saved references. 'render size' fits them to the video's own size. 'large' keeps them as big as "
                    "the picture is, up to a 2048 px short edge, for small details in wide or full-body pictures; "
                    "every step gets slower (about 16% at 1024 px)."}),
            },
        }

    RETURN_TYPES = ("H3_SETUP", "INT")
    RETURN_NAMES = ("setup", "mode")
    FUNCTION = "run"
    CATEGORY = "Stubelius"

    def run(self, mode, seeds, steps, sampler, scheduler, megapixels, speedup_lora_strength,
            shift_video=SHIFT_VIDEO, shift_audio=SHIFT_AUDIO, reference_pictures="render size"):
        if mode == FLEX:        # its sigma list goes with these settings: the window locks them, this covers the rest
            f = PRESETS[FLEX]
            steps, sampler, scheduler = f["steps"], f["sampler"], f["scheduler"]
            speedup_lora_strength, shift_video, shift_audio = f["speedup_strength"], f["shift_video"], f["shift_audio"]
        p = dict(mode=mode, steps=steps, sampler=sampler, scheduler=scheduler, megapixels=megapixels,
                 speedup_strength=speedup_lora_strength, seed_count=max(1, min(4, seeds)),
                 shift_video=float(shift_video), shift_audio=float(shift_audio),
                 ref_image_size="max" if str(reference_pictures).startswith("large") else "match")
        log.info("[StubeliusH3Setup] %s", p)
        return (p, MODES.index(mode) + 1)


# ---------------------------------------------------------------- Output

def _polish_methods():
    """Polish upscale methods as shown on the Output node -> the value the Refine code expects.
    The learned upscaler keeps its old name inside the pack, so saved Director/Refine workflows
    still load; the Output node shows it without the "gold" label."""
    from .muse_minimax_refine import MuseMinimaxRefine, MUSE_GOLD_LEARNED
    methods = MuseMinimaxRefine.INPUT_TYPES()["required"]["two_stage_upscale_method"][0]
    return {("learned model (2x)" if m == MUSE_GOLD_LEARNED else m): m for m in methods}


class StubeliusH3Output:
    """What comes out: chosen up front next to the Setup, used only by Finish. It never feeds the
    Director, so changing it after a seed hunt re-runs only the finish."""

    @classmethod
    def INPUT_TYPES(cls):
        methods = list(_polish_methods())
        return {
            "required": {
                "mode": ("INT", {"forceInput": True, "tooltip": "From the Setup node."}),
                "final_resolution": (list(RESOLUTIONS), {
                    "default": "1080p", "per_mode": SIZES_BY_MODE, "fallback": SIZE_FALLBACK, "tooltip":
                    "The sizes follow the Setup mode. Speed: native (≈480p) up to 2K, upscaled. Hybrid: native "
                    "(≈540p) up to 4K, upscaled. Quality: native (≈768p), or 1080p/2K/4K after its polish "
                    "(and the upscaler for what the polish doesn't reach). PDMD, FastH3 Omni, Pika H3 Flex and TurboH3: native "
                    "(≈768p) up to 4K, upscaled. "
                    "The short side lands exactly on the number (portrait too). 4K holds about 100 MB of RAM "
                    "per frame, so keep 4K clips short, especially at high frame rates."}),
                "final_fps": ("FLOAT", {"default": 24.0, "min": 24.0, "max": 120.0, "step": 1.0, "tooltip":
                    "24 = untouched. Above 24, any rate up to 120: RIFE draws the in-between frames; length and sync kept."}),
                "upscaler": (UPSCALERS, {"default": "RTX VSR", "tooltip":
                    "Used when the final resolution needs an upscale. DLSS5 adds far more detail; Color Lock "
                    "then restores the original colours. Needs ComfyUI-DLSS5-Enhancer. Regenerate 2K renders the "
                    "take again at 1440p in three steps with NVlabs' Open-H3-Regenerate-2K refiner LoRA (in "
                    "models/loras), in any mode and in place of the Quality polish; the sound stays the take's. "
                    "4K: RTX VSR from 1440p. RelayVSR 2x / 4x upscales the take as it is (its face, motion and "
                    "sound) in seconds, also in place of the Quality polish: one model step on every 15th frame, "
                    "a small decoder for the rest. Needs its model and decoder from huggingface.co/Comfy-Org/RelayVSR "
                    "and ComfyUI 0.45+. 2x (LightX2V's, tuned for H3) reaches 1080p and 2K from a 768p take; 4x "
                    "adds more detail and needs more VRAM (about 22 GB measured from 768p). Past its factor, RTX "
                    "VSR does the rest."}),
                "quality_polish_strength": ("FLOAT", {"default": 0.3, "min": 0.05, "max": 1.0, "step": 0.05,
                    "tooltip": "Quality mode at 1080p and up. 0.3 faithful, 0.45-0.55 cleaner but freer."}),
                "quality_polish_steps": ("INT", {"default": 12, "min": 1, "max": 100,
                    "tooltip": "Quality mode at 1080p and up."}),
                "quality_polish_method": (methods, {"default": methods[0], "tooltip":
                    "Quality mode only: how the polish enlarges the latent before re-sampling it. "
                    "learned model (2x) = the trained 2x upscaler; for a 1.5x polish zhangccccc's H3 "
                    "latent upscaler takes over and builds the 1.5x latent itself. learned model, any "
                    "scale = that upscaler at either scale. The others are plain interpolation."}),
            },
            # optional: a prompt or workflow saved without it still runs, with 1.5x
            "optional": {
                "quality_polish_scale": (list(POLISH_SCALES), {"default": "1.5x", "tooltip":
                    "Quality mode at 1080p and up: how much bigger than the take the polish renders. "
                    "1.5x (≈1152p from the Quality preset) covers 1080p and leaves 2K/4K to the "
                    "upscaler; about 3x faster per step than 2x, with room for longer chunks. It needs "
                    "zhangccccc's H3 latent upscaler (the Comfyui_Minimax_h3_latent_Upscaler nodes and "
                    "their model); without it the polish runs at 2x. 2x (≈1536p) for a take rendered "
                    "smaller, or to polish 2K itself; on a 32 GB card it fits chunks up to 8 s at the "
                    "Quality preset."}),
                "clip_in_output": ("BOOLEAN", {"default": True, "label_on": "clip + new part",
                                               "label_off": "new part only", "tooltip":
                    "First/Last Frame mode with a video clip in the First Frame box: put the clip itself "
                    "in front of the video that continues it, as one file (its frames are only resized), "
                    "or give the new part alone, to place after the clip in an editor."}),
                "de_stutter": (["auto", "on", "off"], {"default": "auto", "tooltip":
                    "Some takes judder: the picture holds still for a frame in a steady rhythm (move, move, "
                    "hold), most of all in Speed mode. De-stutter finds those held frames and RIFE draws them "
                    "again on the way to the next pose, so the motion runs evenly; every other frame, the "
                    "length and the sound stay as they were. auto = only takes that judder; on = every held "
                    "frame found; off = never. It applies to the seed previews and the Finish, and changing "
                    "it re-runs only those."}),
                "regen_strength": (list(REGEN_STRENGTHS), {"default": REGEN_STRENGTH, "tooltip":
                    "Regenerate 2K only: how far the take is rendered again. full = the refiner's own three "
                    "steps, the most new detail; gentle and light start lower and keep more of the take (its "
                    "motion, expressions and small props) for less new detail, in two steps."}),
                "regen_lora": (list(REGEN_LORAS), {"default": "auto", "tooltip":
                    "Regenerate 2K only: which refiner LoRA in models/loras. full = NVlabs' published one "
                    "(8.3 GB); small = a smaller extract of it (Kijai's rank 16, 155 MB); auto = the biggest one "
                    "found."}),
                "relayvsr_detail": ("FLOAT", {"default": RELAY_DETAIL, "min": 0.0, "max": 1.0, "step": 0.05,
                    "tooltip": "RelayVSR only: how much of the detail its decoder adds on top of a plain enlargement "
                    "is kept. 1 = all of it (ComfyUI's template). Lower keeps faces closer to the take for less new "
                    "detail: at 0.6 the talking faces of our test kept 0.98 same face instead of 0.97."}),
                # last: optional inputs are saved by position, so a new one goes after all the released ones
                "frame_generation": (FRAME_ENGINES, {"default": FRAME_NEW, "tooltip":
                    "What draws the in-between frames, for a frame rate above 24 and for de-stutter: RIFE 4.7 "
                    "(any GPU), or NVIDIA's RTX Frame Generation (the VFX SDK effect in nvidia-vfx, as RTX VSR; RTX "
                    "40 series and newer). MEDIUM for most shots, HIGH for fast movement, LOW the fastest. Where RTX "
                    "can't run, RIFE draws them."}),
            }
        }

    RETURN_TYPES = ("H3_OUTPUT",)
    RETURN_NAMES = ("output",)
    FUNCTION = "run"
    CATEGORY = "Stubelius"

    def run(self, mode, final_resolution, final_fps, upscaler, quality_polish_strength,
            quality_polish_steps, quality_polish_method, quality_polish_scale="1.5x", clip_in_output=True,
            de_stutter="auto", regen_strength=REGEN_STRENGTH, regen_lora="auto", relayvsr_detail=RELAY_DETAIL,
            frame_generation=FRAME_DEFAULT):
        mode = max(1, min(len(MODES), int(mode)))
        name = MODES[mode - 1]
        if final_resolution not in SIZES_BY_MODE[name]:
            size = SIZE_FALLBACK.get(name, {}).get(final_resolution, "1080p")
            log.warning("[StubeliusH3Output] %s doesn't offer %s; using %s", name, final_resolution, size)
            final_resolution = size
        o = dict(mode=mode, resolution=final_resolution, fps=float(final_fps), upscaler=upscaler,
                 polish_strength=quality_polish_strength, polish_steps=quality_polish_steps,
                 polish_method=_polish_methods().get(quality_polish_method, quality_polish_method),
                 polish_scale=POLISH_SCALES.get(quality_polish_scale, 1.5), clip_in_output=bool(clip_in_output),
                 de_stutter=de_stutter if de_stutter in ("auto", "on", "off") else "auto",
                 regen_strength=regen_strength if regen_strength in REGEN_STRENGTHS else REGEN_STRENGTH,
                 regen_lora=regen_lora if regen_lora in REGEN_LORAS else "auto",
                 relay_detail=max(0.0, min(1.0, float(relayvsr_detail))),
                 frame_gen=frame_generation if frame_generation in FRAME_ENGINES else FRAME_DEFAULT)
        log.info("[StubeliusH3Output] %s", o)
        return (o,)


# ---------------------------------------------------------------- Models

_BASE, _PATCHED, _AUX = {}, {}, {}

# Plato's Key: a smaller text encoder stands in for H3's Qwen3-VL-32B through a calibrated key
# (alisson-anjos/ComfyUI-H3-Text-Encoders, keys at huggingface.co/Alissonerdx/TE-PK-Minimax-H3). Their node does the
# projection; this pack only runs it on the encoder it loads. The keys live in models/clip_projections (their folder),
# which extra_model_paths.yaml can point elsewhere as "clip_projections".
PLATOS_KEY_NODE = "PlatosKeyPatchCLIP"
PLATOS_KEY_FOLDER = "clip_projections"
PLATOS_KEY_HELP = ("Plato's Key needs the ComfyUI-H3-Text-Encoders nodes (github.com/alisson-anjos/ComfyUI-H3-Text-Encoders) "
                   "and a key in models/clip_projections (huggingface.co/Alissonerdx/TE-PK-Minimax-H3), with the "
                   "text encoder the key was made for picked as the text encoder (for example qwen3.5_9b with "
                   "minimax_h3_32b_pk_lora_qwen3.5_9b)")
if PLATOS_KEY_FOLDER not in folder_paths.folder_names_and_paths:
    folder_paths.add_model_folder_path(PLATOS_KEY_FOLDER, os.path.join(folder_paths.models_dir, PLATOS_KEY_FOLDER))


def _platos_keys():
    try:
        return [f for f in folder_paths.get_filename_list(PLATOS_KEY_FOLDER) if f.lower().endswith(".safetensors")]
    except Exception:
        return []
_PREVIEW_ERRORS = set()     # a failed live preview is logged once per error, not on every chunk


class _Hidden(types.SimpleNamespace):
    """The hidden inputs ComfyUI's executor gives a node it runs (unique_id, dynprompt, prompt ...). For a node we
    call ourselves, the ones not set here read as None, as when the executor has none to give: KJNodes' preview
    reads dynprompt since 2026-10-14 and falls back to unique_id when it is None."""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return None


def _vsa(model):
    """FastH3 Omni's sparse attention, as its template's Model Sparse Attention node applies it (OMNI_VSA)."""
    try:
        from comfy_extras.nodes_sparse_attention import apply_block_sparse_attention, parse_block_list
    except ImportError as e:
        raise RuntimeError("[StubeliusH3Models] FastH3 Omni mode needs ComfyUI 0.42 or newer: this ComfyUI has no "
                           f"Model Sparse Attention (VSA) for FastH3 Omni ({e})") from e
    import inspect
    v = OMNI_VSA
    kw = dict(tau=1.3, topk_ratio=v["keep_percent"] / 100.0, vsa=True, start_percent=v["start_percent"],
              end_percent=v["end_percent"], min_tokens=v["min_tokens"], dense_blocks=parse_block_list(""),
              sink_conditioning=v["sink_conditioning"], extra_tokens=0, verbose=False)
    # ComfyUI 0.48 added Spark-Attn as a method next to VSA and made `spark_attn` a required argument (its own node
    # passes False for VSA); older ComfyUIs don't take it
    if "spark_attn" in inspect.signature(apply_block_sparse_attention).parameters:
        kw["spark_attn"] = False
    m = apply_block_sparse_attention(model, **kw)
    log.info("[StubeliusH3Models] FastH3 Omni: its sparse attention is on (VSA, %g %% kept)", v["keep_percent"])
    return m


class H3Models:
    """Lazy model bundle. model(kind) loads + patches on first use; results are cached per config."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.key = tuple(sorted(cfg.items()))

    @property
    def ref_only(self):
        """FastH3 Omni and Pika H3 Flex modes: a Reference video past one chunk continues in Reference (from the last
        frame and the sound of the chunk before, and its carried frames) instead of switching to the First/Last model.
        Omni has nothing else to render on. Flex keeps a voice clip that way (second chunk 0.89-0.91 against 0.66-0.72 on
        First/Last), and its First/Last input still renders on the First/Last model."""
        return bool(self.cfg.get("omni_model") or self.cfg.get("flex_ref_lora"))

    def _base(self, name):
        if name not in _BASE:
            log.info("[StubeliusH3Models] loading %s", name)
            if name.lower().endswith(".gguf"):
                if _cls("UnetLoaderGGUF") is None:
                    raise RuntimeError("[StubeliusH3Models] GGUF model selected but ComfyUI-GGUF is not installed")
                _BASE[name] = _run("UnetLoaderGGUF", unet_name=name)[0]
            else:
                _BASE[name] = _run("UNETLoader", unet_name=name, weight_dtype="default")[0]
        return _BASE[name]

    def model(self, kind):
        c = self.cfg
        omni, turbo = c.get("omni_model"), c.get("turboh3_model")
        if omni and kind != "ref":
            raise ValueError("[StubeliusH3Models] " + OMNI_REF_ONLY)
        if turbo and kind == "ref":
            raise ValueError("[StubeliusH3Models] " + TURBOH3_FL_ONLY)
        name = omni or turbo or (c["ref2va_model"] if kind == "ref" else c["fl2va_model"])
        key = (kind, self.key)
        if key in _PATCHED:
            return _PATCHED[key]
        from .stubelius_v2 import _resolve_lora, _lora_state_dict
        m = self._base(name)
        # Pika H3 Flex: the branches' files have the same keys and different weights, so each gets its own
        speedup = c.get("flex_ref_lora" if kind == "ref" else "flex_fl_lora") or c["speedup_lora"]
        loras = [(speedup, c["speedup_strength"])]
        loras += [(c[f"extra_lora_{i}"], c[f"extra_lora_{i}_strength"]) for i in GLOBAL_LORAS if f"extra_lora_{i}" in c]
        for lname, strength in loras:
            if lname and lname != "none" and strength != 0:
                path = _resolve_lora(lname)
                if path is None:
                    raise FileNotFoundError(f"[StubeliusH3Models] LoRA '{lname}' not found in models/loras")
                m, _ = comfy.sd.load_lora_for_models(m, None, _lora_state_dict(path), strength, 0)
        if c["attention"] != "off":
            m = _patch(m, "ModelAttentionBackend", "attention backend", attention=c["attention"])
        if omni:
            # these replace H3's attention or its blocks, which is where Omni's sparse attention sits
            for flag, label in (("sage_attention", "sage attention"), ("low_vram_attention", "low VRAM attention"),
                                ("chunk_feed_forward", "chunk feed-forward")):
                if c[flag]:
                    log.warning("[StubeliusH3Models] %s skipped in FastH3 Omni mode: the checkpoint runs on its "
                                "own sparse attention", label)
            m = _vsa(m)
        else:
            if c["sage_attention"]:
                m = _patch(m, "MiniMaxH3MemoryEfficientSageAttentionPatch", "sage attention")
            if c["low_vram_attention"]:
                m = _patch(m, "MiniMaxLowVRAMAttention", "low VRAM attention", head_chunks=4)
            if c["chunk_feed_forward"]:
                m = _patch(m, "MiniMaxChunkFeedForward", "chunk feed-forward", chunks=2, seq_threshold=4096)
        if c["spectrum"]:
            m = _patch(m, "SpectrumApplyMiniMaxH3", "Spectrum", enabled=True, blend_weight=0.5, degree=1,
                       ridge_lambda=0.1, window_size=2.0, flex_window=0.75, warmup_steps=1,
                       tail_actual_steps=1, max_history=8, debug=False)
        if c["h3_cache"]:
            m = _patch(m, "H3MiniMaxCache", "H3 cache", reuse_threshold=0.11, start_percent=0.05,
                       end_percent=0.8, max_steps=1, device="auto", verbose=False)
        _PATCHED[key] = m
        return m

    def preview(self, model, node_id):
        """Attach the live sampling preview (KJ Model Preview Override) for the node that samples.
        Cheap (clone + wrapper), so it's applied per run instead of being cached. The preview only
        shows the sampling: when KJNodes' node fails (a version this call doesn't fit), the render
        goes on without it."""
        tiny = self.cfg["live_preview"]
        cls = _cls("ModelPreviewOverrideKJ")
        if model is None or tiny == "off" or cls is None:
            return model
        saved = getattr(cls, "hidden", None)
        cls.hidden = _Hidden(unique_id=node_id)   # normally set by ComfyUI's executor
        try:
            return _unpack_node_result(cls.execute(model=model, max_resolution=0, jpeg_quality=80,
                                                   suppress_default_preview=True, preview_frames=124,
                                                   preview_fps=24, vae=None, tiny_vae=tiny))[0]
        except comfy.model_management.InterruptProcessingException:
            raise
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            if error not in _PREVIEW_ERRORS:
                _PREVIEW_ERRORS.add(error)
                log.warning("[StubeliusH3Models] live preview skipped, the render goes on without it: "
                            "KJNodes' Model Preview Override failed (%s)", error)
            return model
        finally:
            cls.hidden = saved

    def clip(self):
        name = self.cfg["text_encoder"]
        if ("clip", name) not in _AUX:
            loader = "CLIPLoaderGGUF" if name.lower().endswith(".gguf") else "CLIPLoader"
            _AUX[("clip", name)] = _run(loader, clip_name=name, type="minimax")[0]
        key = self.cfg.get("platos_key_file")
        if not key:
            return _AUX[("clip", name)]
        if ("clip", name, key) not in _AUX:
            if _cls(PLATOS_KEY_NODE) is None:
                raise RuntimeError("[StubeliusH3Models] " + PLATOS_KEY_HELP)
            path = folder_paths.get_full_path(PLATOS_KEY_FOLDER, key)
            if not path:
                raise RuntimeError(f"[StubeliusH3Models] Plato's Key '{key}' isn't in models/{PLATOS_KEY_FOLDER}")
            log.info("[StubeliusH3Models] Plato's Key: %s stands in for H3's text encoder through %s", name, key)
            _AUX[("clip", name, key)] = _run(PLATOS_KEY_NODE, clip=_AUX[("clip", name)], key_file=key,
                                             key_path_override=path, strength=1.0, apply_to_pooled=False,
                                             inject_token0_sink=True)[0]
        return _AUX[("clip", name, key)]

    def _vae(self, name):
        if ("vae", name) not in _AUX:
            _AUX[("vae", name)] = _run("VAELoader", vae_name=name)[0]
        return _AUX[("vae", name)]

    def vae(self):
        return self._vae(self.cfg["video_vae"])

    def audio_vae(self):
        return self._vae(self.cfg["audio_vae"])


def _prune(cfg):
    """Drop cached models this config no longer references, so RAM follows the current setup."""
    # FastH3 Omni and TurboH3 modes render every chunk on their own checkpoint: the two others (~21 GB each) can go
    own = cfg.get("omni_model") or cfg.get("turboh3_model")
    names = {own} if own else {cfg["ref2va_model"], cfg["fl2va_model"]}
    for k in [k for k in _BASE if k not in names]:
        _BASE.pop(k)
    key = tuple(sorted(cfg.items()))
    for k in [k for k in _PATCHED if k[1] != key]:
        _PATCHED.pop(k)
    aux = {("clip", cfg["text_encoder"]), ("vae", cfg["video_vae"]), ("vae", cfg["audio_vae"])}
    if cfg.get("platos_key_file"):
        aux.add(("clip", cfg["text_encoder"], cfg["platos_key_file"]))
    for k in [k for k in _AUX if k not in aux]:
        _AUX.pop(k)


# Global LoRAs 3 and 4 (0.16.2) are in a bundle's settings only when one is set: a kept take is found by a hash of
# every setting, and a slot that wasn't there before mustn't change it.
EXTRA_ONLY_IN_USE = (3, 4)
GLOBAL_LORAS = (1, 2, 3, 4)


class StubeliusH3Models:
    @classmethod
    def INPUT_TYPES(cls):
        unets = folder_paths.get_filename_list("diffusion_models") + _gguf("unet_gguf")
        tes = folder_paths.get_filename_list("text_encoders") + _gguf("clip_gguf")
        vaes = folder_paths.get_filename_list("vae")
        loras = ["none"] + folder_paths.get_filename_list("loras")
        tiny = ["off"] + [v for v in folder_paths.get_filename_list("vae_approx")
                          if os.path.basename(v).lower().startswith("tae")]
        attention = ["off", "pytorch attention", "comfy kitchen attention"]
        return {
            "required": {
                "setup": ("H3_SETUP",),
                "ref2va_model": (unets, {"default": _first_match(unets, "ref2va_pruned_int8", "ref2va"),
                    "tooltip": "Reference (Omni) checkpoint. safetensors or GGUF."}),
                "fl2va_model": (unets, {"default": _first_match(unets, "fl2va_pruned_int8", "fl2va"),
                    "tooltip": "First/Last-Frame checkpoint, also used to Extend past one chunk. "
                               "Only loaded when needed."}),
                "text_encoder": (tes, {"default": _first_match(tes, "qwen3vl_32b_h3", "qwen3vl_32b_minimax", "minimax")}),
                "video_vae": (vaes, {"default": _first_match(vaes, "h3_video_vae")}),
                "audio_vae": (vaes, {"default": _first_match(vaes, "h3_audio_vae")}),
                "speedup_lora": (loras, {"default": _first_match(loras, "lightx2v_turbo_8step", "turbo"),
                    "tooltip": "Turbo/distill LoRA. Strength comes from the Setup mode (1.0 / 0.75 / 0.0)."}),
                "extra_lora_1": (loras, {"default": "none", "tooltip": "Applies to every chunk. "
                                          "Chunk-specific LoRAs go in the Director's chunk boxes."}),
                "extra_lora_1_strength": ("FLOAT", {"default": 1.0, "min": -9.0, "max": 9.0, "step": 0.05,
                                                    "tooltip": "Slider LoRAs run to ±9."}),
                "extra_lora_2": (loras, {"default": "none"}),
                "extra_lora_2_strength": ("FLOAT", {"default": 1.0, "min": -9.0, "max": 9.0, "step": 0.05}),
                "attention": (attention, {"default": "comfy kitchen attention"}),
                "sage_attention": ("BOOLEAN", {"default": False}),
                "low_vram_attention": ("BOOLEAN", {"default": False, "tooltip": "Attention in head chunks (saves VRAM)."}),
                "chunk_feed_forward": ("BOOLEAN", {"default": False, "tooltip": "Feed-forward in chunks (saves VRAM)."}),
                "spectrum": ("BOOLEAN", {"default": False, "tooltip": "Spectrum step forecasting (faster, may soften)."}),
                "h3_cache": ("BOOLEAN", {"default": False, "tooltip": "PlagueKind H3 step cache (faster, may soften)."}),
                "live_preview": (tiny, {"default": _first_match(tiny, "taeh3_h3", "taeh3"),
                    "tooltip": "Tiny VAE (models/vae_approx) for the live preview on the Director while it "
                               "samples. off = ComfyUI's default preview."}),
            },
            "optional": {
                "pdmd_lora": (loras, {"default": _first_match(loras, "pdmd_4nfe", "pdmd"), "tooltip":
                    "Used instead of speedup_lora when the Setup mode is PDMD: the 4-step LoRA from "
                    "huggingface.co/pdmd2026/pdmd_4NFE_lora (lora_model_0.safetensors, any file name). "
                    "The file as published works; the pack converts its Diffusers names on load."}),
                "omni_model": (["none"] + unets, {"default": _first_match(["none"] + unets, "fasth3_omni", "omniref"),
                    "tooltip": "Used for every chunk when the Setup mode is FastH3 Omni: the Reference model "
                               "distilled to 8 steps (huggingface.co/FastVideo/FastH3-Omni-Comfy, "
                               "fasth3_omniref_8step_pruned_int8_convrot.safetensors). Only loaded in that mode."}),
                "flex_ref_lora": (loras, {"default": _first_match(loras, "pika_h3_flex_ref2va"), "tooltip":
                    "Used for Reference chunks when the Setup mode is Pika H3 Flex: "
                    "pika_h3_flex_ref2va_v1_bf16.safetensors from huggingface.co/Comfy-Org/MiniMax-H3 (loras)."}),
                "flex_fl_lora": (loras, {"default": _first_match(loras, "pika_h3_flex_fl2va"), "tooltip":
                    "Used for First/Last Frame chunks when the Setup mode is Pika H3 Flex: "
                    "pika_h3_flex_fl2va_v1_bf16.safetensors from huggingface.co/Comfy-Org/MiniMax-H3 (loras)."}),
                # global LoRAs 3 and 4 (0.16.2): last, so the workflows saved before keep every value in its place
                "extra_lora_3": (loras, {"default": "none", "tooltip": "Applies to every chunk, as global LoRAs 1 and 2."}),
                "extra_lora_3_strength": ("FLOAT", {"default": 1.0, "min": -9.0, "max": 9.0, "step": 0.05}),
                "extra_lora_4": (loras, {"default": "none", "tooltip": "Applies to every chunk, as global LoRAs 1 and 2."}),
                "extra_lora_4_strength": ("FLOAT", {"default": 1.0, "min": -9.0, "max": 9.0, "step": 0.05}),
                # TurboH3 (0.17.0): last again, for the same reason
                "turboh3_model": (["none"] + unets, {"default": _first_match(["none"] + unets, "turboh3"),
                    "tooltip": "Used for every chunk when the Setup mode is TurboH3: the First/Last model distilled to "
                               "4 steps (huggingface.co/Kijai/MiniMax-H3_comfy, diffusion_models/"
                               "minimax_h3_fl2va_turboh3_i2va_pruned_int8_convrot.safetensors). Only loaded in that mode."}),
                # Plato's Key: last again, so older workflows keep every value in its place
                "platos_key": ("BOOLEAN", {"default": False, "tooltip":
                    "Run a smaller text encoder in place of H3's Qwen3-VL-32B through a Plato's Key: pick that "
                    "encoder as the text encoder and its key below. Needs the ComfyUI-H3-Text-Encoders nodes."}),
                "platos_key_file": (["none"] + _platos_keys(), {"default": "none", "tooltip":
                    "The key in models/clip_projections made for the text encoder picked above "
                    "(huggingface.co/Alissonerdx/TE-PK-Minimax-H3). Used only with Plato's Key on."}),
            },
        }

    RETURN_TYPES = ("H3_MODELS",)
    RETURN_NAMES = ("models",)
    FUNCTION = "run"
    CATEGORY = "Stubelius"

    @classmethod
    def VALIDATE_INPUTS(cls, speedup_lora="none", extra_lora_1="none", extra_lora_2="none", pdmd_lora="none",
                        flex_ref_lora="none", flex_fl_lora="none", extra_lora_3="none", extra_lora_4="none"):
        """The LoRA slots check their file here instead of against the dropdown: a LoRA moved to another folder under
        models/loras since the workflow was saved is found by its file name (stubelius_v2._resolve_lora), so sorting
        LoRAs into subfolders doesn't stop a saved workflow with "value not in list"."""
        from .stubelius_v2 import _resolve_lora
        for slot, name in (("speedup_lora", speedup_lora), ("extra_lora_1", extra_lora_1), ("extra_lora_2", extra_lora_2),
                           ("pdmd_lora", pdmd_lora), ("flex_ref_lora", flex_ref_lora), ("flex_fl_lora", flex_fl_lora),
                           ("extra_lora_3", extra_lora_3), ("extra_lora_4", extra_lora_4)):
            if isinstance(name, str) and name and name != "none" and _resolve_lora(name) is None:
                return f"{slot}: LoRA '{name}' isn't in models/loras (nor a file of that name in any folder there)"
        return True

    def run(self, setup, pdmd_lora="none", omni_model="none", flex_ref_lora="none", flex_fl_lora="none",
            turboh3_model="none", platos_key=False, platos_key_file="none", **cfg):
        cfg["speedup_strength"] = float(setup["speedup_strength"])
        if platos_key:
            # only on puts the key in the settings, so the takes kept with H3's own encoder stay found
            if not platos_key_file or platos_key_file == "none" or _cls(PLATOS_KEY_NODE) is None:
                raise ValueError("[StubeliusH3Models] " + PLATOS_KEY_HELP)
            cfg["platos_key_file"] = platos_key_file
        for i in EXTRA_ONLY_IN_USE:
            name, strength = cfg.pop(f"extra_lora_{i}", "none"), cfg.pop(f"extra_lora_{i}_strength", 1.0)
            if name and name != "none":
                cfg[f"extra_lora_{i}"], cfg[f"extra_lora_{i}_strength"] = name, float(strength)
        if setup.get("mode") == "PDMD":
            if not pdmd_lora or pdmd_lora == "none":
                raise ValueError("[StubeliusH3Models] " + PDMD_LORA_HELP)
            cfg["speedup_lora"] = pdmd_lora        # the PDMD student replaces the turbo LoRA
        elif setup.get("mode") == OMNI:
            if not omni_model or omni_model == "none":
                raise ValueError("[StubeliusH3Models] " + OMNI_HELP)
            # a distilled checkpoint of its own: a speedup LoRA on top would distill it twice. Only this mode
            # puts the key in, so the other modes' settings (and their kept takes) stay as they were
            cfg["omni_model"], cfg["speedup_lora"] = omni_model, "none"
        elif setup.get("mode") == FLEX:
            if not flex_ref_lora or flex_ref_lora == "none" or not flex_fl_lora or flex_fl_lora == "none":
                raise ValueError("[StubeliusH3Models] " + FLEX_HELP)
            if "fl2va" in os.path.basename(flex_ref_lora).lower() or "ref2va" in os.path.basename(flex_fl_lora).lower():
                raise ValueError("[StubeliusH3Models] " + FLEX_SWAPPED)
            # they replace the turbo LoRA. Only this mode puts the keys in, as with Omni's
            cfg.update(flex_ref_lora=flex_ref_lora, flex_fl_lora=flex_fl_lora, speedup_lora="none")
        elif setup.get("mode") == TURBOH3:
            if not turboh3_model or turboh3_model == "none":
                raise ValueError("[StubeliusH3Models] " + TURBOH3_HELP)
            # distilled as a whole, like Omni: no speedup LoRA on top. Only this mode puts the key in
            cfg["turboh3_model"], cfg["speedup_lora"] = turboh3_model, "none"
        _prune(cfg)
        return (H3Models(cfg),)


# ---------------------------------------------------------------- Finish

def _short(images):
    return min(images.shape[1], images.shape[2])


def _target_size(images, short_side):
    """(width, height) with the short side at `short_side` and the shape kept, both multiples
    of 8 (what RTX VSR outputs; video encoders like it too)."""
    h, w = images.shape[1], images.shape[2]
    k = short_side / min(h, w)
    return max(8, round(w * k / 8) * 8), max(8, round(h * k / 8) * 8)


def _fit(images, short_side, inplace=False, batch=8, size=None):
    """Bring an IMAGE batch to _target_size (or to `size`, (width, height)); no-op when it already fits.
    A frame at most 2% too big (DLSS5 gives 1920x1088 for 1080p) is centre-cropped rather than
    resampled; otherwise bicubic, antialiased. inplace=True (a private tensor only, e.g. Finish's own
    DLSS5 output) writes a smaller result back into the same memory, so no second full-size copy is
    made: frame i lands at or before where frame i was, never over a frame not yet read."""
    n, h, w, c = images.shape
    width, height = size or _target_size(images, short_side)
    if (w, h) == (width, height):
        return images
    shrink = width <= w and height <= h
    crop = shrink and width >= 0.98 * w and height >= 0.98 * h
    y0, x0 = (h - height) // 2, (w - width) // 2
    size = height * width * c
    reuse = inplace and shrink and images.is_contiguous() and images.device.type == "cpu"
    if reuse:
        flat = images.view(-1)
    else:
        out = torch.empty((n, height, width, c), dtype=images.dtype)
    import comfy.model_management
    device = comfy.model_management.get_torch_device()
    for i in range(0, n, batch):
        if crop:
            part = images[i:i + batch, y0:y0 + height, x0:x0 + width].clone()
        else:
            x = images[i:i + batch].to(device).movedim(-1, 1)
            x = torch.nn.functional.interpolate(x, size=(height, width), mode="bicubic", antialias=True,
                                                align_corners=False)
            part = x.clamp(0, 1).movedim(1, -1).to("cpu", images.dtype).contiguous()
        if reuse:
            flat[i * size:(i + part.shape[0]) * size].copy_(part.view(-1))
        else:
            out[i:i + part.shape[0]] = part
    return flat[:n * size].view(n, height, width, c) if reuse else out


def _vsr(images, short_side):
    """RTX VSR to the exact size; past its 4x per pass (Speed to 4K) in two passes."""
    if short_side / _short(images) > VSR_MAX_SCALE:
        images = _vsr(images, max(8, round(short_side / 2 / 8) * 8))
    width, height = _target_size(images, short_side)
    return _run("RTXVideoSuperResolution", images=images,
                resize_type={"resize_type": "target dimensions", "width": width, "height": height},
                quality="ULTRA")[0]


def _dlss5(images, need):
    """One DLSS5 pass at the smallest factor that reaches `need` (its largest, 3x, when more is
    needed), so the exact fit afterwards is a slight downscale."""
    factor = next((f for f in DLSS5_FACTORS if f >= need - 0.005), max(DLSS5_FACTORS))
    settings = _run("DLSS5Settings", upscaling_mode=DLSS5_FACTORS[factor], nr_preset="Default",
                    nr_style="Default", nr_intensity=1.0, local_tone_strength=1.0,
                    local_structure_strength=1.5, skin_structure_strength=2.0, automatic_mask=True,
                    dlss_model_preset="M", motion="auto", scene_change_threshold=0.24, warmup_frames=0,
                    runtime_dir="")[0]
    return _run("DLSS5EnhanceImages", images=images, settings=settings, verify_neural_rendering=True)[0]


def _ram_check(images, target, fps, extra_frames=0, upscaled_first=False):
    """The finished frames are held uncompressed (width x height x 12 bytes each). Say so up front
    when they alone won't fit in RAM, instead of letting the job crawl through the pagefile.
    upscaled_first: RelayVSR upscales before RIFE, so its frames at the finished size are held too while RIFE runs."""
    import psutil
    rate = max(1.0, fps / SOURCE_FPS)
    frames = round((images.shape[0] + extra_frames) * (rate + (1.0 if upscaled_first and rate > 1.0 else 0.0)))
    width, height = _target_size(images, target) if target else (images.shape[2], images.shape[1])
    need, total = frames * width * height * 12, psutil.virtual_memory().total
    if need > 0.6 * total:
        log.warning("[StubeliusH3Finish] %d frames at %dx%d need about %.0f GB of RAM on this %.0f GB "
                    "machine: expect a heavy slowdown. A shorter clip, a lower final FPS or a smaller "
                    "resolution avoids it.", frames, width, height, need / 1e9, total / 1e9)


def _to_fps(images, fps, engine=FRAME_DEFAULT):
    """24 fps frames -> (frames at `fps`, fps): RIFE (or the Output's RTX Frame Gen) draws the in-betweens; 24
    leaves them as they are."""
    if fps > SOURCE_FPS + 1e-6:
        from .stubelius_rife_fps import StubeliusRIFEToFPS
        return StubeliusRIFEToFPS().run(images, SOURCE_FPS, fps, "rife47.pth", True, True, 8, frame_generation=engine)
    return images, SOURCE_FPS


def _clip_frames(info):
    """How many frames the clip a take continues adds in front of it (0 without one)."""
    from . import stubelius_clip as _clip
    return _clip.Clip.from_info(info).frames if info else 0


def _with_clip(info, images, audio, enlarge=None):
    """The clip a take continues, then the take: the clip's frames on the 24 fps clock at the take's
    finished size, and its sound in front of the take's. A clip smaller than that goes through
    `enlarge` (the Output node's upscaler) rather than a plain resize, so it comes as close to the
    take's finish as it can without being rendered again."""
    from . import stubelius_clip as _clip
    clip = _clip.Clip.from_info(info)
    if not os.path.exists(clip.path):
        log.warning("[StubeliusH3Finish] the clip %s is gone; the video comes out without it", clip.name)
        return images, audio
    n = clip.frames
    height, width = int(images.shape[1]), int(images.shape[2])
    joined = torch.empty((n + int(images.shape[0]),) + tuple(images.shape[1:]), dtype=images.dtype)
    short = min(clip.width, clip.height)
    if enlarge is not None and short < min(width, height):
        # at its own size, in the take's shape, then the upscaler
        scale = short / min(width, height)
        own = _clip.read(clip, max(16, round(width * scale / 2) * 2), max(16, round(height * scale / 2) * 2))
        own = enlarge(own)
        if tuple(own.shape[1:3]) != (height, width):
            from .muse_minimax_director import _fit_image_to_target
            own = _fit_image_to_target(own, width, height, "stretch")
        joined[:n] = own[:n]
        del own
    else:
        _clip.read(clip, width, height, out=joined[:n])
    joined[n:] = images
    wave, rate = audio["waveform"], audio["sample_rate"]
    under = _clip.sound(clip, rate=rate)
    head = under["waveform"] if under is not None else torch.zeros((1, 2, round(clip.seconds * rate)))
    head = head.to(device=wave.device, dtype=wave.dtype)
    if head.shape[1] != wave.shape[1]:
        head = head.mean(dim=1, keepdim=True).expand(-1, wave.shape[1], -1)
    log.info("[StubeliusH3Finish] the clip %s (%.2f s) in front of the video that continues it",
             clip.name, clip.seconds)
    return joined, {"waveform": torch.cat([head, wave], dim=-1), "sample_rate": rate}


_POLISH_MEMO = []   # [(key, (images, audio))], newest last, two kept


def _take_identity(takes, w):
    """What a take is made of, for the polish memory: each chunk's seed, carry, prompt, LoRAs and characters, and
    the candidate's chunk seeds. A Retake or a pick changes these without changing the take's size or prompt."""
    from .stubelius_polish import chunks_of
    candidate = (takes.get("latents") or [None] * w)[w - 1]
    made = (candidate.get("_muse_stage1_settings") or {}) if isinstance(candidate, dict) else {}
    rows = tuple((c.get("seed"), c.get("carry"), hash(c.get("prompt")),
                  tuple(tuple(str(x) for x in lora) for lora in c.get("loras") or ()),
                  len(c.get("refmods") or ())) for c in chunks_of(candidate))
    seeds = (takes.get("chunk_seeds") or [])
    return (rows, tuple(seeds[w - 1] or ()) if len(seeds) >= w else (), made.get("seed"), made.get("steps"),
            hash(made.get("compiled_prompt")), made.get("shift_video"), made.get("shift_audio"))


def _stage(node, stage, **info):
    """Tell the Output window where the finish is (winner, polish, de-stutter, fps, upscale, done)."""
    try:
        from server import PromptServer
        send = getattr(PromptServer.instance, "send_sync", None)
        if send is not None:
            send("stubelius_ultimate_h3.finish", dict(info, node=node, stage=stage))
    except Exception:
        pass


class StubeliusH3Finish:
    """The engine: everything it does comes from the Output node. WINNER is the only choice left
    after a seed hunt."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "takes": ("H3_TAKES",),
                "models": ("H3_MODELS",),
                "output": ("H3_OUTPUT",),
                "winner": ("INT", {"default": 1, "min": 0, "max": 4, "tooltip":
                    "Which seed to finish. 0 = hold: render the seeds and their previews only, then "
                    "set 1-4 and re-queue (the seeds come from cache, only the finish runs)."}),
            },
            "hidden": {"unique_id": "UNIQUE_ID"},
        }

    RETURN_TYPES = ("IMAGE", "AUDIO", "FLOAT")
    RETURN_NAMES = ("images", "audio", "fps")
    FUNCTION = "run"
    CATEGORY = "Stubelius"

    @compiler_paused
    def run(self, takes, models, output, winner, unique_id=None):
        if int(winner) == 0:
            from comfy_execution.graph import ExecutionBlocker
            log.info("[StubeliusH3Finish] WINNER 0 = hold: %d seed(s) rendered, finish skipped. "
                     "Set WINNER 1-%d and re-queue.", takes["count"], takes["count"])
            _stage(unique_id, "hold", why="winner")
            return (ExecutionBlocker(None), ExecutionBlocker(None), ExecutionBlocker(None))
        partial = takes.get("partial")
        if partial:
            # the video up to one chunk (render_until, or a chunk hunt): looked at in the seed previews
            from comfy_execution.graph import ExecutionBlocker
            log.info("[StubeliusH3Finish] the Director rendered chunk%s of %d%s: the finish waits for the whole "
                     "video.", " 1" if partial["chunks"] == 1 else f"s 1-{partial['chunks']}", partial["of"],
                     f" (hunting chunk {partial['hunt'] + 1})" if partial.get("hunt") is not None else "")
            _stage(unique_id, "hold", why="partial", chunks=partial["chunks"], of=partial["of"])
            return (ExecutionBlocker(None), ExecutionBlocker(None), ExecutionBlocker(None))
        w = max(1, min(int(winner), takes["count"]))
        if w != winner:
            log.warning("[StubeliusH3Finish] WINNER %d but only %d seed(s) rendered, using %d",
                        winner, takes["count"], w)
        o = output
        target = RESOLUTIONS.get(o["resolution"])
        images, audio = takes["images"][w - 1], takes["audio"][w - 1]
        from .stubelius_polish import chunks_of, source_of
        candidate = (takes.get("latents") or [None] * w)[w - 1]
        # the clip this take continues (First/Last Frame mode), to go in front of it (stubelius_clip.py)
        clip = source_of(candidate) if o.get("clip_in_output", True) else None
        # Regenerate 2K (stubelius_regen.py): in any mode, the take rendered again at 1440p, chunk by chunk, in
        # place of the Quality polish
        regenerating = bool(o["upscaler"] == REGEN and target and target / _short(images) > 1.02)
        if regenerating and not chunks_of(candidate):
            log.warning("[StubeliusH3Finish] Regenerate 2K renders the take again from its chunks, and this take "
                        "doesn't carry them (made by an older version of the pack): RTX VSR upscales it instead.")
            regenerating = False
        # RelayVSR (stubelius_relayvsr.py): the take upscaled as it is, in place of the Quality polish too
        relaying = bool(o["upscaler"] in RELAY and target and target / _short(images) > 1.02)
        polishing = bool(not regenerating and not relaying and o["mode"] == 3 and target
                         and target > POLISH_ABOVE * _short(images))
        _stage(unique_id, "start", winner=w, frames=int(images.shape[0]), width=int(images.shape[2]),
               height=int(images.shape[1]), polish=polishing, regen=regenerating, relay=relaying,
               resolution=o["resolution"], fps=float(o["fps"]), upscaler=o["upscaler"])
        if regenerating:
            from .stubelius_regen import plan
            _stage(unique_id, "polish", regen=True)
            how, scale = plan(_short(images))
            take = images
            images = self._polish_chunks(takes, models, w, 0.0, 0, how, unique_id, scale=scale,
                                         regen=(o.get("regen_strength", REGEN_STRENGTH),
                                                o.get("regen_lora", "auto")))[0]
            # the latent grid can't always hold the take's shape at 1440p (1344x768 is 157.5 cells wide there and
            # renders 156, 1% narrow): back to the take's own shape
            images = _fit(images, _short(images), size=_target_size(take, _short(images)))
            del take
        elif polishing:
            _stage(unique_id, "polish")
            # Quality re-renders the take 1.5x or 2x bigger (the polish) when the size picked is
            # above what it rendered; at or below that, the render itself is the final picture.
            # The upscaler takes it the rest of the way. A take past one chunk is polished chunk
            # by chunk. Either way only the picture is rendered again, so the take keeps its own sound.
            from .muse_minimax_refine import effective_polish_scale
            # chunk by chunk past one chunk, and for a take that continues a clip (it starts from the clip)
            # and for a take with characters made from many pictures (RefMods): the chunk path keeps them
            polish = (self._polish_chunks if len(chunks_of(candidate)) > 1 or source_of(candidate)
                      or any(c.get("refmods") for c in chunks_of(candidate)) else self._polish)
            scale = effective_polish_scale(o["polish_method"], o.get("polish_scale", 2.0), "[StubeliusH3Finish]")
            images = polish(takes, models, w, o["polish_strength"], o["polish_steps"],
                            o["polish_method"], unique_id, scale=scale)[0]
        _ram_check(images, target, o["fps"], extra_frames=_clip_frames(clip), upscaled_first=relaying and clip is None)
        if target and _short(images) > target:
            # e.g. Quality 2K: the polish comes out above 1440p. Downscale before RIFE (less work).
            images = _fit(images, target)
        # held frames drawn again (stubelius_destutter.py): the take only, before RIFE and the upscale
        from .stubelius_destutter import destutter
        _stage(unique_id, "destutter")
        images, stutter = destutter(images, o.get("de_stutter", "auto"), label=f"winner {w}: ",
                                    engine=o.get("frame_gen", FRAME_DEFAULT))

        detail = o.get("relay_detail", RELAY_DETAIL)
        fps = SOURCE_FPS
        # RelayVSR goes before RIFE: it reads the take's own 24 fps frames (every 15th through its model), and
        # RIFE then draws at the bigger size. With a clip in front everything is upscaled before RIFE anyway.
        early = relaying and clip is None
        if early:
            _stage(unique_id, "upscale", relay=True)
            from .stubelius_relayvsr import upscale as relay_upscale
            images = relay_upscale(images, target, RELAY[o["upscaler"]], detail)
        if clip is None:
            if o["fps"] > SOURCE_FPS + 1e-6:
                _stage(unique_id, "fps")
            images, fps = _to_fps(images, o["fps"], o.get("frame_gen", FRAME_DEFAULT))

        upscaled = bool(target and target / _short(images) > 1.02)
        if upscaled:
            _stage(unique_id, "upscale")
            # past RelayVSR's factor (e.g. 2x from 768p to 4K) RTX VSR takes it the rest of the way
            images = self._enlarge(images, target, "RTX VSR" if early else o["upscaler"], detail)
        if target:
            images = _fit(images, target)   # exact size (DLSS5 only scales 1.5x / 2x)
        if clip is not None:
            # the clip in front, at the finished size (through the same upscaler when it is smaller),
            # then the whole video to the final frame rate, so RIFE also draws the frames between the
            # clip's last frame and the take's first
            enlarge = ((lambda frames: _fit(self._enlarge(frames, target, o["upscaler"], detail), target))
                       if target else None)
            _stage(unique_id, "clip")
            images, audio = _with_clip(clip, images, audio, enlarge)
            images, fps = _to_fps(images, o["fps"], o.get("frame_gen", FRAME_DEFAULT))
        used = (o["upscaler"] + (" + RTX VSR" if upscaled and early else "") if relaying
                else ("RTX VSR" if regenerating else o["upscaler"]) if upscaled else "none")
        log.info("[StubeliusH3Finish] mode %d, winner %d, %s -> %dx%d @ %.3g fps, upscaler %s%s",
                 o["mode"], w, o["resolution"], images.shape[2], images.shape[1], fps, used,
                 " (regenerated at 1440p first)" if regenerating else "")
        loudness = None
        try:
            from .stubelius_loudness import lufs
            loudness = lufs(audio["waveform"], audio["sample_rate"])
        except Exception as e:
            log.info("[StubeliusH3Finish] no loudness reading: %s", e)
        wave = audio["waveform"]
        _stage(unique_id, "done", width=int(images.shape[2]), height=int(images.shape[1]), fps=float(fps),
               frames=int(images.shape[0]), seconds=round(int(images.shape[0]) / float(fps), 3),
               lufs=round(loudness, 1) if loudness is not None else None,
               upscaler=o["upscaler"] if upscaled or regenerating or relaying else None,
               polished=polishing, regenerated=regenerating, relayed=relaying, destutter=stutter, rate=int(audio["sample_rate"]),
               channels=int(wave.shape[1]) if wave.dim() == 3 else 1)
        return (images, audio, float(fps))

    @staticmethod
    def _polish(takes, models, w, strength, steps, method, node_id=None, scale=2.0):
        key = (id(takes), w, strength, steps, method, models.key, scale, _take_identity(takes, w))
        for k, v in _POLISH_MEMO:
            if k == key:
                log.info("[StubeliusH3Finish] Quality polish reused from memory (winner %d)", w)
                return v
        from .stubelius_v2 import StubeliusH3RefineV2, _hold_run_models, _release_held_models, with_shift
        _release_held_models()
        lat = takes["latents"]
        made = (lat[w - 1].get("_muse_stage1_settings") or {}) if isinstance(lat[w - 1], dict) else {}
        model = models.preview(with_shift(models.model(takes["kind"]), made), node_id)
        try:
            images, audio = _unpack_node_result(StubeliusH3RefineV2().execute_v2(
                model=model, clip=models.clip(), vae=models.vae(),
                audio_vae=models.audio_vae(), prompt=takes["prompt"], candidate=w,
                upscale_method=method, polish_strength=strength, polish_steps=steps,
                candidate_1_latent=lat[0], candidate_2_latent=lat[1], candidate_3_latent=lat[2],
                candidate_4_latent=lat[3], ref_images=takes["ref_images"], polish_scale=scale))[:2]
        except BaseException:
            _hold_run_models(model)      # a cancelled polish: see _hold_run_models
            raise
        _POLISH_MEMO.append((key, (images, audio)))
        del _POLISH_MEMO[:-2]
        return images, audio

    @staticmethod
    def _polish_chunks(takes, models, w, strength, steps, method, node_id=None, scale=2.0, regen=False):
        """The polish of a take that runs past one chunk: every chunk of it (stubelius_polish.py),
        where _polish would hand the Refine the last chunk alone. regen = Regenerate 2K, for a take
        of any length (stubelius_regen.py)."""
        import psutil
        from .stubelius_polish import polish
        candidate, take = takes["latents"][w - 1], takes["images"][w - 1]
        made = candidate.get("_muse_stage1_settings") or {}
        # by what the take is, not only by id(takes): a new take can get a freed one's id
        key = (id(takes), w, strength, steps, method, models.key, scale, tuple(take.shape), _take_identity(takes, w),
               regen)
        for k, v in _POLISH_MEMO:
            if k == key:
                log.info("[StubeliusH3Finish] %s reused from memory (winner %d)",
                         "Regenerate 2K" if regen else "Quality polish", w)
                return v
        from .stubelius_v2 import _hold_run_models, _release_held_models
        _release_held_models()
        try:
            images = polish(candidate, models, strength, steps, method, frames=take.shape[0], node_id=node_id,
                            scale=scale, regen=regen)
        except BaseException:
            # a cancelled polish: every clone it made hangs off the bundle's cached models
            _hold_run_models(*_PATCHED.values(), *_BASE.values())
            raise
        _POLISH_MEMO.append((key, (images, takes["audio"][w - 1])))
        del _POLISH_MEMO[:-2]
        # two polished long takes are tens of GB: keep the older one only while both fit easily
        held = sum(v[0].numel() * v[0].element_size() for _, v in _POLISH_MEMO if torch.is_tensor(v[0]))
        if len(_POLISH_MEMO) > 1 and held > 0.35 * psutil.virtual_memory().total:
            del _POLISH_MEMO[0]
        return images, takes["audio"][w - 1]

    def _enlarge(self, images, short_side, upscaler, detail=RELAY_DETAIL):
        """The Output's upscaler on `images`: RelayVSR at its factor (brought to the size when the factor reaches it)
        and RTX VSR past it, or _upscale for the others."""
        if upscaler in RELAY:
            from .stubelius_relayvsr import upscale as relay_upscale
            images = relay_upscale(images, short_side, RELAY[upscaler], detail)
            return _vsr(images, short_side) if short_side / _short(images) > 1.02 else images
        return self._upscale(images, short_side, upscaler)

    @staticmethod
    def _upscale(images, short_side, upscaler):
        if upscaler in ("RTX VSR", REGEN):
            # Regenerate 2K's 1440p (or a clip in front, which isn't rendered again) the rest of the way
            return _vsr(images, short_side)
        if _cls("DLSS5EnhanceImages") is None:
            raise RuntimeError("[StubeliusH3Finish] 'DLSS5 + Color Lock' needs ComfyUI-DLSS5-Enhancer installed. "
                               "Pick 'RTX VSR' or install it.")
        enhanced = _dlss5(images, short_side / _short(images))
        rest = short_side / _short(enhanced)
        if rest > 1.02:
            # past DLSS5's 3x (Speed/Hybrid to 4K): RTX VSR takes it the rest of the way, or a
            # second DLSS5 pass when VSR isn't installed
            enhanced = _vsr(enhanced, short_side) if _cls("RTXVideoSuperResolution") else _dlss5(enhanced, rest)
        from .stubelius_color_lock import StubeliusColorLock
        # The upscaled frames are ours alone (unless DLSS5 handed back its input): Color Lock and
        # the exact fit then work in place, so the frames exist once, not three times.
        private = enhanced.untyped_storage().data_ptr() != images.untyped_storage().data_ptr()
        enhanced = StubeliusColorLock().run(enhanced, images, 1.0, 16, inplace=private)[0]
        return _fit(enhanced, short_side, inplace=private)


THEMES = ["Studio slate", "Stuubzzz neon", "Film stock", "Paper light", "Midnight blueprint", "Cyber yellow", "ComfyUI default"]


class StubeliusTheme:
    """Look of THIS workflow only (js/stubelius_theme.js). Saved in the workflow; never runs."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"theme": (THEMES, {"default": "Studio slate", "tooltip":
            "Applies to this workflow only, while its tab is open. Other workflows keep their look."})}}

    RETURN_TYPES = ()
    FUNCTION = "run"
    CATEGORY = "Stubelius"

    def run(self, theme):
        return ()


class StubeliusLivePreview:
    """Display-only panel for the live sampling preview (see js/stubelius_live_preview.js).
    No inputs or outputs; it never runs as part of the prompt."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {}}

    RETURN_TYPES = ()
    FUNCTION = "run"
    CATEGORY = "Stubelius"

    def run(self):
        return ()


PREVIEWS = ("StubeliusH3", "previews")     # in the output folder: one mp4 per seed, overwritten by the next run
QUIET_DBFS = -45.0                          # a seed whose loudest second stays under this is flagged as silent


def _seed_flags(report, audio):
    """Hints for the Seeds window, never a ranking: held frames that de-stutter drew again, a silent take."""
    flags = []
    held = re.search(r"(\d+) held frame\(s\)", report or "")
    if held and "drawn again" in (report or ""):
        flags.append({"kind": "motion", "text": f"{held.group(1)} held frames redrawn"})
    wave = (audio or {}).get("waveform")
    rate = int((audio or {}).get("sample_rate") or 0)
    if torch.is_tensor(wave) and wave.numel() and rate:
        w = wave[0].float().mean(dim=0)
        n = w.shape[-1] // rate
        if n:
            loudest = float(w[:n * rate].reshape(n, rate).pow(2).mean(dim=1).sqrt().max())
            if loudest < 10 ** (QUIET_DBFS / 20):
                flags.append({"kind": "sound", "text": "Nearly silent"})
    return flags


class StubeliusSeedPreviews:
    """The seeds for their previews, with the Output node's de-stutter applied, so the seed you pick looks
    the way it will in the finished video. It reads the Director's takes, not the Director itself: changing
    the switch re-runs only this node, the previews and the Finish, never the seeds. It also writes each seed
    as an mp4 (output/StubeliusH3/previews) for the Director and Seeds windows."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"takes": ("H3_TAKES",), "output": ("H3_OUTPUT",)},
                "hidden": {"unique_id": "UNIQUE_ID"}}

    RETURN_TYPES = ("IMAGE", "IMAGE", "IMAGE", "IMAGE")
    RETURN_NAMES = ("seed_1", "seed_2", "seed_3", "seed_4")
    FUNCTION = "run"
    CATEGORY = "Stubelius"
    OUTPUT_NODE = True          # it shows the seeds itself, with or without preview nodes after it

    def run(self, takes, output, unique_id=None):
        from .stubelius_destutter import destutter
        from .stubelius_takes import write_mp4
        mode = output.get("de_stutter", "auto")
        engine = output.get("frame_gen", FRAME_DEFAULT)
        out_dir = folder_paths.get_output_directory()
        folder = os.environ.get("STUBELIUS_PREVIEWS_DIR") or os.path.join(out_dir, *PREVIEWS)
        # the windows play the previews through ComfyUI's /view, which serves the output folder only
        try:
            sub = os.path.relpath(folder, out_dir).replace("\\", "/")
        except ValueError:                       # another drive
            sub = ".."
        if sub == ".." or sub.startswith("../"):
            log.warning("[StubeliusSeedPreviews] STUBELIUS_PREVIEWS_DIR is outside the output folder: the previews are "
                        "written there, but the windows can only play from inside the output folder")
            sub = "/".join(PREVIEWS)
        prefix = re.sub(r"[^A-Za-z0-9_-]", "", str(takes.get("takes_id") or f"node{unique_id or ''}")) or "seeds"
        seeds = list(takes.get("chunk_seeds") or [])
        times = list(takes.get("seconds") or [])
        partial = takes.get("partial") or None
        sounds = list(takes.get("audio") or [])
        out, shown = [], []
        for i, images in enumerate(list(takes["images"])[:4]):
            if images is None or i >= takes["count"] or images.shape[0] < 4:
                out.append(images)            # a seed that wasn't rendered: its empty frames, as before
                continue
            frames, report = destutter(images, mode, label=f"seed {i + 1}: ", engine=engine)
            out.append(frames)
            name = f"{prefix}_seed{i + 1}.mp4"
            try:
                os.makedirs(folder, exist_ok=True)
                write_mp4(os.path.join(folder, name), frames, sounds[i] if i < len(sounds) else None, fps=SOURCE_FPS, crf=20)
            except Exception as e:
                log.warning("[StubeliusSeedPreviews] seed %d: no preview video (%s)", i + 1, e)
                continue
            shown.append({"filename": name, "subfolder": "" if sub == "." else sub, "type": "output", "candidate": i + 1,
                          "frames": int(frames.shape[0]), "seconds": round(int(frames.shape[0]) / SOURCE_FPS, 3),
                          "width": int(frames.shape[2]), "height": int(frames.shape[1]),
                          "chunk_seeds": seeds[i] if i < len(seeds) else None,
                          "flags": _seed_flags(report, sounds[i] if i < len(sounds) else None), "destutter": report,
                          "partial": bool(partial), "chunks": partial["chunks"] if partial else None,
                          "of": partial["of"] if partial else None, "hunt": takes.get("hunt_chunk"),
                          "render_seconds": round(times[i], 1) if i < len(times) and times[i] else None,
                          "v": int(time.time() * 1000)})
        return {"ui": {"stubelius_seeds": shown}, "result": tuple(out)}


NODE_CLASS_MAPPINGS = {
    "StubeliusTheme": StubeliusTheme,
    "StubeliusLivePreview": StubeliusLivePreview,
    "StubeliusH3Setup": StubeliusH3Setup,
    "StubeliusH3Output": StubeliusH3Output,
    "StubeliusH3Models": StubeliusH3Models,
    "StubeliusH3Finish": StubeliusH3Finish,
    "StubeliusSeedPreviews": StubeliusSeedPreviews,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "StubeliusTheme": "Stubelius Theme (this workflow)",
    "StubeliusLivePreview": "Stubelius Live Preview",
    "StubeliusH3Setup": "Stubelius H3 Setup",
    "StubeliusH3Output": "Stubelius H3 Output",
    "StubeliusH3Models": "Stubelius H3 Models",
    "StubeliusH3Finish": "Stubelius H3 Finish",
    "StubeliusSeedPreviews": "Stubelius Seed Previews (de-stutter)",
}
