# Weekly flowers

A local studio for one flower painting a week. It is built for Tom Suchyta, a painter and ceramicist who uses an image model as a brush because nerve damage limits his hands. The screen uses large type and large controls. Every draft and every attempt is kept.

Draft 1 is a 9:16 portrait from a style prompt. Each later draft is one change, typed in plain language, applied to the previous painting. Contour lines, contrast, the 2:3 preview, the print file, and the frame copy are made from a painting you already have. They do not replace it.

## Setup

Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

The app runs with no API key. `.env.example` leaves `IMAGE_PROVIDER` and `CHAT_PROVIDER` on `dummy`.

## Run

From the repository root:

```bash
flask run
```

Open http://127.0.0.1:5000

`flask run` loads `wsgi.py`. Images and the SQLite database go in `data/`, which is gitignored. `.env` is gitignored too. This repository is public: do not put keys in a commit.

## Using the studio

1. On the home page, name the flower and start the week. That creates draft 1 and the first attempt.
2. Open the week. Drafts sit in order. Attempts of a draft sit side by side.
3. **New draft from this with change...** sends that one sentence to the image provider and stores a new draft. The painting you started from stays.
4. **Another attempt of this draft** asks for the same painting again and keeps the earlier file.
5. **Make 2:3 preview** builds the padded preview described below.
6. **Add contour lines** draws ink on a copy. Choose charcoal, Prussian blue-black, umber, or primary red / yellow / blue, plus weight and density.
7. **Add contrast** applies an S-curve and local contrast at gentle, medium, or strong.
8. **Approve as final** writes two more attempts: the 24×36 print and the SwitchBot frame copy. Press it once and wait. The print is a large upscale.
9. **Critique** sends the latest 2:3 preview (or the latest painting, if you have not made a preview) and your question to the chat provider. The reply is stored on the week.
10. **Check-in** writes a short status note for each active week. The home page lists those notes. Nothing is emailed.

Approving a week does not delete it. Starting a new week leaves an approved week as resting, so the daily note follows the week you are still making. An unapproved week stays active.

The style prompt and the check-in clock are on Settings. The default prompt asks for thick impasto, dark contours in the spirit of Toulouse-Lautrec, a gestural ground, saturated complementary color in the vein of the Fauves and Vlaminck, and strokes with a slight tremor that do not look slick.

## Providers

Image generation, editing, and outpaint go through `ImageProvider` in `app/providers/base.py`.

| `IMAGE_PROVIDER` | Behavior |
| --- | --- |
| `dummy` (default) | Painterly placeholder. No network. An edit that mentions contour or contrast runs that local pipeline. Outpaint extends the sides with a blurred edge. |
| `openai` | `OpenAICompatibleImageProvider` when `IMAGE_API_KEY` is set. If the key is empty, the studio stays on the dummy provider. |

`IMAGE_API_FLAVOR` is `xai` or `openai`.

- **xAI** (`IMAGE_API_BASE_URL=https://api.x.ai/v1`, model `grok-imagine-image-2.0`): JSON `POST /v1/images/generations` and `POST /v1/images/edits`, with `aspect_ratio` (`9:16` for a painting, `2:3` for outpaint) and a data-URL reference image.
- **OpenAI** (`https://api.openai.com/v1`, model such as `gpt-image-2`): JSON generations with an explicit `WIDTHxHEIGHT` size, and multipart `POST /v1/images/edits`. Sizes are snapped to multiples of 16.

Default request size is 720×1280, which is 9:16. If a service returns another aspect, the stored master is center-cropped to 9:16. The frame copy is a later scale of that master and does not crop again.

Chat uses `ChatProvider`. `CHAT_PROVIDER=dummy` returns a fixed critique. `CHAT_PROVIDER=openai` calls `POST /v1/chat/completions` on `CHAT_API_BASE_URL` (xAI or OpenAI) with the picture attached, when `CHAT_API_KEY` is set.

## Pipelines

