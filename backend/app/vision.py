"""CPU-only checks for citizen and resolution evidence. Scores are cosine similarities, not probabilities."""
from functools import lru_cache
import logging
import os
import hashlib
import io
import re
import threading
import time

from fastapi import HTTPException
from PIL import Image, ImageOps
from sqlalchemy import select

from .catalog import CATALOG
from .db import ROOT
from .models import Evidence, now

MODEL = ROOT / "backend" / "vision"
GROUPS = ("roads", "garbage", "water", "lights", "drains", "works", "electric", "safety", "other")
LABELS = {item[0]: group for item, group in zip(CATALOG, GROUPS)}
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
    import onnxruntime as ort
    opts = ort.RunOptions()
    timeout = float(os.getenv("PROOF_TIMEOUT_SECONDS", "8"))
    start = time.monotonic()
    timer = threading.Timer(timeout, lambda: setattr(opts, "terminate", True))
    timer.daemon = True
    timer.start()
    try:
        embedding = session.run(["image_embeds"], {"pixel_values": pixels.transpose(2, 0, 1)[None].astype("float32")}, opts)[0][0]
        if time.monotonic() - start > timeout:
            raise TimeoutError()
    finally:
        timer.cancel()
    values = vectors @ embedding
    if not np.isfinite(values).all():
        raise ValueError("Invalid visual embedding")
    # Frozen prompt order in scripts/prepare_vision.py. The third repair
    # phrase contains "pothole" and often wins even for open cavities.
    resurfaced, smooth, _patch, asphalt, repaved = values[labels == "clear_roads"]
    _, _, damaged, _ = values[labels == "roads"]
    return {"embedding": embedding, "damaged_street": float(damaged),
            "hole_consensus": float(np.median(values[labels == "hole"])),
            "intact": float(max(resurfaced, smooth, asphalt, repaved)),
            **{str(label): float(values[labels == label].max()) for label in np.unique(labels)}}



def quality(image, night=False):
    import numpy as np
    if min(image.size) < 180 or image.width * image.height < 75000:
        reject("REJECTED_LOW_RESOLUTION")
    small = image.convert("L")
    small.thumbnail((512, 512))
    x = np.asarray(small, dtype=np.float32)
    low, high = np.percentile(x, [2, 98])
    if high < (14 if night else 28):
        reject("REJECTED_TOO_DARK")
    if low > 238 or (x > 250).mean() > .93:
        reject("REJECTED_OVEREXPOSED")
    if high - low < 18 or x.std() < 7 or small.entropy() < (1.6 if night else 3.1):
        reject("REJECTED_LOW_QUALITY")
    laplace = x[:-2, 1:-1] + x[2:, 1:-1] + x[1:-1, :-2] + x[1:-1, 2:] - 4 * x[1:-1, 1:-1]
    if laplace.var() < float(os.getenv("PROOF_BLUR_MIN", "9")):
        reject("REJECTED_BLURRY")


