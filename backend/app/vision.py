"""CPU-only checks for citizen evidence. Scores are cosine similarities, not probabilities."""
from functools import lru_cache
import logging

from fastapi import HTTPException
from PIL import Image, ImageOps
from sqlalchemy import select

from .catalog import CATALOG
from .db import ROOT, DEMO
from .models import Evidence, now

MODEL = ROOT / "backend" / "vision"
GROUPS = ("roads", "garbage", "water", "lights", "drains", "works", "electric", "safety", "other")
LABELS = {item[0]: group for item, group in zip(CATALOG, GROUPS)}
HINTS = {
    "roads": "pothole|asphalt|pavement|खड्ड|गड्ढ|सड़क|रस्ता",
    "garbage": "rubbish|trash|garbage|waste|कचरा|कूड़ा",
    "water": "pipeline|tap|pipe|leak|गळती|रिसाव",
    "lights": "streetlight|lamp|दिवा|बत्ती",
    "drains": "sewer|waterlog|drain|नाला|गटार|नाली",
    "works": "bench|footbridge|railing|बाक|बेंच",
    "electric": "wire|power line|transformer|वीज|बिजली",
    "safety": "barrier|crossing|junction|चौराहा|चौक",
}


def reject(code):
    raise HTTPException(422, code)


@lru_cache(maxsize=1)
def encoder():
    import numpy as np
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.inter_op_num_threads = options.intra_op_num_threads = 1
    options.enable_cpu_mem_arena = False
    options.enable_mem_pattern = False
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    session = ort.InferenceSession(str(MODEL / "tinyclip.onnx"), options, providers=["CPUExecutionProvider"])
    with np.load(MODEL / "prompts.npz", allow_pickle=False) as bank:
        return session, bank["labels"], bank["vectors"]


def scores(image):
    import numpy as np
    session, labels, vectors = encoder()
    pixels = np.asarray(ImageOps.fit(image, (224, 224), method=Image.Resampling.BICUBIC), dtype=np.float32)
    pixels = (pixels / 255 - [0.48145466, 0.4578275, 0.40821073]) / [0.26862954, 0.26130258, 0.27577711]
    embedding = session.run(["image_embeds"], {"pixel_values": pixels.transpose(2, 0, 1)[None].astype("float32")})[0][0]
    values = vectors @ embedding
    if not np.isfinite(values).all():
        raise ValueError("Invalid visual embedding")
    return {str(label): float(values[labels == label].max()) for label in np.unique(labels)}


def quality(image):
    import numpy as np
    if min(image.size) < 180 or image.width * image.height < 75000:
        reject("REJECTED_LOW_RESOLUTION")
    small = image.convert("L")
    small.thumbnail((512, 512))
    x = np.asarray(small, dtype=np.float32)
    low, high = np.percentile(x, [2, 98])
    if high < 28:
        reject("REJECTED_TOO_DARK")
    if low > 238:
        reject("REJECTED_OVEREXPOSED")
    if high - low < 18 or x.std() < 7 or small.entropy() < 3.1:
        reject("REJECTED_LOW_QUALITY")
    laplace = x[:-2, 1:-1] + x[2:, 1:-1] + x[1:-1, :-2] + x[1:-1, 2:] - 4 * x[1:-1, 1:-1]
    if laplace.var() < 9:
        reject("REJECTED_BLURRY")


def assess(image, category, description):
    quality(image)
    try:
        values = scores(image)
    except Exception as exc:
        logging.getLogger(__name__).warning("Visual validation unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, "VALIDATION_UNAVAILABLE", headers={"Retry-After": "5"}) from None
    target = LABELS.get(category, "other")
    hints = {key for key, words in HINTS.items() if any(w in description.casefold() for w in words.split("|"))}
    # Broader categories use specific issue words if available. Closely related
    # subjects often share a scene, e.g. road flooding next to a drain.
    related = {"roads": ["safety", "works"], "lights": ["electric", "roads"], "water": ["drains"],
               "drains": ["water", "roads"], "works": ["roads", "safety"], "electric": ["lights"],
               "safety": ["roads", "works", "lights"]}
    allowed = {target, *related.get(target, [])}
    if target == "other":
        allowed.update(hints or GROUPS)
    match = max(values[k] + (.008 if k in hints else 0) - (.012 if k != target else 0) for k in allowed)
    civic = max(values[k] for k in GROUPS)
    negative = max(("irrelevant", "unsupported"), key=values.get)
    if values[negative] > max(match + .022, civic + .008):
        reject("REJECTED_UNSUPPORTED_EVIDENCE" if negative == "unsupported" else "REJECTED_IRRELEVANT")
    if civic > match + .055 and target != "other":
        reject("REJECTED_IRRELEVANT")
    if match < .165 or values[negative] > match + .01 or civic > match + .036:
        reject("REQUIRES_REVIEW")
    return "ACCEPTED"


def screen(session, user, category, description, uploads, *, before=True):
    from .workflow import file_data
    from .seed import illustrative_image
    if len(uploads) > 4:
        reject("TOO_MANY_IMAGES")
    prepared = []
    for upload in uploads:
        fixture = DEMO and before and user.email == "citizen@civictrace.test" and category == CATALOG[0][0]
        if fixture:
            fixture = upload.file.read(4 * 1024 * 1024 + 1) == illustrative_image()
            upload.file.seek(0)
        result = file_data(upload, None if fixture else (category, description))
        _, _, sha, phash, when = result
        if when is not None and when > now() + 3600:
            reject("REQUIRES_REVIEW")
        if any(item[2] == sha or similar(item[3], phash) for item in prepared):
            reject("REJECTED_REUSE")
        if not fixture:
            for previous, digest in session.execute(select(Evidence.sha256, Evidence.phash).execution_options(yield_per=200)):
                if previous == sha:
                    reject("REJECTED_REUSE")
                if similar(digest, phash):
                    reject("REQUIRES_REVIEW")
        prepared.append(result)
    return prepared


def similar(a, b):
    return (int(a, 16) ^ int(b, 16)).bit_count() <= 6
