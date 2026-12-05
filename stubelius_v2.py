# Stubelius Ultimate H3 · Director V2 and Refine V2 nodes
"""Stubelius H3 Director V2 / Refine V2 — content-only front ends over the V1.2 engines.

The Director keeps only what the video IS (input mode, timeline, aspect, duration, seed).
How it gets made — resolution, steps, sampler, scheduler, how many seeds — arrives on
sockets from the workflow's setup stage, with standalone defaults when unwired.
Two-stage sampling and latent scouting are gone; the VAE re-encode carry (extend
continuity, only acts on 2+ chunks) is on whenever its helper pack is installed. The main
images/audio output is always candidate 1 (V1.2 blocks it during a hunt).
"""
import gc
import json
import logging
import os
import re

import comfy.model_management
import comfy.samplers
import comfy.sd
import comfy.utils
import folder_paths

from .muse_minimax_director import MuseMinimaxDirector, MODE_REFERENCE, _bucket_segments_into_chunks
from .muse_minimax_refine import MuseMinimaxRefine
from .stubelius_compiler import compiler_paused
from .stubelius_h3_pipeline import FLEX, FLEX_SIGMAS, SHIFT_AUDIO, SHIFT_VIDEO
from .stubelius_lora_convert import convert as convert_diffusers_h3, is_diffusers_h3
from . import stubelius_takes as _takes

log = logging.getLogger(__name__)

# Turbo/distill LoRAs are paired with MODE's global steps/sampler, so they belong in the
# main chain, never on a single chunk.
TURBO_LORA_PATTERN = re.compile(r"turbo|lightx2v|taomate|fasth3|distill|lightning|step|pdmd|nfe", re.I)
_LORA_SD_CACHE = {}   # (path, mtime) -> state dict, so each file loads once per session


def _resolve_lora(name):
    """A LoRA named in a workflow -> its file. A file moved to another folder under models/loras since the workflow was
    saved (LoRAs sorted into subfolders) is found by its file name: the first one with that name, folders sorted."""
    if not name or name == "none":
        return None
    for candidate in (name, name.replace("\\", "/"), name.replace("/", "\\")):
        path = folder_paths.get_full_path("loras", candidate)
        if path:
            return path
    file = os.path.basename(name.replace("\\", "/")).lower()
    moved = sorted(n for n in folder_paths.get_filename_list("loras")
                   if os.path.basename(n.replace("\\", "/")).lower() == file)
    if moved:
        log.info("[Stubelius] LoRA '%s' isn't there any more; using '%s' (the same file name)", name, moved[0])
        return folder_paths.get_full_path("loras", moved[0])
    return None


def _lora_state_dict(path):
    key = (path, os.path.getmtime(path))
    if key not in _LORA_SD_CACHE:
        sd, metadata = comfy.utils.load_torch_file(path, safe_load=True, return_metadata=True)
        if is_diffusers_h3(sd):            # e.g. PDMD's LoRA as published: rewrite it for ComfyUI's H3
            sd = convert_diffusers_h3(sd, metadata)
        _LORA_SD_CACHE[key] = sd
    return _LORA_SD_CACHE[key]


_HELD = []   # model clones of the last cancelled or failed run, see _hold_run_models()


def _hold_run_models(*roots):
    """Keep a cancelled or failed run's model clones alive until the next run starts.

    ComfyUI hands the exception back up its executor and keeps it in a reference cycle, and the
    run's frames go with it. The clones made during the run (the live-preview clone, sigma shift,
    chunk LoRAs, the polish's memory savers) are then freed by the garbage collector in one pass.
    ComfyUI follows a loaded model from a freed clone to its parent, and loses it when both go in
    the same pass: "memory leak with model MiniMaxH3" and a full garbage collect at every later
    model load, until a restart.

    Nothing is freed here: ComfyUI still cleans up after the exception (the model compiler among
    it), and freeing the run's memory before that took ComfyUI down on every cancel. This only
    keeps each loaded clone's chain back to `roots` (the models the run started from) alive."""
    roots = [r for r in roots if r is not None]
    for loaded in list(comfy.model_management.current_loaded_models):
        chain, patcher = [], loaded.model
        while patcher is not None:
            chain.append(patcher)
            if any(patcher is r for r in roots):
                _HELD.extend(chain)
                break
            patcher = getattr(patcher, "parent", None)


