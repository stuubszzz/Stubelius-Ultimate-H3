# Stubelius Ultimate H3 · Saved references the shots can name
"""Saved references (characters, outfits, locations, items) in H3's own reference slots.

A saved character (stubelius_refmods.py) rides H3's reference path as a latent: the picture influences the render,
but the text encoder never sees it, so the shots can't name it. That is enough for "this person", and not enough for
"this person wearing that outfit" — the outfit has to be a `<Picture N>` the shots can point at. Saved with their
pictures, our references can take those slots: one saved character plus one saved outfit, swapped without re-making
anything.

How it reaches H3 (core's MiniMaxH3ReferenceToVideo does the same two things):
  - the pictures go to the text encoder, as `minimax_ref_items`, numbered `<Picture 1>`, `<Picture 2>`, ... in slot
    order — that is what makes them nameable;
  - their latents go to the model, as the conditioning's `minimax_refs`, in the same order.
We let core's node do the first half (so the numbering, the canvas and the empty latent stay core's own, with no VAE
given) and build the second half here, where a saved reference brings its latent already encoded. A picture used at
the size it was saved at costs no VAE encode at all — not on the first chunk, not on the ones after it, not on the
next render. A picture core would resize (a reference bigger in area than the output, or 'max' sizing) is encoded
once and kept for the rest of the session.

`conditioning()` is a drop-in for the Reference-mode call: same arguments, plus `ref_latents` for the slots that
already have one. With no saved references the Director keeps calling core's node directly, so this file only runs
when there is something saved to put in a slot. The CPU suite checks the blocks built here against core's own, so
the two can't drift apart quietly.
"""
import logging
import math
import os

import torch

import node_helpers
from comfy_extras.nodes_minimax_h3 import (
    CANVAS_MULTIPLE, FPS, REF_IMAGE_SHORT_EDGE, MiniMaxH3ReferenceToVideo, _encode_ref_audio, _resize, adapt_canvas,
)

from . import stubelius_refmods as _refmods

log = logging.getLogger(__name__)
MAX_PICTURE_SLOTS = 9           # core's own limit on ref_images
_CACHE = {}                     # (pack identity, picture, width, height) -> latent, for sizes we had to encode
_CACHE_MAX = 64


def target_size(width, height, out_width, out_height, ref_image_size):
    """The size core's reference node resizes a reference picture to, by its own maths: 'match' scales down (never
    up) to the render's pixel area, 'max' to a 2048 px short edge, both rounded to 32."""
    if ref_image_size == "match":
        scale = min(1.0, math.sqrt((out_width * out_height) / (width * height)))
    else:
        scale = min(1.0, REF_IMAGE_SHORT_EDGE / min(width, height))
    return (max(CANVAS_MULTIPLE, round(width * scale / CANVAS_MULTIPLE) * CANVAS_MULTIPLE),
            max(CANVAS_MULTIPLE, round(height * scale / CANVAS_MULTIPLE) * CANVAS_MULTIPLE))


def _cache_get(key):
    return _CACHE.get(key)


