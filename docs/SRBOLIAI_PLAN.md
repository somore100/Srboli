# SrboliAI plan

A small model that runs on the user's own computer, shown as
"SrboliAI, powered by <model>". Nothing is downloaded without asking, and
everything it helps with keeps working without it.

## Model and engine

- Engine: llama.cpp's `llama-server`, started and stopped by Srboli. It speaks
  the OpenAI-style API that `core/ai_core.py` already talks to. Someone who
  already uses Ollama or an online provider keeps that.
- The model is picked from memory and processor, and can be changed:

| Memory | Kind of model | Can do |
|---|---|---|
| under 6 GB | about 1B, text only | search, short rules, grading |
| 6 to 12 GB | about 2B, multimodal (candidate: Gemma 4 E2B) | the above, plus pictures |
| over 12 GB | about 4B, multimodal (candidate: Gemma 4 E4B) | the above, better |

Before building: check each model's licence, download size, llama.cpp support
for pictures, and speed on a PC without a graphics card. Replace the old
models in `ai_core.MODEL_TIERS` at the same time.

## 5.80: SrboliAI on desktop

1. Setup screen: what the device can run, the download size, a Download button
   with progress and cancel, a checksum check, and Remove.
2. Plain-language tool search: the current search answers at once; SrboliAI
   only reorders when the words match poorly.
3. File sorting rules from a sentence, shown as a preview to confirm
   (`core/ai_rules.py`).
4. Learn, "close" answers: yellow instead of red, the typed answer stays, and
   the reason is shown. Spelling slips are detected without any model; SrboliAI
   judges wording only when one is installed. Numbers must be exact.

Done when: a fresh PC can go from nothing to a working SrboliAI from the setup
screen, and every item above still behaves sensibly with no model installed.

## 5.81: pictures and camera

- "Picture to text": pick or take a photo, get the text. On the phone, use the
  phone's own camera app (no lag, all its settings) before building a camera
  screen of our own.
- Learn and Math: photograph a sum, check the transcription, then solve. The
  user confirms the text first, because small models misread handwriting.

## 5.82: Transcribe

- One screen in the AI group: audio or video in, text out, with whisper.cpp.
- Documents and code are read as they are. A program (.exe) cannot be turned
  back into its source; show what File Inspector finds instead.

## Later

- Android: the same engine built into the APK. Harder, so it follows desktop.
- Teleprompter and batch copier screens, and a setting "Pin button on every
  screen".
- A companion app for the floating tap macro.
