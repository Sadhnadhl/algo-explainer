# Algorithm Explainer

Type `bubble sort 5 2 8 1` and get an animated video.

```
 "bubble sort 5 2 8 1"
        │
        ▼
  ┌───────────┐   JSON plan    ┌────────────┐  errors?  ┌──────────────┐
  │  Gemini   │ ─────────────► │  Validator │ ────────► │ back to Gemini│ (up to 3 tries)
  └───────────┘                └────────────┘           └──────────────┘
   (or you type                      │ valid
    the JSON by hand)                ▼
                         ┌──────────────────────┐
                         │ algorithms.py        │  runs the REAL algorithm, records every step
                         └──────────────────────┘
                                     ▼
                         ┌──────────────────────┐   optional   ┌────────┐
                         │ scene.py  (Manim)    │ ◄─────────── │ Kokoro │ voice clips
                         └──────────────────────┘              └────────┘
                                     ▼
                                explainer.mp4
```

**The key safety idea:** the AI never writes animation code. It only fills in a tiny JSON
form (`algorithm`, `array`, …). Trusted, tested Python generates the steps and a single
pre-written Manim scene draws them. A wrong or hostile AI answer can at worst be rejected.

---

## Step-by-step setup

You need: **Python 3.10–3.12**, **ffmpeg**, a few **system libraries** that Manim draws with,
and (optional) a **free Gemini API key**. Do the steps in order and check each one.

### 1. Check Python
```bash
python3 --version        # Windows: python --version
```
Use 3.11 or 3.12 if you can. (Manim works on 3.13 too, but the optional Kokoro voice does
**not**, so 3.11/3.12 saves you trouble later.) If missing: https://www.python.org/downloads/

### 2. Install the system tools (not pip packages)

