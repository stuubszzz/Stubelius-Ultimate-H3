# Stubelius Ultimate H3 · RefMix: a whole cast in one file, called by label in the shots
"""RefMix: characters, their looks, locations and items (and each character's voice) in ONE file. A shot names them
by label, `@Mira` or `@Mira.office`, `@Cafe`, and the Director turns that into H3's own grammar: the character
becomes a `<Subject N>` citing its pictures, the look is the outfit that subject wears, a location or an item is a
`<Picture N>` the shot names, and a character's voice is the voice-timbre reference for that subject (S1).

Each chunk only spends H3's 9 picture slots on what its shots name, so chunk 2 can put Mira in another look from
the same file. A character whose look changes from one chunk to the next starts a new shot there: a continued shot
carries its last frame, and the clothes with it (measured 2 Dec: 0/3 outfits changed on a continued shot, 3/3 on a
new one).

What the 2 Dec test also says, and why the file is shaped like this: a character's own pictures should show the
person, not a fixed outfit (face and head-and-shoulders work best). When every picture of the character wears the
same coat, a look only lands about one time in three.

File: a .safetensors in a refmods folder (next to the RefMods; it has no `refmod_meta`, so the other packs and the
RefMod list leave it alone). Header key `stubelius_refmix`:
    {"kind": "refmix", "version": 1, "name": ..., "entries": [
        {"id": "mira", "label": "Mira", "role": "character", "description": ..., "pictures": T, "size": [w, h],
         "default_look": "office", "voice": {"sample_rate": 44100, "seconds": 9.5} | null},
        {"id": "mira.office", "label": "office", "role": "look", "of": "mira", "description": ..., ...},
        {"id": "cafe", "label": "Cafe", "role": "location", ...}, {"id": "sword", "label": "Sword", "role": "item"}]}
Tensors per entry i: `e{i}.latent` [1, 24, T, h/16, w/16] fp16 (H3's video VAE), `e{i}.pixels` [T, h, w, 3] uint8
(what the text encoder is shown), `e{i}.voice` [2, samples] float32 when the character has a voice.

timeline_data["refmix"] = ["<name in a refmods folder>", ...]   (labels are looked up in every file listed)
"""
import json
import logging
import os
import re
import tempfile
import time

import numpy as np
import torch

from . import stubelius_refmods as _refmods

log = logging.getLogger(__name__)
META_KEY = "stubelius_refmix"
ROLES = ("character", "look", "location", "item")
# what each role is to the rest of the pack (stubelius_refs.Saved / the Director's subject builder)
SAVED_ROLE = {"character": "character", "look": "outfit", "location": "location", "item": "item"}
MAX_SLOTS = 9
LABEL_RE = re.compile(r"@([A-Za-z][\w-]*)(?:\.([A-Za-z][\w-]*))?")
VOICE_RATE = 44100
MAX_VOICE_SECONDS = 15.0                  # H3 treats a reference audio as a short (2-15 s) clip


def _slug(text):
    return re.sub(r"[^a-z0-9_-]+", "", str(text).strip().lower().replace(" ", "_")) or "x"


# ----------------------------------------------------------------------------------------------- reading

def meta_of(path):
    from safetensors import safe_open
    try:
        with safe_open(path, framework="pt", device="cpu") as f:
            meta = json.loads((f.metadata() or {}).get(META_KEY, "null"))
    except Exception:
        return None
    return meta if isinstance(meta, dict) and meta.get("kind") == "refmix" else None


def find(name):
    """A RefMix file by name (in a refmods folder) or absolute path; None unless it really is one."""
    path = _refmods.find(name)
    return path if path and meta_of(path) is not None else None