def _release_held_models():
    """Drop what _hold_run_models() kept, at the start of the next run. Collect first, while it
    is still held, so the cancelled run's frames are gone and the clones then go one at a time."""
    if _HELD:
        gc.collect()
        _HELD.clear()


def with_shift(model, made):
    """The model on the flow shift a take was made with (its _muse_stage1_settings), for the Quality
    polish. A take from before 0.14 carries none: it was made on H3's own 12 / 3, which the model
    already has."""
    if model is None or not made or "shift_video" not in made:
        return model
    from .muse_minimax_director import MiniMaxH3SigmaShift, _execute_comfy_node, _unpack_node_result
    return _unpack_node_result(_execute_comfy_node(
        MiniMaxH3SigmaShift, model=model, shift_video=float(made["shift_video"]),
        shift_audio=float(made.get("shift_audio", SHIFT_AUDIO))))[0]


def _build_lora_plan(timeline_data):
    """{chunk_idx: [(name, path, strength), ...]} from timeline_data.chunks[i].loras.
    Raises before any sampling if a named file is missing."""
    try:
        tdata = json.loads(timeline_data or "{}")
    except (TypeError, ValueError):
        return {}
    plan, missing = {}, []
    for idx, chunk in enumerate(tdata.get("chunks") or []):
        rows = []
        for row in (chunk or {}).get("loras") or []:
            name = (row or {}).get("name") or ""
            strength = float((row or {}).get("strength", 1.0) or 0.0)
            if not name or not row.get("enabled", True) or strength == 0.0:
                continue
            path = _resolve_lora(name)
            if path is None:
                missing.append(f"chunk {idx + 1}: LoRA '{name}' not found in models/loras")
                continue
            if TURBO_LORA_PATTERN.search(name):
                log.warning("[StubeliusH3DirectorV2] chunk %d: '%s' looks like a turbo LoRA — "
                            "turbo LoRAs belong in the main chain; steps are global.", idx + 1, name)
            rows.append((name, path, strength))
        if rows:
            plan[idx] = rows
    if missing:
        raise FileNotFoundError("[StubeliusH3DirectorV2] " + "; ".join(missing))
    return plan

_DIRECTOR_KEEP_REQUIRED = ("mode", "aspect_ratio", "duration_seconds", "chunk_duration_seconds",
                           "seed", "timeline_data")


def _has_content(mode, timeline_data, prompt_override):
    """Anything for H3 to go on: typed text (a shot, a style, sound or music line, the prompt override), a picture,
    a clip to continue, a pinned sound or clip, a reference. Without any of it H3 makes up a video of its own."""
    if prompt_override and str(prompt_override).strip():
        return True
    try:
        t = json.loads(timeline_data or "{}")
    except (TypeError, ValueError):
        return True                      # a broken timeline is reported by the engine itself
    if not isinstance(t, dict):
        return True

    def typed(s):
        return bool(str(s or "").strip())

    def filed(p):
        return isinstance(p, dict) and bool(p.get("file") or p.get("image_b64"))

    for c in t.get("chunks") or []:
        if not isinstance(c, dict):
            continue
        if any(typed(s.get("prompt")) for s in c.get("segments") or [] if isinstance(s, dict)):
            return True
        if typed(c.get("style_line")) or typed(c.get("overall_soundscape")) or typed(c.get("non_diegetic_music")):
            return True
    if any(isinstance(e, dict) and e.get("file") and e.get("enabled") is not False for e in t.get("refmods") or []):
        return True                      # a saved reference (RefMod, stubelius_refmods.py)
    if mode == MODE_REFERENCE:
        return (any(filed(p) for p in t.get("characters") or []) or filed(t.get("background"))
                or any(filed(v) for v in list(t.get("refVideos") or []) + list(t.get("refAudios") or [])))
    return (any(filed(p) for p in (t.get("characters") or [])[:2])
            or any(filed(m) for m in t.get("middle_frames") or [])
            or filed(t.get("source_clip")) or any(filed(c) for c in t.get("cues") or []))


