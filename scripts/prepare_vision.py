"""One-time model preparation, outside the web worker. See backend/vision/README.md."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlretrieve

import numpy as np
import onnx
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backend" / "vision"
CACHE = ROOT / ".tools"
BASE = "https://huggingface.co/onnx-community/TinyCLIP-ViT-40M-32-Text-19M-LAION400M-ONNX/resolve/737108a175dc6c043d9e64cf738baa91a272f7cb/"

# Identify both plausible civic subjects and competing non-evidence subjects.
PROMPTS = {
    "roads": ["a pothole in the road", "broken asphalt pavement with cracks", "a damaged street surface", "a damaged sidewalk", "a paved road"],
    "garbage": ["piles of garbage dumped on the street", "overflowing trash cans and litter", "a dumpster full of waste"],
    "water": ["water leaking from a broken pipe", "a burst water main spraying water on the street", "a water tap and plumbing pipes"],
    "lights": ["a street light on a pole", "a broken street lamp", "a dark city street at night with streetlights"],
    "drains": ["a blocked sewer drain", "a storm drain grate or manhole", "a flooded street with standing water", "an open drainage ditch"],
    "works": ["a broken park bench", "damaged railings and a sidewalk", "a public building", "a footbridge in a park"],
    "electric": ["a power transformer and electrical wires", "overhead electricity lines", "an electrical box with exposed wires"],
    "safety": ["a dangerous pedestrian crossing", "a road barrier", "a traffic intersection with signs"],
    "other": ["urban public infrastructure", "a city street outdoors", "a public space in a neighborhood"],
    "irrelevant": ["a selfie", "a portrait of a person", "a group of friends posing for a photo", "a pet dog", "a cat", "a wild animal", "a bird", "a plate of food", "a meal", "a cup of coffee", "a close up of flowers", "a room indoors", "a product for sale", "an airplane", "a rocket launch", "a sports game"],
    "unsupported": ["a screenshot of an app", "a web page screenshot", "a computer screen with text", "a printed document", "a page of a book", "a receipt", "a cartoon illustration", "an internet meme with text", "a graphic design poster", "a drawing", "a video game screenshot"],
}


def fetch(name, path, expected):
    if not path.exists():
        urlretrieve(BASE + name, path)
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Bad checksum for {name}")
    return str(path)


if __name__ == "__main__":
    CACHE.mkdir(exist_ok=True)
    model = fetch("onnx/model_quantized.onnx", CACHE / "clip.onnx",
                  "5e9390262b0eb80caec3eb878acc8b77e116570a2d3b8ea4a59d13029d6f3329")
    tokenizer = Tokenizer.from_file(fetch("tokenizer.json", CACHE / "tokenizer.json",
        "6d9109cc838977f3ca94a379eec36aecc7c807e1785cd729660ca2fc0171fb35"))
    # Run the text tower only during preparation. Each prompt gets an independent
    # dynamic quantization range. Store no executable Python objects.
    session = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
    labels, vectors = [], []
    for label, phrases in PROMPTS.items():
        for phrase in phrases:
            tokens = tokenizer.encode("a photo of " + phrase).ids
            inputs = {"input_ids": np.array([tokens], dtype=np.int64),
                      "attention_mask": np.ones((1, len(tokens)), dtype=np.int64),
                      "pixel_values": np.zeros((1, 3, 224, 224), dtype=np.float32)}
            vectors.append(session.run(["text_embeds"], inputs)[0][0])
            labels.append(label)
    np.savez(OUT / "prompts.npz", labels=labels, vectors=vectors)
    onnx.utils.extract_model(model, str(OUT / "tinyclip.onnx"), ["pixel_values"], ["image_embeds"])