def listing():
    """Every RefMix in the refmods folders, with its entries (what the Director's lane and the @ list show)."""
    items, seen = [], set()
    for root in _refmods.roots():
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in ("graph_presets", ".git", "__pycache__")]
            for fn in sorted(filenames):
                if not fn.lower().endswith(".safetensors"):
                    continue
                path = os.path.join(dirpath, fn)
                name = os.path.relpath(path, root).replace("\\", "/")[:-len(".safetensors")]
                if name in seen:
                    continue
                meta = meta_of(path)
                if meta is None:
                    continue
                seen.add(name)
                items.append({"name": name, "title": str(meta.get("name") or name.split("/")[-1]),
                              "entries": [_public(e) for e in meta.get("entries") or []],
                              "bytes": os.path.getsize(path), "mtime": int(os.path.getmtime(path))})
    items.sort(key=lambda x: x["name"].lower())
    return items


def _public(e):
    return {k: e.get(k) for k in ("id", "label", "role", "of", "description", "pictures", "size", "default_look")} | {
        "voice": bool(e.get("voice"))}


def _index(meta, eid):
    for i, e in enumerate(meta.get("entries") or []):
        if e.get("id") == eid:
            return i, e
    return None, None


def entry_tensors(path, eid):
    """(pictures [[1,H,W,3] float 0..1, ...], latents [(latent [1,24,1,h,w], (w, h)), ...]) of one entry."""
    from safetensors import safe_open
    meta = meta_of(path) or {}
    i, e = _index(meta, eid)
    if e is None:
        return [], []
    with safe_open(path, framework="pt", device="cpu") as f:
        keys = set(f.keys())
        if f"e{i}.latent" not in keys or f"e{i}.pixels" not in keys:
            return [], []
        latent = f.get_tensor(f"e{i}.latent").float()
        pix = f.get_tensor(f"e{i}.pixels")
    pictures = [pix[j:j + 1].float().div(255.0).clamp(0, 1) for j in range(pix.shape[0])]
    size = (int(pix.shape[2]), int(pix.shape[1]))
    latents = [(latent[:, :, j:j + 1].contiguous(), size) for j in range(latent.shape[2])]
    return pictures, latents


def voice(path, eid):
    """A character's voice as an AUDIO dict (H3's ref_audios input), or None."""
    from safetensors import safe_open
    meta = meta_of(path) or {}
    i, e = _index(meta, eid)
    if e is None or not e.get("voice"):
        return None
    with safe_open(path, framework="pt", device="cpu") as f:
        if f"e{i}.voice" not in set(f.keys()):
            return None
        wave = f.get_tensor(f"e{i}.voice").float()
    return {"waveform": wave.unsqueeze(0), "sample_rate": int(e["voice"].get("sample_rate") or VOICE_RATE)}


# ------------------------------------------------------------------------------------- labels in the shots

def labels_in(segments):
    """Every @label in a chunk's shots, in the order they first appear: [(text, name, look or None), ...]."""
    out, seen = [], set()
    for seg in segments or []:
        for m in LABEL_RE.finditer(str(seg.get("prompt") or "")):
            if m.group(0) not in seen:
                seen.add(m.group(0))
                out.append((m.group(0), m.group(1), m.group(2)))
    return out