class StubeliusH3DirectorV2(MuseMinimaxDirector):
    @classmethod
    def INPUT_TYPES(cls):
        base = MuseMinimaxDirector.INPUT_TYPES()
        required = {k: base["required"][k] for k in _DIRECTOR_KEEP_REQUIRED}
        optional = {
            "models": ("H3_MODELS", {"tooltip": "From Stubelius H3 Models. Replaces model/clip/vae sockets."}),
            "setup": ("H3_SETUP", {"tooltip": "From Stubelius H3 Setup. Replaces the size/steps/sampler/seed sockets."}),
            "model": base["required"]["model"], "clip": base["required"]["clip"],
            "vae": base["required"]["vae"], "audio_vae": base["required"]["audio_vae"],
            "model_fl2va": base["optional"]["model_fl2va"],
            "prompt_override": ("STRING", {"forceInput": True, "tooltip":
                "Fully formatted H3 prompt. Used instead of the timeline whenever it contains text."}),
            "megapixels": ("FLOAT", {"forceInput": True, "default": 0.98, "min": 0.1, "max": 4.0,
                "tooltip": "Render size. Set by the workflow's MODE; 0.98 when unwired."}),
            "steps": ("INT", {"forceInput": True, "default": 8, "min": 1, "max": 100}),
            "sampler_name": ("STRING", {"forceInput": True, "default": "euler"}),
            "scheduler": ("STRING", {"forceInput": True, "default": "beta"}),
            "seed_count": ("INT", {"forceInput": True, "default": 1, "min": 1, "max": 4,
                "tooltip": "How many full videos to render (seed, seed+1000003, ...). "
                           "All come out on candidate_1..4; images/audio is always candidate 1."}),
        }
        return {"required": required, "optional": optional, "hidden": {"unique_id": "UNIQUE_ID"}}

    RETURN_TYPES = MuseMinimaxDirector.RETURN_TYPES + ("H3_TAKES",)
    RETURN_NAMES = MuseMinimaxDirector.RETURN_NAMES + ("takes",)
    FUNCTION = "execute_v2"
    CATEGORY = "Stubelius"

    @compiler_paused
    def execute_v2(self, mode, aspect_ratio, duration_seconds, chunk_duration_seconds, seed, timeline_data,
                   models=None, setup=None, model=None, clip=None, vae=None, audio_vae=None,
                   model_fl2va=None, prompt_override=None,
                   megapixels=0.98, steps=8, sampler_name="euler", scheduler="beta", seed_count=1,
                   unique_id=None):
        if not _has_content(mode, timeline_data, prompt_override):
            raise ValueError("[StubeliusH3DirectorV2] Nothing to render yet: every shot is empty and there is no "
                             "picture, clip, sound or reference. Type what happens in a shot (or add a picture) "
                             "and render again; without anything to go on H3 makes up a video of its own.")
        _release_held_models()
        shift_video, shift_audio, ref_image_size = SHIFT_VIDEO, SHIFT_AUDIO, "match"
        if setup is not None:
            megapixels, steps = setup["megapixels"], setup["steps"]
            sampler_name, scheduler, seed_count = setup["sampler"], setup["scheduler"], setup["seed_count"]
            shift_video = float(setup.get("shift_video", SHIFT_VIDEO))     # a Setup from before 0.14 has none
            shift_audio = float(setup.get("shift_audio", SHIFT_AUDIO))
            ref_image_size = "max" if setup.get("ref_image_size") == "max" else "match"   # older Setups: match
        if models is not None:
            clip, vae, audio_vae = models.clip(), models.vae(), models.audio_vae()
            # FastH3 Omni mode: one Reference checkpoint for every chunk, so later chunks continue in Reference (from
            # the last frame and the sound of the chunk before) and First/Last Frame mode stops with the reason.
            # Pika H3 Flex: the same continuation, and First/Last Frame mode renders on its own LoRA
            ref_only = getattr(models, "ref_only", False)
            if mode == MODE_REFERENCE:
                model = models.model("ref")
                model_fl2va = (models.model("fl2va")
                               if duration_seconds > chunk_duration_seconds and not ref_only else None)
            else:
                model, model_fl2va = None, models.model("fl2va")
            model, model_fl2va = models.preview(model, unique_id), models.preview(model_fl2va, unique_id)
        if (model is None and model_fl2va is None) or clip is None or vae is None or audio_vae is None:
            raise ValueError("[StubeliusH3DirectorV2] connect 'models' (Stubelius H3 Models) "
                             "or the model/clip/vae/audio_vae sockets")
        if sampler_name not in comfy.samplers.KSampler.SAMPLERS:
            raise ValueError(f"[StubeliusH3DirectorV2] unknown sampler '{sampler_name}'")
        if scheduler not in comfy.samplers.KSampler.SCHEDULERS:
            raise ValueError(f"[StubeliusH3DirectorV2] unknown scheduler '{scheduler}'")
        n = max(1, min(4, int(seed_count)))
        try:
            hunt = _takes.hunt_request(json.loads(timeline_data or "{}"))
        except (TypeError, ValueError):
            hunt = None
        # a chunk hunt (stubelius_takes.py) brings its own count, when that chunk is in the video (Plan leaves an
        # out-of-range hunt out: the render is then the Setup's seeds, not 2-4 whole videos)
        if hunt is not None and hunt[0] < len(_bucket_segments_into_chunks({}, duration_seconds, chunk_duration_seconds)[2]):
            n = hunt[1]
        use_override = bool(prompt_override and str(prompt_override).strip())
        hybrid = (model_fl2va is not None and mode == MODE_REFERENCE
                  and duration_seconds > chunk_duration_seconds)
        upscale_methods = MuseMinimaxDirector.INPUT_TYPES()["required"]["two_stage_upscale_method"][0]
        from nodes import NODE_CLASS_MAPPINGS
        carry = ("MiniMaxH3GeneratedAVMaskedContext" in NODE_CLASS_MAPPINGS
                 and "VAEEncodeAudio" in NODE_CLASS_MAPPINGS)

        self._lora_plan = _build_lora_plan(timeline_data)
        self._lora_models = {}
        # the Models node's settings are part of every take's key (stubelius_takes.py)
        self._takes_models = _takes.bundle_key(models)
        self._takes_node = unique_id           # the window that shows this render's progress
        # Pika H3 Flex samples every chunk on its own list instead of the scheduler's
        self._manual_sigmas = FLEX_SIGMAS if setup is not None and setup.get("mode") == FLEX else None
        try:
            out = self._execute_v1(mode, model, clip, vae, audio_vae, aspect_ratio, megapixels,
                                   duration_seconds, chunk_duration_seconds, hybrid, carry, seed,
                                   use_override, steps, sampler_name, scheduler, upscale_methods,
                                   timeline_data, n, model_fl2va, prompt_override, shift_video, shift_audio,
                                   ref_image_size)
        except BaseException:
            _hold_run_models(model, model_fl2va)
            raise
        finally:
            self._lora_plan, self._lora_models, self._takes_models = {}, {}, None
            self._manual_sigmas = None
        out[0], out[1] = out[4], out[5]
        plan = getattr(self, "_takes_plan", None)
        takes = {
            "count": n, "prompt": out[2], "ref_images": out[3],
            "images": [out[4], out[6], out[8], out[10]], "audio": [out[5], out[7], out[9], out[11]],
            "latents": [out[12], out[13], out[14], out[15]],
            "kind": "ref" if (mode == MODE_REFERENCE and model is not None) else "fl2va",
            # per-chunk takes (stubelius_takes.py): every candidate's seed for each chunk it rendered, and
            # whether this is the video up to one chunk only (render_until, a chunk hunt): the Finish waits
            "chunk_seeds": list(getattr(self, "_takes_seeds", None) or [])[:n],
            "seconds": list(getattr(self, "_takes_times", None) or [])[:n],
            "takes_id": plan.takes_id if plan is not None else None,
            "hunt_chunk": plan.hunt if plan is not None else None,
            "partial": ({"chunks": plan.last + 1, "of": plan.num_chunks, "hunt": plan.hunt}
                        if plan is not None and plan.partial else None),
        }
        return tuple(out) + (takes,)

    def _execute_v1(self, mode, model, clip, vae, audio_vae, aspect_ratio, megapixels,
                    duration_seconds, chunk_duration_seconds, hybrid, carry, seed, use_override,
                    steps, sampler_name, scheduler, upscale_methods, timeline_data, n,
                    model_fl2va, prompt_override, shift_video=SHIFT_VIDEO, shift_audio=SHIFT_AUDIO,
                    ref_image_size="match"):
        return list(self.execute(
            mode=mode, model=model, clip=clip, vae=vae, audio_vae=audio_vae,
            aspect_ratio=aspect_ratio, megapixels=megapixels, multiple=32, resize_method="crop",
            duration_seconds=duration_seconds, chunk_duration_seconds=chunk_duration_seconds,
            ref_image_size=ref_image_size, hybrid_continuation=hybrid, seam_interpolation_frames=2,
            vae_reencode_carry_test=carry, vae_reencode_carry_length=39,
            seed=seed, seed_hunt=False, use_prompt_override=use_override,
            steps=steps, sampler_name=sampler_name, scheduler=scheduler,
            two_stage_sampling=False, two_stage_first_pass_steps=2, two_stage_upscale_factor=1.5,
            two_stage_upscale_method=upscale_methods[0], two_stage_seed_hunt_latent_only=False,
            shift_video=shift_video, shift_audio=shift_audio, timeline_data=timeline_data,
            candidate_2=n >= 2, candidate_3=n >= 3, candidate_4=n >= 4,
            model_fl2va=model_fl2va, prompt_override=prompt_override,
        ))

    def _chunk_model(self, chunk_idx, model):
        rows = getattr(self, "_lora_plan", {}).get(chunk_idx)
        if not rows:
            log.info("[StubeliusH3DirectorV2] chunk %d: LoRAs = none (global chain only)", chunk_idx + 1)
            return model
        key = (chunk_idx, id(model))
        if key not in self._lora_models:
            patched = model
            for _, path, strength in rows:
                patched, _ = comfy.sd.load_lora_for_models(patched, None, _lora_state_dict(path), strength, 0)
            self._lora_models[key] = patched
            log.info("[StubeliusH3DirectorV2] chunk %d: LoRAs = %s (sum %.2f)", chunk_idx + 1,
                     ", ".join(f"{os.path.basename(n)}@{s:.2f}" for n, _, s in rows),
                     sum(abs(s) for _, _, s in rows))
        return self._lora_models[key]

    def _chunk_loras(self, chunk_idx):
        return list(getattr(self, "_lora_plan", {}).get(chunk_idx) or [])


