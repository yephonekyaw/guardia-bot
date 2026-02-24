"""
Kaggle Notebook — MedGemma 1.5 4B via FastAPI + ngrok
======================================================
Paste each cell into a Kaggle notebook and run top-to-bottom.

Pre-requisites (do these before running):
  1. Accept the Health AI Developer Foundations terms at:
       https://huggingface.co/google/medgemma-1.5-4b-it
     (required — model is gated)
  2. Create a HuggingFace access token at https://huggingface.co/settings/tokens
     and add it as a Kaggle Secret named "HF_TOKEN":
       Notebook → Add-ons → Secrets → New secret
  3. Add your ngrok auth token as a Kaggle Secret named "NGROK_TOKEN":
       https://dashboard.ngrok.com/get-started/your-authtoken
  4. Enable internet access: Settings → Internet → On
  5. Enable GPU: Settings → Accelerator → GPU T4 x1

Run order:
  Cell 1 — install deps
  Cell 2 — load secrets + MedGemma
  Cell 3 — define FastAPI app
  Cell 4 — start ngrok + uvicorn
"""

# ============================================================
# Cell 1 — Install dependencies
# ============================================================
# !pip install -q ngrok fastapi uvicorn nest-asyncio


# ============================================================
# Cell 2 — Load secrets and MedGemma from HuggingFace Hub
# ============================================================
import os

import torch
from kaggle_secrets import UserSecretsClient
from transformers import AutoModelForImageTextToText, AutoProcessor

secrets = UserSecretsClient()
hf_token = secrets.get_secret("HF_TOKEN")
ngrok_token = secrets.get_secret("NGROK_TOKEN")
os.environ["HF_TOKEN"] = hf_token

MODEL_ID = "google/medgemma-1.5-4b-it"

print(f"Loading {MODEL_ID} from HuggingFace Hub (~8 GB, cached after first run)…")
model = AutoModelForImageTextToText.from_pretrained(
    MODEL_ID,
    torch_dtype=torch.bfloat16,
    device_map="auto",
    token=hf_token,
)
processor = AutoProcessor.from_pretrained(MODEL_ID, token=hf_token)
print("MedGemma ready.")


# ============================================================
# Cell 3 — FastAPI app
# ============================================================
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class PredictRequest(BaseModel):
    system_instruction: str = ""
    prompt: str
    max_tokens: int = 1024


@app.post("/predict")
def predict(req: PredictRequest):
    messages = []
    if req.system_instruction:
        messages.append({"role": "system", "content": req.system_instruction})
    messages.append({"role": "user", "content": req.prompt})

    inputs = processor.apply_chat_template(
        messages,
        add_generation_prompt=True,
        tokenize=True,
        return_dict=True,
        return_tensors="pt",
    ).to(model.device)

    with torch.inference_mode():
        output_ids = model.generate(**inputs, max_new_tokens=req.max_tokens, do_sample=False)

    # Decode only the newly generated tokens
    input_len = inputs["input_ids"].shape[-1]
    content = processor.decode(output_ids[0][input_len:], skip_special_tokens=True)
    return {"content": content}


@app.get("/health")
def health():
    return {"status": "ok"}


# ============================================================
# Cell 4 — Start ngrok tunnel + uvicorn
# ============================================================
import nest_asyncio
import threading

import ngrok
import uvicorn

nest_asyncio.apply()

listener = ngrok.forward(8000, authtoken=ngrok_token)
public_url = listener.url()
print(f"\nMedGemma public URL: {public_url}")
print(f"\nAdd to your local .env:\n  MEDGEMMA_BASE_URL={public_url}")


def _run():
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="warning")


thread = threading.Thread(target=_run, daemon=True)
thread.start()
print("\nServer running. Keep this cell alive.")