Pure Pillow and numpy. No model call.

### 2:3 preview

From the 9:16 painting:

1. Resize to 720×1280.
2. Pad to 853 wide: 66 px on the left, 67 px on the right.
3. Fill each strip with that side’s outer 12 px, stretched to the strip width.
4. `GaussianBlur(14)` and brightness 0.85 on the strips only. The painting in the center stays sharp.
5. Resize to 768×1152 with LANCZOS.
6. Save JPEG quality 95.

### Contour lines

Edges of the main forms are found with a Sobel magnitude on a reduced copy of the painting. Strokes walk those edges, then are drawn back at full size: wobbly, broken, tapered, and varied in weight, with a dry-brush grain in the ink you chose. The source file is not changed.

### Contrast

An S-curve around mid-gray, then local contrast from a Gaussian blur (radius 8). `strength` 0 leaves the image unchanged. The controls use 0.4, 0.75, and 1.2.

### 24×36 print

7200×10800, which is 24×36 inches at 300 dpi. This file is an upscale, and the week page says so.

1. The provider is asked to outpaint the 9:16 painting to 2:3. If that call fails, or the result is still near 9:16, the sides are the same blurred edge extension as the preview.
2. The original 720×1280 painting is aligned inside the 853×1280 canvas with normalized template matching.
3. It is composited back with a 36 px smoothstep feather so the center is the painting you approved and only the margins come from the outpaint.
4. LANCZOS upscale in stages: 1600×2400, then 3200×4800, then 7200×10800. `UnsharpMask` (radius 1.5, percent 120, threshold 2) runs after each stage.
5. JPEG quality 93, dpi 300, subsampling 0 (4:4:4).

### SwitchBot AI Art Frame 2

31.5 inch portrait, 1440×2560. The 9:16 painting is scaled to that size in LANCZOS stages, each with a light `UnsharpMask` (radius 1, percent 50, threshold 3). The whole image is scaled. Nothing is cropped.

## Storage

SQLite (Flask-SQLAlchemy) holds weeks, drafts, attempts, critique messages, check-in notes, and settings. Files live under `data/images/week_<id>/draft_<n>/`. Working paintings are PNG. Previews, print files, and frame copies are JPEG. A small thumbnail is stored beside each file for the page.

## Daily check-in

APScheduler runs inside the Flask process. The default time is 6:00 PM `America/Chicago`. Settings can change the hour, minute, and timezone. The job writes one note per active week (draft count, attempt count, latest draft, approved or still in progress) into the `notifications` table. The home page shows the latest notes. The clock runs only while the process is running. There is no email and no other messaging.

## Tests

```bash
pytest
```

The image tests check preview dimensions and side-strip padding, contour and contrast size, print alignment, the 7200×10800 JPEG’s dpi and subsampling, and that the frame copy is 1440×2560 with the source corners still in the output corners. The app test walks a week on the dummy providers.

The print test builds a full 7200×10800 image, so the run needs roughly a gigabyte of RAM and a little time.

## Layout

```
wsgi.py
app/routes.py            pages
app/models.py            SQLite tables
app/providers/           ImageProvider, ChatProvider, dummy, OpenAI-compatible
app/pipelines/           preview, contours, contrast, print, frame
app/services/workflow.py week / draft / attempt operations
app/templates/           Jinja pages
tests/
```

## Limitations

- The dummy image is a procedural stand-in, not a model sample. Dummy edits that do not mention contour or contrast are a color wash.
- A live outpaint depends on the vendor’s edits endpoint. When that does not widen the canvas, the print uses the local edge extension. Either way, template matching pastes your painting back into the center.
- The 24×36 JPEG is an upscale from the working painting. It is not a native 300 dpi capture, and writing it is slow.
- Generation and approval run inside the web request. The page waits until the file is done.
- The check-in does not fire if the app is closed at that hour.
- There is no login. It is a single-user app on your machine.
- API keys are read from the environment only. They are not stored in SQLite and must not be committed.