class StubeliusH3RefineV2(MuseMinimaxRefine):
    @classmethod
    def INPUT_TYPES(cls):
        base = MuseMinimaxRefine.INPUT_TYPES()
        req = base["required"]
        return {
            "required": {
                "model": req["model"], "clip": req["clip"], "vae": req["vae"], "audio_vae": req["audio_vae"],
                "prompt": ("STRING", {"forceInput": True,
                    "tooltip": "The Director's compiled_prompt."}),
                "candidate": ("INT", {"forceInput": True, "default": 1, "min": 1, "max": 4,
                    "tooltip": "Which candidate to polish (the workflow's WINNER)."}),
                "upscale_method": (req["two_stage_upscale_method"][0],
                    {"default": req["two_stage_upscale_method"][0][0]}),
                "polish_strength": ("FLOAT", {"default": 0.3, "min": 0.05, "max": 1.0, "step": 0.05,
                    "tooltip": "How much of the take gets re-rendered at the higher resolution. "
                               "0.3 stays faithful; 0.45-0.55 is cleaner but freer."}),
                "polish_steps": ("INT", {"default": 12, "min": 1, "max": 100}),
            },
            "optional": {
                **{k: base["optional"][k] for k in
                   ("candidate_1_latent", "candidate_2_latent", "candidate_3_latent",
                    "candidate_4_latent", "ref_images")},
                "polish_scale": ("FLOAT", {"default": 2.0, "min": 1.25, "max": 2.0, "step": 0.25, "tooltip":
                    "How much bigger than the take the polish renders. 1.5 is about 3x faster per step "
                    "than 2 and leaves the rest of the way to an upscaler; with the learned method it "
                    "needs zhangccccc's H3 latent upscaler, without which 2 is used."}),
            },
        }

    FUNCTION = "execute_v2"
    CATEGORY = "Stubelius"

    @compiler_paused
    def execute_v2(self, model, clip, vae, audio_vae, prompt, candidate, upscale_method,
                   polish_strength, polish_steps, candidate_1_latent=None, candidate_2_latent=None,
                   candidate_3_latent=None, candidate_4_latent=None, ref_images=None, polish_scale=2.0):
        from .stubelius_polish import chunks_of, polish_tokens, save_vram
        picked = (candidate_1_latent, candidate_2_latent, candidate_3_latent,
                  candidate_4_latent)[max(1, min(4, int(candidate))) - 1]
        if len(chunks_of(picked)) > 1:
            # this node would polish the take's last chunk and return that as the whole video
            raise RuntimeError(
                f"[StubeliusH3RefineV2] this take has {len(chunks_of(picked))} chunks. Each chunk is polished with "
                "the checkpoint that made it and this node has one model input: send the take to "
                "Stubelius H3 Finish in Quality mode, which polishes all of them.")
        from .muse_minimax_refine import effective_polish_scale
        scale = effective_polish_scale(upscale_method, polish_scale if polish_scale is not None else 2.0,
                                       "[StubeliusH3RefineV2]")
        if isinstance(picked, dict) and "samples" in picked:
            # a 10 s take polished for 2K doesn't fit a 32 GB card without them
            model = save_vram(model, polish_tokens(picked, scale))
        return self.execute(
            model=model, clip=clip, vae=vae, audio_vae=audio_vae, prompt=prompt,
            candidate=max(1, min(4, int(candidate))), ref_image_size="match",
            seed=0, steps=8, two_stage_first_pass_steps=2, sampler_name="euler", scheduler="beta",
            two_stage_upscale_factor=scale, two_stage_upscale_method=upscale_method,
            sync_from_director=True, audio_mode="keep candidate audio (locked)",
            refine_denoise=polish_strength, polish_steps=polish_steps,
            two_stage_strategy="complete then polish (stubelius)",
            candidate_1_latent=candidate_1_latent, candidate_2_latent=candidate_2_latent,
            candidate_3_latent=candidate_3_latent, candidate_4_latent=candidate_4_latent,
            ref_images=ref_images,
        )


NODE_CLASS_MAPPINGS = {
    "StubeliusH3DirectorV2": StubeliusH3DirectorV2,
    "StubeliusH3RefineV2": StubeliusH3RefineV2,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "StubeliusH3DirectorV2": "Stubelius H3 Director V2",
    "StubeliusH3RefineV2": "Stubelius H3 Refine V2",
}