def _cache_put(key, latent):
    if len(_CACHE) >= _CACHE_MAX:
        for old in list(_CACHE)[:len(_CACHE) // 2 or 1]:
            _CACHE.pop(old, None)
    _CACHE[key] = latent


def _encode_image(vae, pixels, key):
    """One picture's latent: the one kept from an earlier chunk or render, else a real encode."""
    if key is not None:
        kept = _cache_get(key)
        if kept is not None:
            return kept
    with torch.no_grad():
        z = vae.encode(pixels)
    if key is not None:
        _cache_put(key, z)
    return z


def image_blocks(vae, ref_images, out_width, out_height, ref_image_size, ref_latents=None, report=None):
    """core's image reference blocks for a slot dict, in slot order. A slot in `ref_latents` whose latent was made
    at exactly the size this render uses brings it along; everything else is encoded (and kept)."""
    out = []
    saved = ref_latents or {}
    for name, image in (ref_images or {}).items():
        if image is None:
            continue
        h, w = int(image.shape[1]), int(image.shape[2])
        ready = saved.get(name) or {}
        if ready.get("short_edge"):     # proto/refmix: this picture's own size, never up, at most core's 2048
            scale = min(1.0, min(int(ready["short_edge"]), REF_IMAGE_SHORT_EDGE) / min(w, h))
            tw = max(CANVAS_MULTIPLE, round(w * scale / CANVAS_MULTIPLE) * CANVAS_MULTIPLE)
            th = max(CANVAS_MULTIPLE, round(h * scale / CANVAS_MULTIPLE) * CANVAS_MULTIPLE)
        else:
            tw, th = target_size(w, h, out_width, out_height, ref_image_size)
        if ready.get("latent") is not None and tuple(ready.get("size") or ()) == (tw, th):
            latent = ready["latent"]
            if report is not None:
                report.append(f"{name}: {ready.get('what') or 'saved'} at {tw}x{th}, encoded when it was saved")
        else:
            key = (*ready["key"], tw, th) if ready.get("key") else None
            latent = _encode_image(vae, _resize(image[:1], tw, th, "disabled"), key)
            if report is not None and ready:
                was = "x".join(str(v) for v in (ready.get("size") or ("?", "?")))
                report.append(f"{name}: {ready.get('what') or 'saved'} encoded at {tw}x{th} (saved at {was})")
        strength = float(ready.get("strength", 1.0))
        if 0.0 < strength < 1.0:
            latent = strength * latent + (1.0 - strength) * _refmods._blur(latent)
        out.append({"kind": "image", "latent_h": th // 16, "latent_w": tw // 16, "latent": latent})
    return out


def video_blocks(vae, audio_vae, ref_videos, ref_video_audios, frame_count):
    """core's video reference blocks, same canvas and same 17n+5 trim as its own node."""
    out = []
    sounds = ref_video_audios or {}
    for name, frames in (ref_videos or {}).items():
        if frames is None:
            continue
        soundtrack = sounds.get("ref_video_audio_" + name.rsplit("_", 1)[-1])
        vh, vw = int(frames.shape[1]), int(frames.shape[2])
        cw, ch = adapt_canvas(vw, vh)
        if vw * vh < cw * ch:
            cw = max(CANVAS_MULTIPLE, round(vw / CANVAS_MULTIPLE) * CANVAS_MULTIPLE)
            ch = max(CANVAS_MULTIPLE, round(vh / CANVAS_MULTIPLE) * CANVAS_MULTIPLE)
        clip = _resize(frames, cw, ch, "disabled")
        if clip.shape[0] > frame_count:
            clip = clip[:frame_count]
        n = clip.shape[0]
        if n < 5:
            raise ValueError("MiniMax H3 reference videos need at least 5 frames (~0.2s at 24 fps)")
        while n % 17 != 5:
            n -= 1
        clip = clip[:n]
        with torch.no_grad():
            z = vae.encode(clip)
        audio_latent, ref_audio_t = (None, 0)
        if soundtrack is not None and audio_vae is not None:
            audio_latent, ref_audio_t = _encode_ref_audio(audio_vae, soundtrack)
        out.append({"kind": "video_audio" if ref_audio_t else "video",
                    "latent_t": z.shape[2], "latent_h": ch // 16, "latent_w": cw // 16,
                    "ref_audio_t": ref_audio_t, "latent": z, "audio_latent": audio_latent})
    return out


def audio_blocks(audio_vae, ref_audios):
    out = []
    for audio in (ref_audios or {}).values():
        if audio is None or audio_vae is None:
            continue
        audio_latent, ref_audio_t = _encode_ref_audio(audio_vae, audio)
        out.append({"kind": "audio", "ref_audio_t": ref_audio_t, "audio_latent": audio_latent})
    return out


def conditioning(execute_node, unpack, clip, vae, audio_vae, prompt, width, height, length, ref_image_size,
                 ref_images=None, ref_videos=None, ref_video_audios=None, ref_audios=None, ref_latents=None):
    """Reference-mode conditioning with the saved latents used where they fit: core's node builds what the text
    encoder sees (no VAE given, so it encodes nothing), the reference payload is built here in the same order."""
    out = execute_node(
        MiniMaxH3ReferenceToVideo,
        clip=clip, vae=None, audio_vae=None, prompt=prompt,
        width=width, height=height, length=length, ref_image_size=ref_image_size,
        ref_images=ref_images or None, ref_videos=ref_videos or None,
        ref_video_audios=ref_video_audios or None, ref_audios=ref_audios or None,
    )
    positive, latent = unpack(out)[:2]
    frame_count = _frames(latent, length)
    report = []
    blocks = image_blocks(vae, ref_images, width, height, ref_image_size, ref_latents, report)
    blocks += video_blocks(vae, audio_vae, ref_videos, ref_video_audios, frame_count)
    blocks += audio_blocks(audio_vae, ref_audios)
    if report:
        log.info("[StubeliusRefs] %s", "; ".join(report))
    if blocks:
        positive = node_helpers.conditioning_set_values(positive, {"minimax_refs": blocks})
    return positive, latent


def _frames(latent, length):
    """The frame count core's node settled on, read back from the latent it made (its own 17n+5 snapping)."""
    try:
        samples = latent["samples"]
        video = samples.unbind()[0] if getattr(samples, "is_nested", False) else samples
        return (int(video.shape[2]) - 2) // 5 * 17 + 5
    except Exception:
        n = max(5, int(length))
        while n % 17 != 5:
            n += 1
        return n


# ------------------------------------------------------------------- the saved references on the timeline

class Saved:
    """The saved references enabled on the timeline, split by how they can reach H3.

    `named` are the ones saved with their pictures: they take `<Picture N>` slots, so the shots can name them and a
    character can be given an outfit. `latent_only` are the older files (and the other packs'): they keep riding the
    latent path on every chunk, exactly as before.

    Picture slots exist in Reference mode only — First/Last Frame mode hands H3 its two frames and has no reference
    tags at all — so `named=False` (and a hybrid chunk inside Reference mode, through `latent_blocks()`) puts every
    saved reference back on the latent path, which works in both modes.
    """

    def __init__(self, entries, named=True, budget=True):
        self.named, self.latent_only, self.dropped = [], [], []
        for entry in entries or []:
            if not isinstance(entry, dict) or entry.get("enabled") is False or not entry.get("file"):
                continue
            if entry.get("refmix"):             # a RefMix entry (stubelius_refmix.py): its own pictures and latents
                self._add_refmix(entry, named)
                continue
            path = _refmods.find(entry.get("file"))
            if path is None:
                self.latent_only.append(entry)          # refmods logs the missing file and skips it
                continue
            meta = _refmods.meta_of(path)
            pics = _refmods.pictures(path) if named and isinstance(meta, dict) else []
            if not pics:
                self.latent_only.append(entry)
                continue
            role = _refmods.role_of(meta)
            if str(entry.get("role") or "").strip().lower() in _refmods.ROLES:
                role = str(entry["role"]).strip().lower()               # the lane can override the saved role
            try:
                refs = _refmods.read(path)
            except Exception as err:
                log.warning("[StubeliusRefs] '%s' couldn't be read (%s): left out", entry.get("file"), err)
                continue
            latents = _split(refs)
            stat = os.stat(path)
            name = str(entry.get("file"))
            self.named.append({
                "file": name, "name": name.split("/")[-1], "role": role,
                "description": str(entry.get("description") or (meta or {}).get("description") or "").strip(),
                "strength": _refmods._strength(entry),
                "pictures": pics, "latents": latents,
                "key": (os.path.abspath(path), stat.st_size, int(stat.st_mtime)),
                # proto/refmix: a short edge of its own for this pack's pictures (else the render's ref_image_size),
                # and a character pack that adds its pictures to another character's subject instead of a new one
                "short_edge": int(entry.get("ref_short_edge") or 0) or None,
                "join": str(entry.get("join") or "").strip() or None,
            })
        if budget:
            self._budget()       # Reference mode's 9 slots; fl_named shares its own room out instead

    def _add_refmix(self, entry, named):
        from . import stubelius_refmix as _refmix
        path = entry["refmix"]
        try:
            pics, latents = _refmix.entry_tensors(path, entry["entry"])
        except Exception as err:
            log.warning("[StubeliusRefs] RefMix entry %s couldn't be read (%s): left out", entry.get("file"), err)
            return
        if not pics:
            return
        cap = int(entry.get("max_pictures") or len(pics))
        pics, latents = pics[:cap], latents[:cap]
        stat = os.stat(path)
        pack = {"file": entry["file"], "name": str(entry.get("label") or entry["entry"]), "role": entry["role"],
                "description": str(entry.get("description") or "").strip(), "strength": 1.0,
                "pictures": pics, "latents": latents,
                "key": (os.path.abspath(path), stat.st_size, int(stat.st_mtime), entry["entry"]),
                "short_edge": None, "join": None, "wearer": entry.get("wearer")}
        if named:
            self.named.append(pack)
        else:       # First/Last Frame mode: the latent path, as a RefMod file without pictures rides it
            self.latent_only.append({"refmix_pack": pack})

    def _budget(self):
        """H3 takes 9 reference pictures. Characters first, then outfits, then the rest; what doesn't fit is said
        out loud rather than silently ignored."""
        order = {"character": 0, "outfit": 1, "location": 2, "item": 3}
        self.named.sort(key=lambda p: order.get(p["role"], 4))
        used, kept = 0, []
        for pack in self.named:
            room = MAX_PICTURE_SLOTS - used
            if room <= 0:
                self.dropped.append(pack["name"])
                continue
            if len(pack["pictures"]) > room:
                pack["pictures"] = pack["pictures"][:room]
                pack["latents"] = pack["latents"][:room]
                self.dropped.append(f"{pack['name']} (past its first {room} picture(s))")
            used += len(pack["pictures"])
            kept.append(pack)
        self.named = kept

    def any_named(self):
        return bool(self.named)

    def of_role(self, role):
        return [p for p in self.named if p["role"] == role]

    def slot_latents(self, slots):
        """`ref_latents` for conditioning(): which slot each saved picture ended up in, with the latent and the
        size it was encoded at. `slots` is [(slot name, pack, picture index), ...]."""
        out = {}
        for slot, pack, i in slots:
            latent, size = pack["latents"][i] if i < len(pack["latents"]) else (None, None)
            if latent is None:
                continue
            out[slot] = {"latent": latent, "size": size, "strength": pack["strength"], "short_edge": pack.get("short_edge"),
                         "key": (*pack["key"], i), "what": f"{pack['name']} ({pack['role']})"}
        return out

    def latent_blocks(self):
        """The named packs on the latent path instead of in picture slots — for a chunk with no reference tags to
        put them in (a hybrid chunk): the same blocks, by the same code, as a file saved without its pictures.
        RefMix entries (no file of their own) are made from the latents they carry."""
        files = [p for p in self.named if len(p["key"]) < 4]
        return (_refmods.blocks([{"file": p["file"], "strength": p["strength"]} for p in files])
                + refmix_blocks([p for p in self.named if len(p["key"]) >= 4]))

    def stamp(self):
        """What the takes key needs: every named pack's identity, role and strength."""
        rows = [[p["file"], p["role"], p["strength"], list(p["key"][1:])]
                + ([p.get("short_edge"), p.get("join")] if (p.get("short_edge") or p.get("join")) else [])
                + ([len(p["pictures"]), p.get("wearer")] if len(p["key"]) >= 4 else [])
                for p in self.named]
        rows += [["refmix", e["refmix_pack"]["file"], list(e["refmix_pack"]["key"][1:]), len(e["refmix_pack"]["pictures"])]
                 for e in self.latent_only if isinstance(e, dict) and "refmix_pack" in e]
        return rows


def _split(refs):
    """A file's references as one latent per picture: [(latent [1,24,1,h,w], (width, height)), ...]."""
    out = []
    for latent, meta in refs:
        if latent.dim() != 5:
            continue
        for i in range(latent.shape[2]):
            z = latent[:, :, i:i + 1].contiguous()
            out.append((z, (int(z.shape[4]) * 16, int(z.shape[3]) * 16)))
    return out


# --- First/Last Frame mode: saved references the shots can name (2026-11-25) ------------------------------------
# First/Last Frame mode hands H3 its frames and no reference tags, so a saved reference only rides the latent path
# there. With timeline_data["fl_named_refs"] the pictures saved with a reference also go to the text encoder, after
# the frames (stubelius_keyframes.conditioning extra_pictures), and the description section says what they show —
# the way core numbers Reference-mode pictures. Nothing anchors them to a frame; their latents keep riding
# minimax_refs exactly as before. Off by default: FL2VA was not trained with reference pictures in its text.

ROLE_WORDS = {
    "character": "show {d}: the same person all through the video, how they look, not frames of the video",
    "outfit": "show an outfit ({d}): clothing only, not another person",
    "location": "show the place the video is set in ({d}), seen from other angles: what the room looks like, not "
                "frames of the video",
    "item": "show an item ({d})",
}


def _spread(n, k):
    """k indices out of n, spread evenly (first and last included when k > 1)."""
    if k >= n:
        return list(range(n))
    if k == 1:
        return [0]
    return sorted({round(i * (n - 1) / (k - 1)) for i in range(k)})


def fl_named(entries, frames_in_text, max_pictures=MAX_PICTURE_SLOTS):
    """(pictures [1,H,W,3] in order, the description line, what was left out) for First/Last Frame mode.
    frames_in_text = how many frame pictures the text encoder already sees (they are <Picture 1>..<Picture N>).
    The room left is shared round-robin between the saved references (characters first, then outfits, locations,
    items), so a location still gets pictures next to two characters."""
    saved = Saved(entries, named=True, budget=False)
    order = {"character": 0, "outfit": 1, "location": 2, "item": 3}
    packs = sorted(saved.named, key=lambda p: order.get(p["role"], 4))
    room = max(0, int(max_pictures) - int(frames_in_text))
    take = [0] * len(packs)
    while room > 0 and any(take[i] < len(p["pictures"]) for i, p in enumerate(packs)):
        for i, p in enumerate(packs):
            if room > 0 and take[i] < len(p["pictures"]):
                take[i] += 1
                room -= 1
    pictures, parts, dropped = [], [], []
    number = int(frames_in_text)
    for pack, k in zip(packs, take):
        if not k:
            dropped.append(pack["name"])
            continue
        chosen = [pack["pictures"][i] for i in _spread(len(pack["pictures"]), k)]
        tags = [f"`<Picture {number + j + 1}>`" for j in range(len(chosen))]
        number += len(chosen)
        pictures += chosen
        said = tags[0] if len(tags) == 1 else ", ".join(tags[:-1]) + " and " + tags[-1]
        words = ROLE_WORDS.get(pack["role"], ROLE_WORDS["item"])
        desc = pack["description"] or pack["name"]
        parts.append(f"{said} {words.format(d=desc)}")
    line = ("Reference pictures: " + "; ".join(parts) + ".") if parts else ""
    return pictures, line, dropped


def refmix_blocks(packs):
    """Latent-path reference blocks for RefMix entries (First/Last Frame mode, a hybrid chunk): one block per entry,
    its pictures stacked as frames, as a RefMod file's latent is."""
    out = []
    for pack in packs or []:
        pack = pack.get("refmix_pack", pack)
        lats = [z for z, _ in pack.get("latents") or [] if z is not None]
        if not lats:
            continue
        latent = torch.cat(lats, dim=2)
        t, h, w = latent.shape[2], latent.shape[3], latent.shape[4]
        block = {"kind": "video" if t > 1 else "image", "latent_h": int(h), "latent_w": int(w), "latent": latent}
        if t > 1:
            block.update(latent_t=int(t), ref_audio_t=0, audio_latent=None)
        out.append(block)
    return out
