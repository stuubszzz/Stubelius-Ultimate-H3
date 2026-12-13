# Stubelius Ultimate H3

[![Watch the Ultimate H3 0.15.1 video on YouTube](docs/video-0.15.1.jpg)](https://youtu.be/Cj0ltCCZhhk)

**▶ [Watch the 0.15.1 video on YouTube](https://youtu.be/Cj0ltCCZhhk)** (9 min). Pika H3 Flex against PDMD and FastH3 Omni
in 75 clips, and the new Pika H3 Flex mode. The [0.13 video](https://youtu.be/Xeyb0Y9bvho)
(22 min) goes through all four windows, from the first setting to the finished video.

One MiniMax H3 workflow for ComfyUI, in four windows. **Setup** decides **how** the video is made
(Speed, Hybrid, Quality or PDMD, the models, the speed-ups). The **Director** holds **what the
video is**. **Seeds** plays 1–4 full seeds with sound side by side, you pick the winner, and only
the winner gets finished in **Output** (resolution, frame rate, upscaler).

![The four windows of Ultimate H3: Setup, Director, Seeds and Output](docs/ultimate-h3-0.13.jpg)

The workflow is in [`example_workflows/Stubelius_Ultimate_H3.json`](example_workflows/Stubelius_Ultimate_H3.json).
Once the pack is installed it also appears in ComfyUI under **Workflow → Browse Templates → Stubelius-Ultimate-H3**.

## What's new in 0.18.4

- **Workflow tabs keep their own look.** Switching to another workflow tab and back no longer leaves an Ultimate H3
  workflow in the plain ComfyUI look: its Theme comes back on its own.
- **No hidden window over another tab.** A Seeds window from an Ultimate H3 tab could stay over the next workflow
  you opened, invisible, and take its clicks. The windows now stay with their own workflow.
- Needs only a page reload (Ctrl+F5) after the update.

## What's new in 0.18.3

- **Trim sounds and clips on the timeline.** Drag the left or right edge of a pinned sound or clip to use only part
  of the file: a 10-second sound can play just its middle 3 seconds. The left edge keeps the rest where it is on the
  timeline. Space and the render both use only the trimmed part. A clip keeps H3's lengths (5, 22, 39 ... frames) and
  starts on its 17-frame grid. The Lip Sync recording's block (Reference mode) has the same edges for its In and Out.
- **RefMix: two characters, two voices.** Each line in quotes now belongs to the RefMix character written next to
  it (`@Tom says: "We leave tonight."`), and every speaker gets their own speaker number, tied to both their voice
  and their lines. A chunk only sends the voices of the characters who speak in it. Before, every named character's
  voice went in unmarked and H3 blended them into one.
- **FastH3 Omni works on ComfyUI 0.48.** 0.48 changed the sparse attention FastH3 Omni mode runs on, and the mode
  stopped there with an error. It now works on 0.48 and on the older versions (0.42 and newer).
- Needs a ComfyUI restart after the update (the render side changed too).

## What's new in 0.18.2

- **Space plays the sounds on the timeline in First/Last Frame mode too.** Before a render, the pinned sounds and
  the pinned clips' own sound (unless it is switched off on the clip) play together from the playhead, each at its
  place, as the render will use them. The playhead follows and stops at the end of the last sound.

## What's new in 0.18.1

- **Space plays and pauses in the Director**, like an editor's timeline. With the pointer over the Director (not
  typing in a text box), Space plays the preview video, or before a render the song on the timeline (the Lip Sync
  recording) from the playhead, with the playhead following it. A click on the time ruler moves the playhead even
  without a video.

## What's new in 0.18

- **RefMix: the whole cast in one file.** Characters, each character's looks, locations, items and a voice per
  character live in one file, and the shots call them by label: `@Mira walks into @Cafe`, `@Mira.office sits down`.
  Make one on the Director's new **RefMix** row (**+ → Make a RefMix…**); type `@` in a shot for the list
  ([RefMix](#refmix-one-file-for-the-whole-cast)).
  - **Reference mode** gives each label real picture slots: a character becomes a `<Subject N>`, a look is what that
    subject wears, a place or a thing is a picture the shot names. Each chunk only spends H3's 9 picture slots on
    what its own shots name.
  - **A different look per chunk** from the same file. A look change starts a new shot there by itself, since a
    continued shot carries its clothes.
  - **Measured** on an RTX 5090: one character with two looks, a 12 s take in two parts, 3 seeds, Reference mode.
    With face-only character pictures, the look landed 3/3 in both parts (1/3 with pictures that all wore the same
    coat), and the face held better (match 0.757 and 0.790 against 0.655 and 0.764). With the character's voice
    file the voice came out near it (pitch 108 Hz against the sample's 114 Hz; 79 Hz without it).
  - First/Last Frame mode writes each label's description into the shots and the pictures hold the likeness there.
- **Fixed: "The value for reference_pictures is not available"** when a workflow saved before 0.17.1 was opened:
  a Setup choice added since the workflow was saved now gets its default.

## What's new in 0.17.1

- **Plato's Key: a smaller text encoder in place of the 32B.** A switch in the Setup window runs Qwen3.5 9B (9.75 GB)
  or 2B (4.55 GB) through a small key, so the 27 GB encoder never loads
  ([Plato's Key](#platos-key-a-smaller-text-encoder)).
- **One character, outfits swapped.** A saved reference now keeps its pictures and says what it is (character,
  outfit, location, item): save the character once, an outfit for each look, and swap the chip
  ([One character, outfits swapped](#one-character-outfits-swapped)).
- **First/Last Frame mode can show the saved pictures to H3**: a switch in the chip's popover, off by default.
  H3 then also sees the character from every side and the room from other angles, not only the frames.
- **The 1.5x polish picks the 3D latent upscaler by its name.** The same Hugging Face repo also has a 2D model, and
  with both files in `models/latent_upscale_models` the 2D one could be handed to the 3D node. With only the 2D file
  there, a clear message says which file to get.
- **Reference pictures can stay large.** A new choice in the Setup window, Reference pictures: Render size (as
  before) or Large. Large keeps each reference picture as big as it is, up to a 2048 px short edge, in the video's
  shape: character slots, the background and saved references. It helps with small details in wide or full-body
  pictures. Every step gets slower (about 16% at 1024 px).
- **Fixed: Reference mode with saved references no longer stops** when a later chunk continues the shot in Hybrid.

## What's new in 0.17.0

- **TurboH3 mode**: thu-ml's TurboH3, the First/Last Frame model distilled as a whole to 4 steps, a checkpoint of its
  own ([TurboH3 mode](#turboh3-mode)). First/Last Frame mode only.
- **Setup shows the modes for the Director's input.** First/Last Frame lists the modes that render it (FastH3 Omni
  left out), Reference the ones that render Reference (TurboH3 left out); the Director's mode buttons follow too.
  Switching the input moves a mode that can't render it to the one used on that input last time (else PDMD), and
  switching back brings it back.
- **RTX Frame Gen** draws the in-between frames by default on new workflows: RTX Medium, RTX High for fast movement
  ([Frame generation](#frame-generation-rife-or-rtx-frame-gen)). RIFE takes over where RTX can't run.
- **Cyber yellow**, a seventh look for the windows and the canvas: black, signal yellow and cyan, cut corners,
  scanlines. Pick it under Look in the Setup window.
- **A LoRA moved to another folder is still found.** Sorting `models/loras` into subfolders no longer stops a saved
  workflow with "value not in list": the Models node's LoRA slots and the LoRAs per chunk find the file by its name.
- **The Output window says why there is no comparison.** The divider needs two videos: the finished one and the
  winning seed's preview. With one of them missing (not finished yet, no seed preview in the workflow, a file moved,
  a format the browser can't play such as ProRes) a line on the video says which, and a finished video on its own
  keeps its own label (it read "Render").

## What's new in 0.16.2

- **RelayVSR 2x and 4x, two more upscalers in the Output window** (any mode; in Quality mode they take the place of
  the polish, as Regenerate 2K does). [RelayVSR](https://github.com/kopperx/RelayVSR) upscales the take as it is: a
  Wan 2.2 model runs one step on every 15th frame, and a small decoder builds every frame from those and the take's
  own frames. Nothing is rendered again, so faces, motion and sound stay the take's. The 2x model is LightX2V's,
  tuned for MiniMax H3; 4x is the original. ComfyUI has the nodes built in from 0.45, so no other node pack is needed.
  - **Detail** under the card: how much of the detail the decoder adds is kept (1 = all of it, ComfyUI's default).
  - It runs before RIFE, on the take's own frames. Past its factor (2x from 768p to 4K) RTX VSR does the rest.
  - A long take is decoded in pieces, each piece brought to the finished size straight away. Decoded in one go, the
    498 frames of an 18 s take would need about 99 GB of RAM at 4x; in pieces the 18 s take ran at a 39 GB RAM peak.
    The pieces give exactly the frames one decode gives (checked on the GPU at 2x and 4x).
- **Measured** on the same Quality clips at 768p as Regenerate 2K, to 2K (1440p), on an RTX 5090:
  - Time, the RelayVSR step alone: 8-12 s for a 5 s clip at 2x, 32-34 s at 4x; an 18 s take 31-34 s at 2x, 122 s
    at 4x. The Quality polish took 7.5 min for 6.6 s, Regenerate 2K Gentle 3.5 min.
  - Same face (ArcFace), measured as NVIDIA's Regenerate 2K IC was, on the same frames: RelayVSR 2x 0.97 and 0.97 on
    the two talking clips and 0.93 on the 18 s take, IC 0.97, 0.96 and 0.92. The polish kept 0.75-0.83, Gentle
    0.71-0.84. A fast face is the weak spot: the rooftop runner kept 0.72 at 2x (0.75 at 4x), IC 0.64,
    where plain RTX VSR kept 0.90. For fast action RTX VSR is the safer choice.
  - 2x gives about the polish's face detail (29 vs 28 on the café clip), 4x about Gentle's (55 vs 48). Detail 0.6
    kept the talking faces closest of the RelayVSR ways (0.98), with less new detail. RTX VSR stays the most faithful.
  - Video memory: 2x used about 10 GB (12.6 GB for the 18 s take) and ran at full speed with the card limited to
    16 GB. 4x used about 20 GB: fine at 24 GB, but under a 16 GB limit it spilled into system memory and crawled.
    RAM: 12-14 GB for a 5 s clip, 32 GB (2x) and 39 GB (4x) for the 18 s take.

## What's new in 0.16.1

- **Sound that wouldn't stop.** Pointing at a take in the Director's inspector played it, and moving away started
  the whole video, with sound, even after you had paused it. Now a take you point at plays silently unless the
  video was already playing, and moving away puts the video back where it was, paused or playing.
- **Play/pause buttons always stop.** The Seeds window's play button only checked the first seed. A seed you were
  listening to could keep looping while the button offered "play", for example when the first seed's video couldn't
  load. The Output window's button only checked the render, not the finished video you hear beside it. Both
  buttons now pause whenever anything in their window plays.
- **Videos stop with their window.** The Director preview stops when it has nothing to show (before, it played on,
  hidden, with its controls gone). The Director, Seeds and Output windows stop all their videos when their node is
  deleted or the workflow closes. A window whose node has left the graph can't play at all.

## What's new in 0.16

- **Regenerate 2K, a third upscaler in the Output window** (any mode, Hybrid too; in Quality mode it takes the place
  of the polish). NVlabs' Open-H3-Regenerate-2K refiner LoRA renders the take again at 1440p, chunk by chunk, so the
  video keeps its length and its sound. Two settings under the card:
  - **Strength:** Full (NVIDIA's own 3 steps from 0.91), Gentle (2 steps from 0.8) or Light (2 steps from 0.7). The
    lower it starts, the more of the take it keeps.
  - **LoRA:** Auto (the biggest refiner LoRA in `models/loras`), Full (8.3 GB) or Small (Kijai's rank-16 extract,
    155 MB).
- **Measured** on six Quality clips at 768p on an RTX 5090 (the finish only):
  - Full gives 2 to 2.6x the face detail of the Quality polish in about 35% less time (4.9 vs 7.5 min), but it
    redraws small things: the same-face score (ArcFace) fell to 0.71 and 0.54 where the polish kept 0.83 and 0.75,
    one runner got glasses and the gulls in a wide shot were gone.
  - Gentle stays sharper than the polish (detail 48 vs 28), keeps the face about as well (0.84) and takes half the
    time (3.6 min). Light keeps the most (0.88).
  - The small LoRA gives practically the same picture as the full one (44-47 dB against it), up to 20 s faster with
    3-5 GB less RAM. With the card limited to 16 GB: 7.7 min against 10.8.
  - For faces and characters use Gentle (or Light); Full where no small detail matters.

## What's new in 0.15.3

- **De-stutter fixes takes drawn "on twos".** H3 draws anime and 2D styles the way anime is drawn, each pose held
  for two frames, so the motion runs at 12 poses a second and looks choppy. De-stutter caught those holds only
  where things moved fast; the slow movement stayed held. A take that holds on 30% or more of its moving steps is
  now searched again down to slow movement, and the whole take moves evenly. Measured on four takes on twos: the
  held frames left after de-stutter went from 15-59% to 0-7%; takes that hold less than that are treated exactly
  as before.

## What's new in 0.15.2

- **The windows keep their size with ComfyUI's right-hand panel open.** On frontends 1.55 to 1.58 in classic mode
  (not Nodes 2.0), a click in a window selected its node, the panel listed the window as one of the node's settings,
  and the window shrank into a narrow column with an empty frame beside it. The panel now leaves the windows and the
  live preview out.

## What's new in 0.15.1

Video: [Pika H3 Flex vs PDMD and FastH3 Omni on YouTube](https://youtu.be/Cj0ltCCZhhk)

- **Pika H3 Flex mode**: Pika's tuned MiniMax H3, distilled to 6 steps, as one LoRA for each of H3's two models. The
  clearest sound of the fast modes, in about 1.5x PDMD's render time ([Pika H3 Flex mode](#pika-h3-flex-mode)).

## What's new in 0.15

Video: [FastH3 Omni vs PDMD on YouTube](https://youtu.be/k5xSKv_cNIQ)

- **FastH3 Omni mode**: FastVideo's (Hao AI Lab and Nuva Lab) 8-step distilled Reference model, with its sparse
  attention built in. Reference mode only; every chunk renders on it, so a voice clip reaches every chunk
  ([FastH3 Omni mode](#fasth3-omni-mode)).
- **The prompt override in the open**, under the Director, next to the compiled prompt: paste a whole H3 prompt of
  your own (written by an LLM, for example) and it renders as it is ([Your own prompt](#your-own-prompt)).

## What's new in 0.14

- **Flow shift** in the Setup window (video and audio): render on the shift a speed-up LoRA or checkpoint was
  trained on, for example 6 / 3 for LightX2V's 768p turbo LoRAs ([Flow shift](#flow-shift)).

## What's new in 0.13

Video walkthrough: [Ultimate H3 0.13 on YouTube](https://youtu.be/Xeyb0Y9bvho)

- **Four windows**: Setup, Director, Seeds and Output, six looks, a **How to use** window, and a short explanation
  when you hover over an option.
- **Hunt one chunk**: render a later chunk with 2, 3 or 4 seeds of its own instead of the whole video, then pick it
  in Seeds. **Retake** renders a chunk again with its own seed; the chunks before it stay, and every take is kept to
  pick back ([Takes](#takes-render-one-chunk-again)).
- **How a chunk joins the one before it**: picture and sound, the picture with fresh sound, the last frame only, or a
  **new shot** ([Videos past one chunk](#videos-past-one-chunk)).
- **Characters from many pictures** (RefMods): make one from 8 to 16 pictures and put it on every chunk —
  and save outfits the same way, to swap the look without re-making the character
  ([Characters](#characters-from-many-pictures)).
- **Output**: any frame rate from 24 to 120, the finished video against the winner in a split view with a loupe, and
  a Last frame card.

Already on an older version? [Update](#update) in place, then open the example workflow to get the windows.

## The four windows

The example lays them out left to right, each in its group. The step bar at the top of every window
jumps to the others. On the left, the **How to use** window (Stubelius H3 Guide, in the windows' look)
walks through all four; its text ships with the pack (`js/how_to_use.md`), so it updates with the nodes.
A workflow with the older How to use note gets the window in its place once, when it opens.

| Window | Node | What it holds |
|---|---|---|
| **1 Setup** | Stubelius H3 Setup | The seven modes, those that render the Director's input: Speed (≈480p, 8 steps), Hybrid (≈540p, 10 steps), Quality (≈768p, 20 steps, no speedup LoRA), PDMD (≈768p in 4 steps), FastH3 Omni (≈768p in 8 steps on its own checkpoint, Reference mode only), Pika H3 Flex (≈768p in 6 steps with its own two LoRAs), TurboH3 (≈768p in 4 steps on its own checkpoint, First/Last Frame mode only), and their fine-tuning, the flow shift included; how many seeds to compare (1–4); the models (from the Models node, each with its precision, its size and whether it's on disk); the turbo, PDMD and up to four global LoRAs (strength −9 to 9, for slider LoRAs); attention and low-VRAM switches; the video memory; the look of every window (seven themes) |
| **2 Director** | Stubelius H3 Director V2 | Reference (Omni) or First/Last Frame mode, shape, length (Extend past one chunk), chunk size, seed, **Render**. A preview of the takes, an inspector for the chunk you pick (how it joins the chunk before it, its shots, style, sound, music, **LoRAs per chunk**, its **takes**), a timeline (keyframes with up to eight **middle frames** or a **clip to continue**, shots, **sounds and clips** pinned at a second, chunks, **characters** made from many pictures) and, in Reference mode, the cast and reference clips |
| **3 Seeds** | Stubelius Seed Previews | Every seed side by side and in sync, with the Output's de-stutter, as the finished video will move. Solo a seed's sound, an A/B split, loop a chunk. Hints where a take may need a look (held frames redrawn, a nearly silent take), never a ranking. **Pick** the winner, or pick chunk by chunk |
| **4 Output** | Stubelius H3 Finish | The winner against the finished video (a divider to drag, a 2× loupe), the finish step by step, the Output node's settings: final resolution per mode (Speed up to 2K, the other modes up to 4K; exact short side, portrait too), any frame rate from 24 to 120 (above 24 RIFE or RTX Frame Gen draws the in-between frames), RTX VSR, DLSS5 + Color Lock, Regenerate 2K or RelayVSR 2x / 4x, Quality polish (1.5x or 2x), **de-stutter**, a continued clip in front of the video or not. Then the saved file with its loudness, **Open folder**, and the latest results. A change here re-runs only the finish, from cache |

Behind the windows, collapsed: **Stubelius H3 Models** and **Stubelius H3 Output** (the windows edit
them), **Stubelius Theme**, **Stubelius Live Preview** (watch the Director and the Quality polish
while they sample; the Director's preview shows it too) and the final save. Their wires aren't drawn
while they're behind a window: move a window to reach them. **Stubelius RIFE to FPS** and
**Stubelius Color Lock** convert the frame rate (keeping hard cuts clean) and restore the original
colours after DLSS5.

Each window sits on its step's panel, drawn in the workflow theme's colours and fitted to the window
as it grows; the panel's title row moves the step around. A workflow laid out before (the helper
nodes under the windows) is tidied once when it opens: the helpers go behind the windows and the
panels fit them. **Tidy the canvas** under Look in the Setup window does it again any time.

### Your own prompt

Under the Director, in the open, sit the **prompt override** and the **compiled prompt**.

- **Prompt override:** paste a whole MiniMax H3 prompt there, written by hand or by an LLM, and every chunk renders
  with exactly that text instead of the timeline's prompts. The cast, the reference clips and sounds, the sampling
  and the chunks work as usual. Leave it empty to use the Director.
- **The same text goes to every chunk,** so it suits a video of one chunk (up to 15 s) best.
- **Compiled prompt:** what the Director sent at the last render, one block per chunk under a `--- Chunk 1/2 ---`
  line. Copy a block (without that line), edit it or hand it to your LLM, and paste it into the prompt override.
- In a workflow saved before 0.15 both sit behind the Director window: move the window to reach them, or open the
  new example workflow. **Tidy the canvas** leaves them where they are in the example.

**Render, pick, finish.** **Render** in the Director renders the seeds and stops: pick one in Seeds,
then **Finish the winner** (or **Finish** in Output). A new Render drops the old pick, since the
seeds are new. With one seed, **After a render with one seed → Finish it right away** in Output
goes straight on to the finish. The Finish node's **winner** is what the windows set: 0 holds after
the seeds.

**Seed Previews** is an output node: it saves an mp4 per seed in ComfyUI's output folder under
`StubeliusH3/previews` (overwritten by the next render of the same Director).

**Workflows from before the windows** keep the Setup, Seed Previews and Finish nodes as they were,
with a **Show as window** button on each; the Director is a window everywhere. ComfyUI's own Queue
button works as before. The windows' fonts (Inter, Space Grotesk, JetBrains Mono) ship with the pack,
so the windows look the same offline and ask no other server for anything.

## Videos past one chunk

A video longer than one chunk is rendered chunk by chunk (Extend). Four things hold across the chunks.

**How a chunk joins the one before it.** Every chunk after the first has a **How it joins** setting
at the top of its inspector in the Director; the badge between two chunks on the timeline sets it
too. The first chunk has it too when the video continues a clip.

- **Picture + sound** (the default): the last 1.6 s of the chunk before, picture and sound,
  run on into this one unchanged. The smoothest join.
- **Picture, fresh sound**: the picture runs on and the sound is made fresh. Use it when a
  later chunk sounds dull or muffled: in tests the carried sound lost voices and breathing, and made
  fresh they stayed clear.
- **Last frame only**: nothing is carried over; the chunk starts from the last frame of the one
  before. In PDMD this halved the drift towards a darker, more detailed, more saturated look in
  later chunks. Motion runs on through the join less smoothly.
- **New shot**: a cut, with nothing carried over, no last frame and no smoothing at the join. A
  middle frame placed in the chunk's first half second opens the new shot. That is how to cut to a
  picture from another shot, which H3 otherwise jumps to early and then holds.

The Quality polish follows each chunk's setting.

**Lip Sync from a recording.** Set a reference audio to **Lip Sync** and the recording is the
video's sound. Every chunk is rendered against its own part of the recording, so the lips follow
it for the whole video, and the finished video plays the recording itself.

- The final sound is the recording and nothing else: no ambience or music is generated under it.
- Where the recording is over, the video is silent and the character stops talking. A later chunk
  that has a quoted line of its own in its shots is spoken by the model instead.
- **Transcribe** → **Insert as timed shots** (under the Lip Sync recording in the cast) gives each
  chunk its words with their real timings. A chunk without typed lines still follows the recording.
- A video comes out a little longer than the duration asked for, because every chunk snaps to the
  model's frame grid (a 30 s video in 10 s chunks is 31.4 s). A recording as long as the video
  therefore ends just before it does.
- Needs a current ComfyUI (developed on 0.37). On a ComfyUI whose MiniMax H3 model cannot hold the
  audio still, the log says so and the recording is used as a reference, as before.

**A chunk with nothing to say stays quiet.** Without a recording, a chunk that continues a talking
shot and has no quoted line in its shots is told that nobody speaks. Quote a line, or describe a
voice in a shot (she sings, the crowd cheers, heavy breathing), and it is left alone. A talking
shot is one with a quoted line or words like *says* or *whispers* in an earlier chunk, or the clip
the video continues. In a video where nobody talks, no chunk is told this, so breathing and other
voice sounds carry on into the next chunk.

**Quality polish.** Quality at 1080p and up renders the take again, bigger, and the upscaler
takes it the rest of the way to 2K or 4K. **Scale** under Quality polish in the Output window sets
how much bigger: 1.5x (the default) or 2x. Every chunk is polished with the checkpoint that made it
and joined as the Director joined the originals. The polished video has the same length and the
same sound as the take it came from.

- **1.5x** renders about 1152p from the Quality preset, enough for 1080p. It uses zhangccccc's
  H3 latent upscaler, which builds the 1.5x latent directly
  ([nodes](https://github.com/LBH-123-AI/Comfyui_Minimax_h3_latent_Upscaler),
  [model](https://huggingface.co/zhangccccc/Minimax_h3_latent_Upscaler)). Without it the polish
  runs at 2x and the log says so. On an RTX 5090 at the Quality preset a 1.5x step takes 38 s for
  a 6.6 s chunk (106 s at 2x), 77 s for a 10 s chunk and 110 s for a 10 s chunk that continues a
  video.
- **2x** renders about 1536p. Use it for a take rendered smaller than the Quality preset, or to
  polish 2K itself. It is heavy: on a 32 GB card at the Quality preset it fits chunks up to 8 s,
  or 10 s for a video's first chunk (one that continues a video also re-renders the frames it
  carries over). A longer chunk spills out of the card and takes hours. A 2x step takes 2 to 4
  minutes.

**Regenerate 2K.** The third upscaler in the Output window, in any mode: the take rendered again at
1440p by NVlabs' [Open-H3-Regenerate-2K](https://nvlabs.github.io/Sana/Open-H3-Regenerate-2K/)
refiner LoRA, in place of the Quality polish. Its recipe: the take's latent made 2K by zhangccccc's
H3 latent upscaler, then Euler steps at CFG 1 with the LoRA on top of the checkpoint and LoRAs that
made each chunk: three from sigma 0.91 at Full strength, two from 0.8 at Gentle, two from 0.7 at
Light. Chunk by chunk like the polish, so the video keeps its length and its sound. 1080p is the
1440p fitted down; 4K is RTX VSR from 1440p. The LoRA goes anywhere in `models/loras`: the full one
([8.3 GB](https://huggingface.co/Efficient-Large-Model/Open-H3-Regenerate-2K-LoRA), NVlabs) or Kijai's
small rank-16 extract
([155 MB](https://huggingface.co/Kijai/MiniMax-H3-experimental/blob/main/loras/minimax_h3_open_regenerate_2k_refiner_rank_16_bf16.safetensors)),
which gives practically the same picture. Both are under the MiniMax H3 Community License, like H3
itself.

**RelayVSR 2x / 4x.** The fourth and fifth upscalers, in any mode: the take upscaled as it is by
[RelayVSR](https://github.com/kopperx/RelayVSR), also in place of the Quality polish. ComfyUI's own recipe (its RelayVSR
template): RelayVSR Conditioning, one sampler step at CFG 1 (euler, simple), VSR Decode with the Flash decoder of the
same factor. It runs before RIFE; the result is fitted to the size, and past the factor RTX VSR does the rest. The files
are [Comfy-Org/RelayVSR](https://huggingface.co/Comfy-Org/RelayVSR) (Apache-2.0): the model in
`models/diffusion_models`, its decoder in `models/vae`, found by name. ComfyUI 0.45 or newer.

The polish runs 12 steps by default. A large polish turns on KJNodes' low-VRAM patches
by itself (ComfyUI-KJNodes 1.5.1 or newer); they give the same picture. The polished video ends up
in memory uncompressed: about 11 GB for every 10 s at 2x from the Quality preset, about 6 GB at
1.5x. Long takes need a lot of RAM.

## Takes: render one chunk again

Every chunk the Director renders is kept as a take. A take is found by what made it: the chunk's
prompt, pictures, sounds, settings, models and LoRAs, its seed and, when it starts from the chunk
before it, that chunk's take. When a chunk would come out the same, its take is loaded instead and
nothing is sampled.

In the Director, pick a chunk (on the timeline, or with the arrows in its inspector):

- **Retake** gives the chunk a new seed of its own and renders the video up to it. The chunks before
  it come from their takes; the chunks after it render again with the next **Render**.
- **Takes**, under it, are that chunk's kept takes. Point at one to play it in the preview; click it
  to pick it back (its seed again). It is loaded, and so are the chunks after it that were rendered
  after it. **back to the Director's seed** drops the chunk's own seed.
- **Hunt**: 2, 3 or 4 candidates (the arrow beside the button picks how many, the button repeats it)
  that differ in that chunk alone, each the video up to it. The chunks before it render once. Pick one
  in Seeds (**Pick by chunk**): its seed becomes the chunk's own. Then hunt the next chunk on top of
  it (the Hunt there has the same arrow and the same count), or **Render the rest**.
- **Seeds to compare** in Setup with every chunk on its own seed (after picks): the first seed is the
  video as picked and the others try new seeds for the last chunk, so each seed is a different video.
- **Render to chunk N** (next to Render, with a chunk before the last picked) works on the start of
  a long video first. The Finish waits for the whole video.
- **Stop** keeps the chunks it finished: the next Render picks up where it stopped.
- **Takes kept** at the bottom of the Director shows the folder's size; click it to clear every take.
- A **new shot** in First/Last Frame mode doesn't start from the chunk before it, so retaking that
  chunk keeps the new shot. In Reference mode a new shot still hears the end of the chunk before it,
  so it renders again.
- Candidates share the chunks that have a seed of their own and vary the rest, as seeds always did.

By default every chunk renders with the Director's seed: a different seed at a join can change the
fine grain from one chunk to the next. If a retake shows that at its join, retake it again or pick
the take before.

Takes need the Models node (with plain model sockets nothing is kept on disk). They live in
ComfyUI's output folder under `StubeliusH3/takes`, roughly 60-120 MB for a 10 s chunk. The folder
holds at most 20 GB, and the takes used longest ago are removed first; set `STUBELIUS_TAKES_GB` to
change that (0 keeps none). The frames are kept lossless at 8 bits a channel, so a loaded take
matches the render to the last 8-bit step, and its sound is the same to the sample. Only the two frames
blended at a join are drawn again from the stored frames, a few levels off at most.

Measured on an RTX 5090: a 12 s video in two Speed chunks took 121 s to render and 6.5 s from its
takes; retaking its second chunk took 54 s.

For scripts, in `timeline_data`: `takes_id` (keep takes on disk and report them for this node),
`chunks[i].seed`, `render_until` (a chunk index from 0) and `hunt_chunk` (`{"chunk": i, "count": 4}`).

## Middle frames

In **First/Last Frame** mode the video can pass through up to eight **middle frames** on its way from
the first frame to the last.

- Drop pictures on the **Keyframes** lane of the Director's timeline, where they land at that second,
  or click **+** on the lane to add one at the playhead. Drag a middle frame along the lane to change
  when the video reaches it; click it for another picture, to type its second, or to remove it. A
  picture dropped on a middle frame swaps the picture and keeps its time.
- Middle frames stay half a second apart, and half a second from the first and the last frame. A
  shot's edge dragged close to one snaps onto it, so a shot can run from one frame to the next.
- Each middle frame is pinned on its own frame with ComfyUI's **Add Guide for MiniMax H3**, as in
  ComfyUI's own multiframe template. The text encoder sees the first and the last frame, as before,
  so describe what happens on the way in the prompt.
- In a video longer than one chunk, a middle frame belongs to the chunk that renders that second.
  The Quality polish follows the take through the middle frames.
- **How many.** Each middle frame adds a little render time: eight add about a tenth. In tests every
  one landed on its own frame, also when the pictures were moved to other times than in the take
  they came from. The video follows the pictures more closely the more there are, up to about one
  every half second.
- **Fast action at the start of a chunk.** A middle frame on fast action (something racing through
  the picture) in the first half second of a chunk that continues the video can snap into place for
  one frame. Pin the moments just before and after it instead. Anywhere else, fast action pins cleanly.

## Continue a clip

In **First/Last Frame** mode the first frame on the Keyframes lane also takes a video. Drop a clip
there (or click **First frame** and pick one) and the new video starts where the clip ends: the clip's last 1.6 s of picture and sound are carried in, the
same way each chunk of a long video continues the one before it, so the motion and the sound go on
without a cut.

- The video is rendered at the clip's shape; the aspect ratio setting doesn't apply.
- The timeline and the total duration are the new part. Middle frames and a Last Frame work as
  usual, so a clip can be continued to a picture of your choice.
- **The clip it continues** in the Output window (Clip + new part, or New part only) puts the clip in
  front of the new part, as one video (its own frames, only resized), or leaves it out, to place the
  new part after the clip in an editor. Changing it re-runs only the finish.
- A clip at another frame rate is read on H3's 24 fps clock, a clip without sound is continued in
  silence, and a phone clip is turned upright.
- The Quality polish starts from the clip's frames too, so the motion runs on smoothly at the
  polished size. The clip itself is only resized (with the Output's upscaler), so from the join on
  the polished part shows more fine detail. For an even look, continue a clip at its own size, in
  the mode it was made in.

## Sounds and clips on the timeline

In **First/Last Frame** mode the **Sound** lane of the Director's timeline takes sounds and short
video clips. Drop one on it, or click **+** on the lane to pin one at the playhead, and it is pinned
at that second with ComfyUI's **Add Guide for MiniMax H3**: the video is made around it.

- **A sound** (a spoken line, a sound effect, music) plays from that second as it is. For a line,
  type the same words in the shot, in quotes, at that moment: the recording gives the words and the
  shot tells H3 that someone is talking. Without the words in the shot the lips may not follow. In our
  tests every word landed within about 40 ms of its pin and the lips followed. A sound doesn't move the
  picture on its own, though: H3 still times the action from the shot's words. For a reaction right on
  the sound, pin a middle frame of it just after (a door slam at 3.0 s, a frame of her looking back at
  3.3 s).
- **A clip** plays its own frames from that second, and its own sound unless the speaker on it is
  off. It is pinned for as many frames as H3's clip lengths allow (5, 22, 39, 56 ... frames), starts
  on H3's 17-frame grid (every 0.71 s, the lane snaps it there: between two grid points its frames
  come out grey) and stays inside its chunk. The speaker icon on a clip's block turns its sound off.
- Drag a block to move it, × removes it; up to 8. A sound may run on into the next chunk.
- The Quality polish doesn't pin them again: the take already plays them.

## Characters from many pictures

A character can be made from many pictures of it, saved once and given to every chunk of a video. The
**Characters** lane at the bottom of the Director's timeline holds them, in both modes.

- **+ → Make a character from pictures**: drop 8 to 16 pictures of one character (the face from
  different angles and in different light, nothing else in focus), name it and say in words how it
  looks. **Make** encodes the pictures with H3's video VAE (a few seconds, after a render in progress)
  and saves the character in the `refmods` folder (ComfyUI-MiniMaxH3Mod's, when that pack is installed, else
  `models/refmods` next to your `loras` folder), with a contact sheet of its pictures. **+ → Add a saved
  character** picks one from that folder; the library shows where it is.
- Click a character for its **strength** (below 100% its pictures are blurred, not hidden: a looser
  likeness), for **It is** (character, outfit, location or item — see below), to switch it off, or to
  remove it. **Add it to chunk N's first shot** types its description into that shot.
- **What it does.** The pictures ride H3's own reference path, the one a Reference (Omni) picture
  takes, in every chunk and in both modes. In First/Last Frame mode, where H3 otherwise has only the
  first and last frame and the words, a character holds the face that words alone don't. In Reference
  (Omni) mode it adds to the cast. The cast goes into the first chunk only (later chunks continue from
  the frames before them) and the character into every chunk, but in the tests below one good picture
  in the cast did as well in one chunk and nearly as well past the join, and both together didn't add
  more.
- **What it costs.** Each picture adds reference tokens to every sampling step: about 500 at 0.5 MP
  (the default) and 1,000 at 1 MP. Eight pictures made a 6 s Hybrid chunk about 15 % slower at 0.5 MP
  (7 to 8 s) and 28 to 33 % slower at 1 MP (14 to 18 s), and a PDMD chunk at 1 MP 13 % slower (render
  time, medians on an RTX 5090). 0.5 MP held the face as well as 1 MP, and better past the join.

In tests (one character from 8 pictures, a scene none of them show, a 6 s Hybrid take on each of three
seeds; the [RefMods video](https://youtu.be/oO6WgxdFJOY) shows them) each take was scored with face
recognition against other footage of the character (1.0 = the same face; the character's own footage
scores 0.85 by this measure). A score is each take's median over its frames, averaged over the seeds:

| | Score |
|---|---|
| Reference (Omni), words only | 0.34 |
| Reference (Omni), one design picture in the cast | 0.77 |
| Reference (Omni), one of the 8 pictures alone in the cast | 0.69 |
| Reference (Omni), a character (8 pictures, 0.5 MP) | 0.77 |
| Reference (Omni), a character (8 pictures, 1 MP) | 0.76 |
| Reference (Omni), a design picture + a character (1 MP) | 0.73 |
| First/Last Frame, words only | 0.23 |
| First/Last Frame, a character (1 MP) | 0.80 |

**Past one chunk.** 12 s in two 6 s chunks in First/Last Frame mode, the character described in words
in the first chunk only (the second chunk's shot just says "he"), three seeds per row:

| | Chunk 1 | Chunk 2 | Render (12 s) |
|---|---|---|---|
| Hybrid, words only | 0.25 | 0.25 | 113 s |
| Hybrid, a character (0.5 MP) | 0.81 | 0.75 | 130 s |
| Hybrid, a character (1 MP) | 0.77 | 0.70 | 149 s |
| PDMD, words only | 0.28 | 0.27 | 145 s |
| PDMD, a character (1 MP) | 0.77 | 0.76 | 164 s |

The character holds the face through the join: with it (0.5 MP) every seed's second chunk scored 0.66
to 0.80, with words alone 0.16 to 0.33. 18 s in three chunks (Hybrid): words alone 0.25, 0.25 and 0.23,
the character (0.5 MP) 0.81, 0.75 and 0.75. The spoken line came out word for word in all 30 takes with
a character (23 of 24 without).

In Reference (Omni) mode, 12 s in two chunks set up the same way (Hybrid, the character at 0.5 MP), one
design picture in the cast scored 0.74 and 0.74 (140 s), the character 0.76 and 0.76 (167 s), both together 0.67 and
0.74 (180 s): the second chunk continues from the first one's frames, and those carried the cast
picture's face as well.

### One character, outfits swapped

A saved reference now keeps the pictures it was made from, next to the latent, and says what it is for:
a **character**, an **outfit**, a **location** or an **item** (the chip's **It is** row, or the Make
dialog's). That makes the swap worth having: save the character once, save each outfit once, and change
the look by swapping one chip.

- In Reference (Omni) mode the saved pictures take H3's own `<Picture N>` slots, so the shots can name
  them. The Director writes the definitions itself: the character becomes one `<Subject N>` citing every
  picture it was saved with, and with one person and one outfit in the lane it writes "wearing the outfit
  in `<Picture N>`" into that subject's own definition. An outfit, location or item never becomes a second
  person. With two people in the lane, say in the shot who wears what.
- **It costs no second encode.** The latent saved with each picture is used as it is whenever the render
  uses that picture at the size it was saved at — on every chunk, and on the next render too. A picture
  H3 would resize (a reference larger in area than the video, or **max** reference sizing) is encoded once
  and kept for the rest of the session.
- In First/Last Frame mode a saved reference holds the likeness on the latent path, as before. Switch on
  **Show the saved pictures to H3** (click a chip; one switch for the whole video, off by default) and its pictures
  also go to the text side, after the first/last/middle frames: up to 9 pictures in all, shared in turn between the
  saved references (characters first, then outfits, locations, items; each one's pictures picked evenly from
  front to back), and the prompt gets a line saying what each picture shows (a person, an outfit, the room from
  other angles). FL2VA was not trained with reference pictures in its text, so it stays a switch. A Hybrid chunk
  never gets them.
- Files saved by an earlier version, and ones made by the other packs, have no pictures of their own: they keep
  working on the latent path in both modes. Make one again to use it as an outfit.

The files are [ComfyUI-MiniMaxH3Mod](https://github.com/Luisacaotica/ComfyUI-MiniMaxH3Mod)'s RefMods:
ones made with that pack load here, and the other way round (the pictures and the role are extra keys it
ignores). Tuned RefMods (made with shootthesound's
Fizgig) are tuned for one checkpoint; use them in the mode they were made for. For scripts, in `timeline_data`:
`refmods` (`[{"file": "<name in models/refmods, or a path>", "strength": 1.0}]`, `"enabled": false`
leaves one out, `"role": "outfit"` overrides what the file was saved as); the node
**Stubelius H3 Make a Character (RefMod)** makes one from pictures in the input folder, with a `role`.

### RefMix (one file for the whole cast)

A RefMix holds a whole cast in one file: characters, each character's looks, locations and items, and a voice
for a character. The shots call them by label.

- **Make it in the editor:** the Director's **RefMix** row, **+ → Make a RefMix…**. Give each character a label
  (`Mira`), a description in words and its pictures. Character pictures: the face and head, from a few angles,
  without a fixed outfit — the clothes come from the looks (when every picture wears the same coat, a look only
  lands about one time in three). Add looks under a character (`office`: the clothes, one or two pictures),
  then locations and items. A label starts with a letter and has only letters, digits, `_` and `-`.
- **Write @labels in the shots:** `@Mira walks into @Cafe`, `@Mira.office sits down`. Type `@` in a shot for the
  list, or click a label's chip on the RefMix row. `@Mira` alone wears her default look, if she has one.
- **One look per character per part.** A look change between two parts (chunks) starts a new shot there: a
  continued shot carries its last frame, and the clothes with it.
- **A voice per character:** add a voice file (2 to 15 s of that character talking) and the character speaks with it.
- **Reference mode** gives each label real picture slots (a character becomes a `<Subject N>`, the look is what that
  subject wears, a place or a thing is a `<Picture N>` the shot names); each chunk only spends H3's 9 slots on what
  its shots name. **First/Last Frame mode** writes each label's description into the shots instead, and the
  pictures hold the likeness.
- **Edit… on the file's chip** changes it: entries whose pictures you don't replace are copied as they are, not
  encoded again. New pictures for a character drop its saved voice: choose the voice file again.

The file is a `.safetensors` in the refmods folder, next to the RefMods. For scripts, in `timeline_data`:
`refmix` (`["<name in models/refmods>", ...]`, labels are looked up in every file listed); the node
**Stubelius H3 Make a RefMix (cast in one file)** makes one from a JSON spec.

## Voices: a recorded line, a voice sample, Lip Sync

| You have | Where it goes | What the character says |
|---|---|---|
| A recording of the exact line | First/Last Frame mode: the Sound lane, at its second (type the words in the shot too). Or Reference (Omni) mode: a reference audio set to **Lip Sync: this exact recording**, for the whole video's sound | The recording, word for word |
| A voice sample and new words | Reference (Omni) mode: the sample in **Ref Audio N** (Reference audio, under the cast) for the character in **Ref N**, set to **Voice reference: new lines, same voice**; type the new line in the shot | The shot's words, in a voice like the sample's |
| A voice sample, and the voice has to match closely | Make the line first with a voice-clone TTS (for example the LongCat AudioDiT, Fish Audio S2 or VoxCPM2 nodes), then use it as a recording (first row) | The cloned line |

- **Voice Reference reaches the first chunk only** (except in [FastH3 Omni mode](#fasth3-omni-mode), where
  every chunk renders on the Reference model). Past one chunk, a Reference (Omni) video continues on
  the First/Last Frame checkpoint (hybrid continuation, switched on by itself), which takes no audio; the
  later chunks carry the voice on from the last 1.6 s of the chunk before, not from the sample. For longer
  dialogue, clone the lines and use Lip Sync, which reaches every chunk.
- **Lip Sync or a line on the Sound lane.** Lip Sync makes the recording the video's whole sound: every
  chunk follows it and the finished video plays the file itself, with nothing generated under it.
  **Transcribe → Insert as timed shots** types its words into the shots. A line on the Sound lane is one
  sound at its second, in a video whose other sound H3 makes.

## Frame generation: RIFE or RTX Frame Gen

Above 24 fps, and for de-stutter, the in-between frames are drawn by **RIFE 4.7** or by NVIDIA's **RTX Frame Gen**
(the Video Frame Generation effect of NVIDIA's VFX SDK, in the same `nvidia-vfx` package as RTX VSR). Pick it in the
Output window under **Frame generation**: RIFE, RTX High, RTX Medium or RTX Low. A new workflow starts on RTX Medium;
use RTX High for fast movement. A workflow saved before 0.17 without the setting keeps RIFE.

- **RTX Frame Gen runs on RTX 40 series cards and newer.** Chosen anywhere else, or without `nvidia-vfx` 0.2, RIFE
  draws the frames and the log says why. The pack keeps hard cuts clean itself for both.
- **Measured** on an RTX 5090: real 24 fps clips with every 2nd (or 4th) frame left out, each drawer drawing the missing
  frames, compared with the real ones. RTX High came out as close as RIFE or closer on live action (up to 0.7 dB PSNR),
  at about RIFE's speed; RTX Medium about 1 dB closer than RIFE on a 2.5D clip; RTX Low three to four times faster
  than RIFE, a little further off. 24 to 60 fps on an 8 s clip at 1344x768: RIFE 10.7 s, RTX High 11.4 s, RTX Low 3.9 s.
- NVIDIA's models are under the NVIDIA Open Model License (commercially usable; NVIDIA claims no rights in the output).

## De-stutter

Some takes judder: the picture holds still for a frame in a steady rhythm while the rest moves, "move, move,
hold" (every third frame almost a copy of the one before, like 16 fps footage stretched to 24) or "move,
hold". It shows most in Speed mode: a 15 s Speed take measured 95 held frames, one every 3 frames, where PDMD
on the same seed had none. RIFE to a higher frame rate doesn't fix it; it only splits each jump.

**De-stutter** in the Output window finds the held frames and RIFE draws them again on the way to the next pose,
so the motion runs evenly. A held picture is one pose shown twice: it is placed halfway between its two frames
and both are drawn again. Every other frame stays as it was rendered, the length and the sound stay as they
were, and nothing is drawn across a hard cut.

- **auto** (the default) acts only on takes that judder (held frames on at least 8% of the moving steps);
  **on** takes every held frame it finds; **off** never.
- The Seeds window plays the seeds with it too, so the seed you pick looks the way it will in the finished
  video. Changing the switch re-runs only the previews and the Finish, never the seeds.
- On the Speed take above: roughness (how unevenly the picture moves from frame to frame) 0.83 before, 0.23
  after, against 0.27 for PDMD.
- **Takes "on twos"** (anime and 2D styles: H3 holds each pose for two frames, like anime): when a take holds on
  30% or more of its moving steps, the slow movement is searched too, so slow parts don't stay choppy. On a
  take that held 90% of its moving steps: 59% still held with the fast parts only, none with the slow ones too.

## Jagged or smeared motion

- **Judder** (a held frame every second or third frame): Speed mode's takes do it most, and anime or 2D styles in
  any mode (H3 draws them on twos, like anime). **de-stutter**
  (above, auto by default) fixes the rhythm, and PDMD renders much smoother in the first place. A higher frame rate
  alone doesn't fix it.
- **Fast, small motion smears** (fingers, hands): render in PDMD instead of Speed. At Speed's ≈480p a
  finger is a few pixels wide; PDMD renders ≈768p in 4 steps and fixes most of it.
- **Jerky after pinning a line**, things to check: the shot has the line's exact words and keeps the action
  light while the character speaks; the line stays inside one chunk; the recording has no hard cuts, long
  pauses or clipping (short fades, peaks around -3 dBFS). And try two or three seeds: any pin changes the
  whole take, so the same seed with a pin is a different take.

## PDMD mode

**PDMD** renders at the Quality size (≈768p) in 4 steps, with the 4-step LoRA from
[PDMD](https://pdmd2026.github.io/) (Projected Distribution Matching Distillation, Apache-2.0), and the
Output upscaler takes it to 1080p, 2K or 4K. There is no polish in this mode.

Put PDMD's LoRA in `models/loras` as it is published: `lora_model_0.safetensors` from
[pdmd2026/pdmd_4NFE_lora](https://huggingface.co/pdmd2026/pdmd_4NFE_lora) (1.4 GB), under any name,
for example `pdmd_4nfe_lora.safetensors`. Pick it as the **PDMD 4-step LoRA** in the Setup window; in
PDMD mode it takes the place of the speedup LoRA. The file uses Diffusers' names for H3's layers, which ComfyUI's
LoRA loader doesn't know, so the pack converts it when it loads it (any H3 LoRA saved that way works in
the LoRA slots now).

Measured on an RTX 5090, 6.6 s clips at 1344x768 finished to 2K with DLSS5 + Color Lock: PDMD 100 s
(67 s of it the 4-step render), Hybrid 85-99 s (at half the pixels), Quality with its 1.5x polish
715-800 s.

## FastH3 Omni mode

**FastH3 Omni** renders on [FastH3 Omni](https://huggingface.co/FastVideo/FastH3-Omni-Comfy), FastVideo's (Hao AI Lab and
Nuva Lab) MiniMax H3 Reference model distilled to 8 steps: a checkpoint of its own, so no speedup LoRA goes on top.
It renders at the Quality size (≈768p), and the Output upscaler takes it to 1080p, 2K or 4K. There is no polish in
this mode.

- **Reference mode only.** FastH3 Omni has no first or last frame, so the Director tells you to switch to Reference
  (or pick another mode for First/Last Frame).
- **Every chunk renders on it.** Past one chunk the video continues in Reference mode, from the last frame and the
  sound of the chunk before, instead of switching to the First/Last model. So a voice clip reaches every chunk:
  in 24 s videos made of two chunks (3 seeds), the second chunk's voice matched the clip at 0.88, against 0.75 in
  PDMD mode, whose later chunks run on the First/Last model, which takes no voice clip.
- **Its sparse attention is built in.** The checkpoint is trained with VSA (video sparse attention, 10 %), which its
  template says it must run with; the mode applies it the same way. Sage attention, low-VRAM attention and chunked
  feed-forward replace the attention it sits in, so this mode leaves them out.
- **Setup:** download `fasth3_omniref_8step_pruned_int8_convrot.safetensors` (22.2 GB) from
  [FastVideo/FastH3-Omni-Comfy](https://huggingface.co/FastVideo/FastH3-Omni-Comfy) into `models/diffusion_models` and
  pick it as the **FastH3 Omni** model in the Setup window. It needs ComfyUI 0.42 or newer.

Measured on an RTX 5090 against PDMD in Reference mode (1344x768, 8 shots, 3 seeds each, the same prompts, pictures
and seeds): about 1.3x PDMD's render time for a 5 s clip, about the same
at 10 s, and about 10 % faster at 15 s. Every line was spoken word for word in both (30 of 30). PDMD kept a
character's face a little closer (face match 0.74 against 0.71); a voice clip was followed as closely (0.94 and
0.95). FastH3 Omni held still frames (a stutter) in 2 of 21 takes, PDMD in 8, most of all in fast motion. Without
its sparse attention the same clips took about 1.8x PDMD's time.

## Pika H3 Flex mode

**Pika H3 Flex** renders with [Pika H3 Flex](https://huggingface.co/Comfy-Org/MiniMax-H3/tree/main/loras), Pika's
MiniMax H3: fine-tuned, distilled to 6 steps and tuned further for picture and sound, all in one LoRA for each of H3's
two models. It takes the turbo LoRA's place, at the Quality size (≈768p), and the Output upscaler takes it to 1080p, 2K
or 4K. There is no polish in this mode.

- **The clearest sound of the fast modes, by ear,** with a picture close behind them. It takes longer than PDMD or
  FastH3 Omni and moves more calmly, so it suits speech more than action.
- **Reference and First/Last Frame both work,** each on its own file. The two files have the same keys and different
  weights, so the mode stops if they are swapped.
- **A Reference video stays in Reference past one chunk,** from the last frame and the sound of the chunk before, so a
  voice clip reaches every chunk, as in FastH3 Omni mode.
- **Its settings are fixed:** LCM on its own list of 6 steps, its LoRAs at full strength, H3's 12 / 3. The window locks
  them. The size and the seeds stay yours, and the turbo LoRA isn't used.
- **Setup:** download `pika_h3_flex_ref2va_v1_bf16.safetensors` and `pika_h3_flex_fl2va_v1_bf16.safetensors` (1.96 GB
  each) from [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3/tree/main/loras) into `models/loras`.
  The Setup window finds them by name; pick them under Models if you renamed them.

Measured on an RTX 5090 in Reference mode, against PDMD and FastH3 Omni (1344x768, 7 shots of 8 or 15 s and a 24 s video
in two chunks, 3 seeds each, the same prompts, pictures, voice clip and seeds):

| | Pika H3 Flex | PDMD | FastH3 Omni |
|---|---|---|---|
| 15 s clip, fastest per shot | 238-252 s | 167-172 s | 149-157 s |
| 24 s in two chunks | 428-437 s | 289-297 s | 319-324 s |
| Voice in the second chunk, match to the clip | 0.89-0.91 | 0.72-0.75 | 0.90-0.96 |
| Held frames, 12 takes of 15 s | 233, in 6 takes | 91 | 1 |
| Motion in a run and jump (optical flow) | 5.1 | 8.2 | 8.2 |

32 of its 33 lines were spoken word for word. The [de-stutter](#de-stutter) would fire on 4 of its 12 takes of 15 s, 1 of
PDMD's and none of FastH3 Omni's. On a Finish it cleared them: 71 held frames down to 1 in a 24 s video, 18 down to 0 in an
8 s First/Last Frame take. Three other First/Last Frame takes, of 15 s, held none.

## TurboH3 mode

**TurboH3** renders on thu-ml's [TurboH3](https://huggingface.co/Kijai/MiniMax-H3_comfy/tree/main/diffusion_models)
(TurboDiffusion), MiniMax H3's First/Last Frame model distilled as a whole to 4 steps: a checkpoint of its own, so no
speedup LoRA goes on top. It renders at the Quality size (≈768p) and the Output upscaler takes it to 1080p, 2K or 4K.
There is no polish in this mode.

- **First/Last Frame mode only.** TurboH3 is the First/Last model; it has no Reference model, so in Reference the
  Setup window doesn't offer it (and an older workflow that holds it gets a warning in the Director).
- **Every chunk renders on it,** Extend past one chunk included. The global LoRAs and LoRAs per chunk go on top of it.
- **Its maker's settings:** Euler on the simple schedule, 4 steps, H3's 12 / 3. The steps stay yours to change.
- **Setup:** download `minimax_h3_fl2va_turboh3_i2va_pruned_int8_convrot.safetensors` (21 GB) from
  [Kijai/MiniMax-H3_comfy](https://huggingface.co/Kijai/MiniMax-H3_comfy/tree/main/diffusion_models) into
  `models/diffusion_models` and pick it as the **TurboH3** model in the Setup window.

Measured on an RTX 5090 in First Frame mode against the other 4-step speed-ups (1344x768, 15 s, one seed per shot, the
same pictures and prompts): the same ~81 s per step as PDMD's LoRA, so a 15 s clip renders in about 345 s. Every line
was spoken word for word and no frame we checked broke. It kept the café woman's face a little less than PDMD (face match
0.82 against 0.85) and a rooftop runner moved less (motion 3.3 against 7.5). It was trained on first-frame clips only,
and in First + Last Frame clips of 6.6 s it reached both keyframes, as every arm did.

## Plato's Key: a smaller text encoder

H3 reads the prompt with a 27 GB text encoder (Qwen3-VL 32B). Alissonerdx's
[Plato's Keys](https://huggingface.co/Alissonerdx/TE-PK-Minimax-H3) are small adapters that turn what a smaller
encoder reads into what H3 expects from the 32B. Turn on **Plato's Key** in the Setup window, under the text encoder,
pick the key, and pick the matching encoder as the text encoder.

| Text encoder (`models/text_encoders`) | Key (`models/clip_projections`) |
|---|---|
| `qwen3.5_9b_int8_convrot.safetensors` (9.75 GB) | [`minimax_h3_32b_pk_lora_qwen3.5_9b.safetensors`](https://huggingface.co/Alissonerdx/TE-PK-Minimax-H3/resolve/main/qwen3.5/minimax_h3_32b_pk_lora_qwen3.5_9b.safetensors) (368 MB) |
| [`qwen3.5_2b_bf16.safetensors`](https://huggingface.co/Comfy-Org/Qwen3.5/resolve/main/text_encoders/qwen3.5_2b_bf16.safetensors) (4.55 GB) | [`minimax_h3_32b_pk_lora_qwen3.5_2b.safetensors`](https://huggingface.co/Alissonerdx/TE-PK-Minimax-H3/resolve/main/qwen3.5/minimax_h3_32b_pk_lora_qwen3.5_2b.safetensors) (170 MB) |

- It needs the [ComfyUI-H3-Text-Encoders](https://github.com/alisson-anjos/ComfyUI-H3-Text-Encoders) node pack
  (GPL-3.0). The switch says so when the pack is missing.
- The window warns when the switch is on and the 32B is still the text encoder, or when the key is for another encoder.
- These keys read words only. In First/Last Frame mode H3 still gets the frames through the video itself; the
  text encoder just doesn't look at them. The key's maker also has an experimental vision key for the 9B
  (`minimax_h3_32b_pk_lora_vision_qwen3.5_9b.safetensors`) that reads the pictures too.
- With the switch off nothing changes, and your takes made before are still found.

Measured on an RTX 5090 (6 s clips, two seeds, a Reference shot with words only and a First Frame shot): with the 9B
and the 2B every line was spoken word for word, and in a blind scoring the takes scored within a few points of the
32B's (2B: 47.5 and 50 of 50, 32B: 49.5 and 45.5). Speech can start a little later than with the 32B.

## Flow shift

**Video shift** and **Audio shift**, under the fine-tuning in the Setup window, decide where the sampler spends its
steps: a higher shift spends more of them on the rough shapes and motion, a lower one more on the fine detail.
H3's own is 12 / 3, and every mode starts there: picking a mode puts it back.

Render on the shift a speed-up LoRA or checkpoint was trained on. LightX2V's 768p turbo LoRAs were trained on 6 / 3;
its 544p turbo LoRAs, PDMD's 4 steps, FastH3 Omni, Pika H3 Flex and TurboH3 on 12 / 3. When the turbo LoRA in use is one of LightX2V's, the window says
which shift it was trained on and offers it in one click.

- A take made on another shift is a new take: the ones made before stay in Takes.
- The Quality polish runs on the shift the take was made on.
- For scripts: the Setup node's `shift_video` and `shift_audio` inputs (optional; 12 and 3 when left out).

## Install

Needs ComfyUI 0.34 or newer (made and tested on 0.41, frontend 1.55): update ComfyUI first.

**ComfyUI Manager:** Install via Git URL → `https://github.com/stuubszzz/Stubelius-Ultimate-H3`, then restart.

**git:**

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/stuubszzz/Stubelius-Ultimate-H3
```

Windows portable, from the `ComfyUI_windows_portable` folder:

```bash
python_embeded\python.exe -m pip install -r ComfyUI\custom_nodes\Stubelius-Ultimate-H3\requirements.txt
```

## Update

Manager → **Update All**, or `git pull` in `custom_nodes/Stubelius-Ultimate-H3`, then restart ComfyUI.
Each update brings the newest nodes and the newest example workflow.

## Other node packs

Load the workflow and use Manager → **Install Missing Custom Nodes**, or install them yourself:

| Pack | Needed for |
|---|---|
| [ComfyUI-VideoHelperSuite](https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite) | video outputs |
| [Nvidia RTX nodes](https://github.com/Comfy-Org/Nvidia_RTX_Nodes_ComfyUI) | RTX VSR upscaling (NVIDIA RTX GPU) |
| [ComfyUI-KJNodes](https://github.com/kijai/ComfyUI-KJNodes) | live preview, low-VRAM options, a large Quality polish |
| [ComfyUI-Frame-Interpolation](https://github.com/Fannovel16/ComfyUI-Frame-Interpolation) | frame rates above 24 |
| [ComfyUI-H3-Motion-Context-MultiRef](https://github.com/seitanism/ComfyUI-H3-Motion-Context-MultiRef) | recommended: smoother continuity past one chunk |
| [ComfyUI-MiniMaxH3_LatentUpscaler](https://github.com/Tr1dae/ComfyUI-MiniMaxH3_LatentUpscaler) + [ComfyUI-H3-Latent-Upscaler-Mamad8](https://github.com/mamad8c/ComfyUI-H3-Latent-Upscaler-Mamad8) | Quality polish at 2x ("learned model (2x)") |
| [Comfyui_Minimax_h3_latent_Upscaler](https://github.com/LBH-123-AI/Comfyui_Minimax_h3_latent_Upscaler) | Quality polish at 1.5x (zhangccccc's H3 latent upscaler, model below) |
| [ComfyUI-DLSS5-Enhancer](https://github.com/Blueforcer/ComfyUI-DLSS5-Enhancer) | DLSS5 upscaler |
| [ComfyUI-GGUF](https://github.com/city96/ComfyUI-GGUF) | GGUF models |
| [ComfyUI-H3-Text-Encoders](https://github.com/alisson-anjos/ComfyUI-H3-Text-Encoders) | Plato's Key (a smaller text encoder) |
| [ComfyUI-Spectrum-MiniMax-H3](https://github.com/xmarre/ComfyUI-Spectrum-MiniMax-H3) | Spectrum option |
| [Comfyui-PlagueKind-Nodes](https://github.com/PlagueKind/Comfyui-PlagueKind-Nodes) | H3 cache option |

## Models

Official files from [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3):

| Folder | File |
|---|---|
| `models/diffusion_models` | `minimax_h3_ref2va_pruned_int8_convrot.safetensors`, `minimax_h3_fl2va_pruned_int8_convrot.safetensors` |
| `models/text_encoders` | `qwen3vl_32b_minimax_h3_int8_convrot.safetensors` (RTX 50-series: `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors`) |
| `models/vae` | `minimax_h3_video_vae_fp16.safetensors`, `minimax_h3_audio_vae_fp32.safetensors` |
| `models/loras` | `minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors` |
| `models/loras` | for PDMD mode: [`lora_model_0.safetensors`](https://huggingface.co/pdmd2026/pdmd_4NFE_lora/resolve/main/lora_model_0.safetensors) from pdmd2026/pdmd_4NFE_lora, any name |
| `models/diffusion_models` | for FastH3 Omni mode: [`fasth3_omniref_8step_pruned_int8_convrot.safetensors`](https://huggingface.co/FastVideo/FastH3-Omni-Comfy) (22.2 GB, FastVideo) |
| `models/diffusion_models` | for TurboH3 mode: [`minimax_h3_fl2va_turboh3_i2va_pruned_int8_convrot.safetensors`](https://huggingface.co/Kijai/MiniMax-H3_comfy/resolve/main/diffusion_models/minimax_h3_fl2va_turboh3_i2va_pruned_int8_convrot.safetensors) (21 GB, thu-ml, Kijai's int8) |
| `models/loras` | for Pika H3 Flex mode: [`pika_h3_flex_ref2va_v1_bf16.safetensors`](https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/loras/pika_h3_flex_ref2va_v1_bf16.safetensors) and [`pika_h3_flex_fl2va_v1_bf16.safetensors`](https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/loras/pika_h3_flex_fl2va_v1_bf16.safetensors) (1.96 GB each, Pika) |
| `models/vae_approx` | optional live preview: [`taeh3.safetensors`](https://huggingface.co/Kijai/MiniMax-H3-TAE/resolve/main/vae_approx/taeh3.safetensors) (Kijai) |
| `models/latent_upscale_models` | for the 1.5x Quality polish: [`minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors`](https://huggingface.co/zhangccccc/Minimax_h3_latent_Upscaler/resolve/main/minimax_h3_latent_upscaler_3d_conv_v1/minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors) (zhangccccc) |
| `models/diffusion_models` + `models/vae` | for RelayVSR 2x: [`relayvsr_x2_lightx2v_int8_convrot.safetensors`](https://huggingface.co/Comfy-Org/RelayVSR/resolve/main/diffusion_models/relayvsr_x2_lightx2v_int8_convrot.safetensors) (5.2 GB) + [`relayvsr_flash_vae_x2_fp32.safetensors`](https://huggingface.co/Comfy-Org/RelayVSR/resolve/main/vae/relayvsr_flash_vae_x2_fp32.safetensors) (0.13 GB), Comfy-Org, Apache-2.0 |
| `models/diffusion_models` + `models/vae` | for RelayVSR 4x: [`relayvsr_x4_int8_convrot.safetensors`](https://huggingface.co/Comfy-Org/RelayVSR/resolve/main/diffusion_models/relayvsr_x4_int8_convrot.safetensors) (5.2 GB) + [`relayvsr_flash_vae_x4_fp32.safetensors`](https://huggingface.co/Comfy-Org/RelayVSR/resolve/main/vae/relayvsr_flash_vae_x4_fp32.safetensors) (0.13 GB) |
| `models/loras` | for Regenerate 2K: [`minimax_h3_open_regenerate_2k_refiner_rank_16_bf16.safetensors`](https://huggingface.co/Kijai/MiniMax-H3-experimental/resolve/main/loras/minimax_h3_open_regenerate_2k_refiner_rank_16_bf16.safetensors) (155 MB, Kijai) or [`open_h3_regenerate_2k_refiner_lora.safetensors`](https://huggingface.co/Efficient-Large-Model/Open-H3-Regenerate-2K-LoRA/resolve/main/open_h3_regenerate_2k_refiner_lora.safetensors) (8.3 GB, NVlabs), any subfolder |

RIFE downloads its checkpoint the first time you pick a frame rate above 24. Direct links for every
file are in [INSTALL.txt](INSTALL.txt).

Developed on an RTX 5090 (32 GB). With less VRAM, turn on the low-VRAM switches under Performance in
the Setup window, or use GGUF models.

On ComfyUI 0.37 and newer the Stubelius nodes turn ComfyUI's model compiler off while they render,
and back on after. With it, H3 at the Quality size ran out of VRAM on a 32 GB card from its second
sampler step on and crawled. Other nodes keep the compiler.

## Credits and license

Built on [Muse Minimax Director V1.2](https://github.com/muse-collective-26/MiniMaxH3-Director-V1.2)
by Muse Collective. MIT licensed, see [LICENSE](LICENSE) and [NOTICE](NOTICE).
The windows use the Inter, Space Grotesk and JetBrains Mono fonts (SIL Open Font License 1.1, in
[`js/fonts`](js/fonts) with their licence texts).
PDMD mode uses the 4-step LoRA by Zimo Wang et al. ([paper](https://arxiv.org/abs/2609.35768),
[code](https://github.com/ZeamoxWang/pdmd), Apache-2.0), which is not included here.
FastH3 Omni mode uses [FastH3 Omni](https://huggingface.co/FastVideo/FastH3-Omni-Comfy) by FastVideo (Hao AI Lab) and
Nuva Lab, under the MiniMax H3 Community License, which is not included here.
Pika H3 Flex mode uses Pika H3 Flex by Pika (Mellis, Inc.), under the MiniMax H3 Community License, which is not
included here.
**Powered by MiniMax H3**: the model is MiniMax's and is used under the
[MiniMax H3 Community License](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE).