def infer(image):
    try:
        values = scores(image)
        if not all(k in values for k in (*GROUPS, "irrelevant", "unsupported", "hole", "embedding", "clear_roads")):
            raise ValueError()
        return values
    except Exception as exc:
        logging.getLogger(__name__).warning("Visual validation unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, "VALIDATION_UNAVAILABLE", headers={"Retry-After": "5"}) from None


def pothole_support(v):
    """Require positive cavity evidence and competition against intact pavement."""
    hole = v["hole"]
    background = max(v["irrelevant"], v["unsupported"])
    margin = hole - v["intact"]
    return (hole >= .30 and hole >= background + .008
            and v["roads"] >= max(v[k] for k in GROUPS) - .01
            and margin >= -.005
            and (v["damaged_street"] >= v["intact"] + .015
                 or (margin >= .008 and v["hole_consensus"] >= .31)))


def visible_pothole(image, center):
    # Never let a small region override an unrelated or clean overall scene.
    # Evaluate sequentially under file_data's memory lock, never as a batch.
    full = infer(image.resize((224, 224), Image.Resampling.BICUBIC))
    if any(v["roads"] < max(v["irrelevant"], v["unsupported"]) + .008
           or v["roads"] < max(v[k] for k in GROUPS) - .027 for v in (center, full)):
        return False
    votes = sum(map(pothole_support, (center, full)))
    if votes == 2 and image.width != image.height:
        return True
    if not votes and all(v["damaged_street"] < v["intact"] + .015 for v in (center, full)):
        return False
    votes = min(votes, 1)
    side = round(min(image.size) * .7)
    top = image.height - side
    for left in ((image.width - side) // 2, 0, image.width - side):
        region = image.crop((left, top, left + side, image.height))
        votes += pothole_support(infer(region))
        if votes >= 2:
            return True
    return False


def assess(image, category, description, after, findings, original):
    from .relevance import normalize, topic
    target = LABELS.get(category, "other")
    quality(image, night=target=="lights")
    text = normalize(description)
    issue = topic(text)
    if target == "other" and issue is not None:
        target = GROUPS[issue]
    v = infer(image)
    defect = v[target]
    hole = target == "roads" and re.search("pothol|pot hole|crater|khadd|खड्ड|गड्ढ",text)
    if hole:
        defect = v["hole"]
    repaired = v.get("clear_"+target, defect)
    score = repaired if after else defect
    negative = max(("irrelevant","unsupported"), key=v.get)
    winner = max(GROUPS,key=v.get)
    if v[negative] > max(score+.015, v[winner]+.005):
        reject("REJECTED_UNSUPPORTED_EVIDENCE" if negative=="unsupported" else "REJECTED_IRRELEVANT")
    if winner != target and v[winner] > score+.052 and winner != "other" and v[winner] > .26:
        reject("REJECTED_CATEGORY_"+winner.upper())
    if hole and not after:
        if not visible_pothole(image, v):
            findings.append("DEFECT_UNCLEAR")
        return
    if score < .215 or score < v[negative]+.008 or score < v[winner]-.027 or target=="other":
        findings.append("UNCERTAIN_SCENE")
    if not after and repaired > defect+.018:
        findings.append("DEFECT_UNCLEAR")
    if after:
        # Defect and repair prompts overlap on ordinary road surfaces. A narrow
        # margin is insufficient to distinguish patching in progress from completion.
        margin = .012 if target=="roads" else .003
        if target in ("roads","garbage","drains","water","works","electric") and max(defect,v[target]) >= repaired-margin:
            findings.append("POSSIBLE_INCOMPLETE")
        if original:
            with Image.open(io.BytesIO(original)) as prior:
                baseline = infer(prior.convert("RGB"))
            if float(baseline["embedding"] @ v["embedding"]) < .45:
                findings.append("SCENE_DIFFERS")
        else:
            findings.append("NO_ORIGINAL")


def similar(a, b):
    return (int(a, 16) ^ int(b, 16)).bit_count() <= 6


def stored(item):
    return item.content if item.content is not None else (ROOT/"evidence"/item.storage_key).read_bytes()


def screen(session, user, category, description, uploads, *, before=True, resolution=None,
           review=False, persist=False, retained_id=None):
    """Recompute from supplied bytes on every submission. Nothing cached by the browser is trusted."""
    from .workflow import file_data
    from .models import Category
    from .db import SQLITE
    from sqlalchemy import text, update
    if len(uploads) > 4:
        reject("TOO_MANY_IMAGES")
    if not uploads:
        return []
    after = resolution is not None
    original = None
    if after:
        originals = select(Evidence).where(Evidence.complaint_id==resolution.id,Evidence.kind=="before")
        current = resolution.prediction.get("current_photos")
        if current:
            originals=originals.where(Evidence.id.in_(current))
        first = session.scalar(originals.order_by(Evidence.id))
        if first:
            original = stored(first)
    prepared = []
    for upload in uploads:
        raw = upload.file.read(4194305)
        upload.file.seek(0)
        sha = hashlib.sha256(raw).hexdigest()
        if after and (session.scalar(select(Evidence.id).where(Evidence.sha256==sha).limit(1))
                      or (original and raw==original)):
            reject("REJECTED_DUPLICATE")
        warnings = []
        result = file_data(upload, (category,description,after,warnings,original))
        _, _, sha, phash, when = result
        if when is not None and (when > now()+3600 or (after and when < resolution.created_at)):
            warnings.append("TIME_MISMATCH")
        if any(item[2]==sha or similar(item[3],phash) for item in prepared):
            reject("REJECTED_REUSE")
        prepared.append((*result, {"flags":warnings, "category":category,
                                   "compared":bool(original)}, raw))
    # Hold transaction locks through the final insert. Preview is always advisory.
    if persist:
        if SQLITE:
            session.execute(update(Category).where(Category.id<0).values(id=Category.id))
        else:
            for key in sorted({int(p[2][:15],16) for p in prepared}):
                session.execute(text("SELECT pg_advisory_xact_lock(:key)"),{"key":key})
    for clean, _, sha, phash, _, result, raw in prepared:
        flags = result["flags"]
        rows = session.execute(select(Evidence.id, Evidence.sha256, Evidence.phash, Evidence.complaint_id)
                               .execution_options(yield_per=200))
        for row in rows:
            if row.id == retained_id:
                continue
            if row.sha256 == sha:
                reject("REJECTED_DUPLICATE" if after else "REJECTED_REUSE")
            if similar(row.phash,phash):
                if after and row.complaint_id == resolution.id:
                    previous = stored(session.get(Evidence,row.id))
                    if previous in (raw,clean):
                        reject("REJECTED_DUPLICATE")
                if "SIMILAR_PHOTO" not in flags:
                    flags.append("SIMILAR_PHOTO")
        if flags and not review:
            reject("REQUIRES_REVIEW")
    return prepared