| Your computer | Command |
|---|---|
| **Ubuntu / Debian / WSL** | `sudo apt update && sudo apt install -y ffmpeg libcairo2-dev libpango1.0-dev pkg-config python3-dev build-essential espeak-ng` |
| **macOS** (needs [Homebrew](https://brew.sh)) | `brew install ffmpeg cairo pango pkg-config espeak-ng` |
| **Windows** | Easiest is **WSL** (Ubuntu) and then use the Ubuntu row. Native Windows also works: install ffmpeg (`winget install ffmpeg`) and see the [Manim install guide](https://docs.manim.community/en/stable/installation.html). |

`espeak-ng` is only for the optional voice; skip it if you don't want narration.
You do **not** need LaTeX: this project draws text without it.

### 3. Make a project folder and virtual environment
```bash
cd algo_explainer            # the folder from this zip
python3 -m venv .venv
source .venv/bin/activate    # Windows PowerShell: .venv\Scripts\Activate.ps1
```
Your prompt now starts with `(.venv)`. Run this every time you open a new terminal.

### 4. Install the Python packages
```bash
pip install -r requirements.txt
```
If it fails on **`manimpango`** or **`pycairo`**, step 2 was not completed. Install the
system libraries, then run this command again.

### 5. Test the animation WITHOUT any AI
This proves Manim works before anything else can confuse you:
```bash
python -m explainer.cli "bubble sort 5 2 8 1"
```
It prints `Video written to outputs/video_xxxx/explainer.mp4`. Open that file. It takes
about 5 seconds to render. **If this works, the hardest part is done.**

### 6. Add Gemini (so free-form requests work)
1. Go to https://aistudio.google.com/apikey and create a key.
2. `cp .env.example .env` (Windows: `copy .env.example .env`)
3. Open `.env` and paste the key after `GEMINI_API_KEY=`
4. If you later get a "model not found" error, choose a current model name from
   https://ai.google.dev/gemini-api/docs/models and set `GEMINI_MODEL=` in `.env`.

Never share `.env`. It is already listed in `.gitignore`.
Without a key the app still works for simple requests like `bubble sort 5 2 8 1`, via
a small built-in parser.

### 7. (Optional) Add Kokoro narration
Needs Python 3.10–3.12 and `espeak-ng` from step 2.
```bash
pip install kokoro
```
The first narrated render downloads the voice model (a few hundred MB, needs internet and
is slow once). Then run `python -m explainer.cli "bubble sort 5 2 8 1" --narrate`.
If Kokoro is missing, the video still renders (silently) and the app tells you why.

### 8. Start the web page
```bash
python app.py
```
Open http://127.0.0.1:5000 and use the three boxes:
1. **Ask:** type a request → *Make plan*.
2. **JSON plan:** read or edit it → *Check JSON* (errors are explained) → *Ask AI to repair* if you want Gemini to fix it.
3. **Render:** pick quality → *Render video*.

### 9. Run the tests (optional but recommended)
```bash
python -m pytest -q
```
Everything should pass (about 20 s; the render tests make real videos).

---

## The JSON format

```json
{
  "algorithm": "insertion_sort",
  "array": [9, 3, 7, 1],
  "order": "descending",
  "speed": "slow",
  "narrate": true,
  "title": "Insertion sort demo"
}
```

| Field | Rules |
|---|---|
| `algorithm` | `bubble_sort`, `selection_sort`, `insertion_sort`, `binary_search` |
| `array` | 2–10 whole numbers, each 1–99 |
| `target` | whole number; **required** for `binary_search`, **not allowed** otherwise |
| `order` | `ascending` (default) or `descending`; sorts only |
| `speed` | `slow`, `normal` (default), `fast` |
| `narrate` | `true`/`false` (default false) |
| `title` | optional, ≤ 60 characters |

Binary search needs a sorted array. Unknown fields are rejected on purpose.

You can also render a hand-written file: `python -m explainer.cli --json my_plan.json --quality m`

---

## Where everything lives

| File | Job |
|---|---|
| `explainer/schema.py` | The JSON format + the checker that produces readable errors |
| `explainer/planner.py` | Gemini prompt, the **repair loop**, offline fallback parser |
| `explainer/algorithms.py` | Trusted step generators (the tested "brain") |
| `explainer/scene.py` | The one pre-written Manim scene (the "painter") |
| `explainer/render.py` | Runs Manim as a subprocess, mixes in narration |
| `explainer/narration.py` | Optional Kokoro text-to-speech |
| `app.py`, `templates/index.html` | Web server and page |
| `tests/` | 63 automated tests |

## Adding a new algorithm (e.g. linear search)
1. `algorithms.py`: write `linear_search(values, target)` returning events (reuse existing event types).
2. `schema.py`: add its name to the `Literal` list in `Plan.algorithm`, and to the validation rules.
3. `generate_steps`: add one `if` branch. `planner.py`: add the name to `SYSTEM_PROMPT`.
4. Add tests in `tests/test_algorithms.py`. If you need a *new kind of picture*, add a new event type to `scene.py`.

## Troubleshooting
| Symptom | Fix |
|---|---|
| `Failed to build manimpango` / `pycairo` | Do step 2, then `pip install -r requirements.txt` again |
| `ffmpeg is not installed` | Do step 2 and open a **new** terminal |
| Page shows "No Gemini key set" | Check `.env` is in the project folder and you restarted `python app.py` |
| "The AI service failed: … model not found" | Set a current `GEMINI_MODEL` in `.env` |
| "The AI service failed: … 429 / quota" | Free-tier limit; wait a minute |
| Narration skipped: Kokoro not installed | Step 7; check `python --version` is below 3.13 |
| Render is slow | Choose *Quick preview (480p)*; use fewer numbers |

## Limits (by design)
- 4 algorithms, 2–10 numbers each. The limits keep captions and bars readable.
- One render at a time; jobs are kept in memory and lost when the server restarts.
- The server is for your own computer (it binds to 127.0.0.1). Don't expose it to the
  internet without adding login and rate limits.