class Cast:
    """The RefMix files a timeline lists, looked up by label (case does not matter)."""

    def __init__(self, names):
        self.files = []                       # [(path, meta)]
        for name in names or []:
            path = find(name)
            if path is None:
                log.warning("[StubeliusRefMix] no RefMix file '%s'", name)
                continue
            self.files.append((path, meta_of(path)))

    def __bool__(self):
        return bool(self.files)

    def lookup(self, name, look=None):
        """(path, entry, look entry or None) for @name / @name.look; (None, None, None) when nothing matches."""
        for path, meta in self.files:
            entries = meta.get("entries") or []
            top = next((e for e in entries if e.get("role") != "look"
                        and _slug(e.get("label")) == _slug(name)), None)
            if top is None:
                continue
            if top.get("role") != "character":
                return path, top, None
            want = look or top.get("default_look")
            le = None
            if want:
                le = next((e for e in entries if e.get("role") == "look" and e.get("of") == top.get("id")
                           and _slug(e.get("label")) == _slug(want)), None)
                if le is None and look:
                    log.warning("[StubeliusRefMix] @%s has no look '%s': the character's own pictures only",
                                name, look)
            return path, top, le
        return None, None, None

    def plan(self, segments, room=MAX_SLOTS):
        """What a chunk uses: Saved-style entries (characters first, then looks, locations, items), each with its
        share of the `room` picture slots, plus the label each one answers to and the voices to send.
        Looks get up to 2 pictures, locations 2, items 1; the characters share what is left (at least 1 each)."""
        chars, looks, places, labels = [], [], [], {}
        for text, name, look in labels_in(segments):
            path, e, le = self.lookup(name, look)
            if e is None:
                log.warning("[StubeliusRefMix] %s isn't in the RefMix: left as written", text)
                continue
            key = f"{path}#{e['id']}"
            labels[text] = key
            row = {"refmix": path, "entry": e["id"], "file": key, "role": SAVED_ROLE[e["role"]],
                   "description": e.get("description") or "", "label": e.get("label"), "strength": 1.0}
            if e["role"] == "character":
                if not any(c["file"] == key for c in chars):
                    chars.append(row)
                if le is not None:
                    lkey = f"{path}#{le['id']}"
                    if not any(x["file"] == lkey for x in looks):
                        looks.append({"refmix": path, "entry": le["id"], "file": lkey, "role": "outfit",
                                      "description": le.get("description") or "", "label": le.get("label"),
                                      "wearer": key, "strength": 1.0})
            elif not any(p["file"] == key for p in places):
                places.append(row)
        # the picture budget: looks and places first take their small share, the characters split the rest
        meta = {f"{p}#{e.get('id')}": e for p, m in self.files for e in (m.get("entries") or [])}
        left = room
        for row, cap in [(x, 2) for x in looks] + [(x, 2 if x["role"] == "location" else 1) for x in places]:
            have = int(meta.get(row["file"], {}).get("pictures") or 1)
            row["max_pictures"] = max(1, min(cap, have, left - len(chars)))
            left -= row["max_pictures"]
        for n, row in enumerate(chars):          # the first named gets the odd slot; what one can't use goes on
            share = max(1, -(-left // (len(chars) - n)))
            row["max_pictures"] = min(share, int(meta.get(row["file"], {}).get("pictures") or 1))
            left -= row["max_pictures"]
        voices = []
        for row in chars:
            path, eid = row["refmix"], row["entry"]
            sound = voice(path, eid)
            if sound is not None:
                voices.append((sound, {"retention": "reference", "for_ref": row["file"],
                                       "description": f"{row['label']}'s voice"}, None))
        return chars + looks + places, labels, voices, {c["file"]: next((x["file"] for x in looks
                                                                       if x["wearer"] == c["file"]), None)
                                                     for c in chars}


def rewrite(segments, labels, subjects, pictures, roles=None, mode_named=True, words=None):
    """The shots with every @label written out: a character becomes its `<Subject N>`, a location or an item the
    picture that shows it. Without picture slots (First/Last Frame mode) a label becomes its description (`words`:
    file key -> description), or its name when it has none."""
    by_key = {}
    for text, key in labels.items():
        if mode_named and key in subjects:
            by_key[text] = f"<Subject {subjects[key]}>"
        elif mode_named and key in pictures and pictures[key]:
            tags = " and ".join(f"`<Picture {n}>`" for n in pictures[key])
            by_key[text] = (f"the place shown in {tags}" if (roles or {}).get(key) == "location"
                            else f"the object shown in {tags}")
        elif (words or {}).get(key):
            by_key[text] = str(words[key]).strip()
        else:
            by_key[text] = None
    out = []
    for seg in segments or []:
        seg = dict(seg)
        text = str(seg.get("prompt") or "")
        for label in sorted(by_key, key=len, reverse=True):    # @Mira.office before @Mira
            if by_key[label]:
                text = text.replace(label, by_key[label])
            else:
                text = text.replace(label, label[1:].split(".")[0])
        seg["prompt"] = text
        out.append(seg)
    return out


SUBJECT_RE = re.compile(r"<Subject (\d+)>")
_QUOTE_RE = re.compile(r'"[^"]*"')


def speakers(segments, subjects, skip=None):
    """Who says each line, for a chunk whose shots are already rewritten (`<Subject N>` in place of each @label).
    `subjects` = the subject numbers that are RefMix characters. A quoted line belongs to the nearest RefMix character
    written before it in the same shot, else to the first one written after it; with one RefMix character in the
    chunk, every line is theirs. `skip(seg)` = True for a shot whose lines already belong to a Ref 1-9 speaker.
    Returns the speaking subject numbers in the order they first speak."""
    subjects = set(subjects or ())
    order = []
    if not subjects:
        return order
    for seg in segments or []:
        text = str(seg.get("prompt") or "")
        if not text.strip() or (skip and skip(seg)):
            continue
        tags = [(m.start(), int(m.group(1))) for m in SUBJECT_RE.finditer(text) if int(m.group(1)) in subjects]
        for q in _QUOTE_RE.finditer(text):
            before = [n for at, n in tags if at < q.start()]
            after = [n for at, n in tags if at > q.end()]
            who = before[-1] if before else after[0] if after else (next(iter(subjects)) if len(subjects) == 1
                                                                    else None)
            if who is not None and who not in order:
                order.append(who)
    return order


def tag_speakers(text, s_of):
    """`<Subject N>` -> `<Subject N> (Sx)` for every RefMix speaker (`s_of`: subject number -> x), once per tag."""
    return SUBJECT_RE.sub(lambda m: m.group(0) + (f" (S{s_of[int(m.group(1))]})" if int(m.group(1)) in s_of
                                                  and not text[m.end():m.end() + 3] == " (S" else ""), text)


def words(rows, looks):
    """Each label's description, a character's with the look it wears: what First/Last Frame mode writes instead."""
    desc = {r["file"]: str(r.get("description") or "").strip() for r in rows}
    out = {}
    for r in rows:
        text = desc[r["file"]]
        look = looks.get(r["file"])
        if text and look and desc.get(look):
            text = f"{text}, wearing {desc[look]}"
        out[r["file"]] = text
    return out


# ----------------------------------------------------------------------------------------------- making one

def make(vae, spec, name, megapixels=0.5, root=None):
    """Write a RefMix. spec = {"entries": [{"label", "role", "of" (a look: its character's label), "description",
    "pictures": [[1,H,W,3] 0..1, ...] or "keep": (path, id) to copy an entry from an existing RefMix without
    encoding it again, "voice": AUDIO dict or None, "default_look": label}]}. Returns (path, info)."""
    entries, tensors = [], {}
    by_label = {}
    for raw in spec.get("entries") or []:
        role = raw.get("role") if raw.get("role") in ROLES else "character"
        label = str(raw.get("label") or "").strip()
        if not label:
            raise ValueError("RefMix: every entry needs a label")
        if role == "look":
            owner = by_label.get(_slug(raw.get("of")))
            if owner is None:
                raise ValueError(f"RefMix: look '{label}' needs its character before it (of: '{raw.get('of')}')")
            eid = f"{owner['id']}.{_slug(label)}"
        else:
            eid = _slug(label)
        if any(e["id"] == eid for e in entries):
            raise ValueError(f"RefMix: two entries are called '{label}'")
        i = len(entries)
        if raw.get("keep"):
            kpath, kid = raw["keep"]
            pics, lats = entry_tensors(kpath, kid)
            if not pics:
                raise ValueError(f"RefMix: couldn't copy '{kid}' from {kpath}")
            latent = torch.cat([z for z, _ in lats], dim=2).to(torch.float16)
            pixels = torch.cat(pics, dim=0).mul(255).round().clamp(0, 255).to(torch.uint8)
            w, h = lats[0][1]
            old_voice = voice(kpath, kid) if role == "character" and raw.get("voice", "keep") == "keep" else None
        else:
            images = [im for im in (raw.get("pictures") or []) if im is not None][:_refmods.MAX_PICTURES]
            if not images:
                raise ValueError(f"RefMix: '{label}' has no pictures")
            w, h = _refmods.canvas(images[0].shape[2], images[0].shape[1], megapixels)
            lat, cov = [], []
            for im in images:
                fitted = _refmods._cover(im[:1, :, :, :3], w, h)
                with torch.no_grad():
                    lat.append(vae.encode(fitted).float().cpu())
                cov.append(fitted.float().cpu())
            latent = torch.cat(lat, dim=2).to(torch.float16).contiguous()
            pixels = torch.cat(cov, dim=0).mul(255).round().clamp(0, 255).to(torch.uint8).contiguous()
            old_voice = None
        tensors[f"e{i}.latent"] = latent.contiguous()
        tensors[f"e{i}.pixels"] = pixels.contiguous()
        sound = raw.get("voice") if isinstance(raw.get("voice"), dict) else old_voice
        vmeta = None
        if role == "character" and sound is not None:
            wave = _stereo(sound)
            tensors[f"e{i}.voice"] = wave.contiguous()
            vmeta = {"sample_rate": VOICE_RATE, "seconds": round(wave.shape[1] / VOICE_RATE, 2)}
        e = {"id": eid, "label": label, "role": role, "description": str(raw.get("description") or ""),
             "pictures": int(pixels.shape[0]), "size": [int(w), int(h)], "voice": vmeta}
        if role == "look":
            e["of"] = by_label[_slug(raw.get("of"))]["id"]
        if role == "character" and raw.get("default_look"):
            e["default_look"] = str(raw["default_look"])
        entries.append(e)
        if role != "look":
            by_label[_slug(label)] = e
    if not entries:
        raise ValueError("RefMix: nothing to save")
    name = _refmods._safe_name(name)
    path = os.path.join(root or _refmods.save_root(), *name.split("/")) + ".safetensors"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    meta = {"kind": "refmix", "version": 1, "name": name.split("/")[-1], "made": int(time.time()),
            "megapixels": float(megapixels), "entries": entries}
    from safetensors.torch import save_file
    fd, tmp = tempfile.mkstemp(prefix=".refmix-", suffix=".tmp", dir=os.path.dirname(path))
    os.close(fd)
    try:
        save_file(tensors, tmp, metadata={META_KEY: json.dumps(meta)})
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    info = {"name": name, "entries": [_public(e) for e in entries], "bytes": os.path.getsize(path)}
    log.info("[StubeliusRefMix] made %s: %s", path, ", ".join(f"{e['label']} ({e['role']}, {e['pictures']})"
                                                             for e in entries))
    return path, info


def _stereo(sound):
    """An AUDIO dict as [2, samples] at 44.1 kHz, at most 15 s."""
    wave = sound["waveform"]
    wave = wave[0] if wave.dim() == 3 else wave
    wave = wave.float()
    if wave.shape[0] == 1:
        wave = wave.repeat(2, 1)
    wave = wave[:2]
    rate = int(sound.get("sample_rate") or VOICE_RATE)
    if rate != VOICE_RATE:
        import torchaudio
        wave = torchaudio.functional.resample(wave, rate, VOICE_RATE)
    return wave[:, :int(MAX_VOICE_SECONDS * VOICE_RATE)]


def thumb(path, eid, size=160):
    """A JPEG of an entry's first picture (the editor's and the @ list's preview)."""
    from io import BytesIO
    from PIL import Image
    pics, _ = entry_tensors(path, eid)
    if not pics:
        return None
    im = Image.fromarray(pics[0][0].mul(255).round().byte().numpy())
    im.thumbnail((size, size))
    buf = BytesIO()
    im.save(buf, "JPEG", quality=85)
    return buf.getvalue()


# ----------------------------------------------------------------------------------------------- the node

class StubeliusH3RefMixMaker:
    """Make or update a RefMix: the cast in one file. The Director's RefMix editor fills `spec` and queues this."""

    @classmethod
    def INPUT_TYPES(cls):
        import folder_paths
        return {"required": {
            "video_vae": (folder_paths.get_filename_list("vae"), {"tooltip": "H3's video VAE (the Models node's)."}),
            "spec": ("STRING", {"default": "{\"entries\": []}", "multiline": True, "tooltip":
                     "JSON: {entries: [{label, role (character / look / location / item), of (a look's character), "
                     "description, pictures: [files in the input folder], voice: a file in the input folder, "
                     "default_look, keep: [refmix name, entry id]}]}"}),
            "name": ("STRING", {"default": "my cast"}),
            "megapixels": ("FLOAT", {"default": 0.5, "min": 0.25, "max": 2.0, "step": 0.05, "tooltip":
                           "Size each picture is saved at. Setup's Reference pictures: Large uses up to this size."}),
        }}

    RETURN_TYPES = ()
    FUNCTION = "run"
    CATEGORY = "Stubelius"
    OUTPUT_NODE = True

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    def run(self, video_vae, spec, name, megapixels):
        import comfy.sd
        import comfy.utils
        import folder_paths
        from PIL import Image, ImageOps
        data = json.loads(spec or "{}")
        top = os.path.abspath(folder_paths.get_input_directory())

        def picture(rel):
            p = os.path.abspath(os.path.join(top, str(rel)))
            if not _refmods._inside(p, top) or not os.path.isfile(p):
                log.warning("[StubeliusRefMix] picture not found in the input folder: %s", rel)
                return None
            img = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
            return torch.from_numpy(np.asarray(img, dtype=np.float32) / 255.0)[None]

        def sound(rel):
            p = os.path.abspath(os.path.join(top, str(rel)))
            if not _refmods._inside(p, top) or not os.path.isfile(p):
                log.warning("[StubeliusRefMix] voice not found in the input folder: %s", rel)
                return None
            from .muse_minimax_director import _load_ref_audio_clip
            return _load_ref_audio_clip({"file": p})

        entries = []
        for raw in data.get("entries") or []:
            e = dict(raw)
            if e.get("keep"):
                kname, kid = e["keep"]
                kpath = find(kname)
                if kpath is None:
                    raise ValueError(f"RefMix: no RefMix '{kname}' to keep '{kid}' from")
                e["keep"] = (kpath, kid)
            else:
                e["pictures"] = [p for p in (picture(r) for r in raw.get("pictures") or []) if p is not None]
            if isinstance(raw.get("voice"), str) and raw["voice"] not in ("", "keep"):
                e["voice"] = sound(raw["voice"])
            entries.append(e)
        vae = None
        if any(not e.get("keep") for e in entries):
            sd, metadata = comfy.utils.load_torch_file(folder_paths.get_full_path_or_raise("vae", video_vae),
                                                       return_metadata=True)
            vae = comfy.sd.VAE(sd=sd, metadata=metadata)
            vae.throw_exception_if_invalid()
        path, info = make(vae, {"entries": entries}, name, megapixels)
        return {"ui": {"stubelius_refmix": [info]}}


NODE_CLASS_MAPPINGS = {"StubeliusH3RefMixMaker": StubeliusH3RefMixMaker}
NODE_DISPLAY_NAME_MAPPINGS = {"StubeliusH3RefMixMaker": "Stubelius H3 Make a RefMix (cast in one file)"}


def _routes():
    try:
        import asyncio
        from aiohttp import web
        from server import PromptServer
        routes = PromptServer.instance.routes
    except Exception:
        return

    @routes.get("/stubelius_ultimate_h3/refmix/list")
    async def _list(request):
        items = await asyncio.get_running_loop().run_in_executor(None, listing)
        return web.json_response({"items": items, "folder": _refmods.save_root()})

    @routes.get("/stubelius_ultimate_h3/refmix/thumb")
    async def _thumb(request):
        name, eid = request.query.get("name", ""), request.query.get("id", "")
        path = None if os.path.isabs(name) else find(name)
        if not path:
            return web.Response(status=404)
        data = await asyncio.get_running_loop().run_in_executor(None, thumb, path, eid)
        return web.Response(body=data, content_type="image/jpeg", headers={"Cache-Control": "max-age=300"}) \
            if data else web.Response(status=404)


_routes()
