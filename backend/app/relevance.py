"""Independent civic relevance gate. Routing predicts a department even for out-of-domain input."""
import csv
import re
from functools import lru_cache
import unicodedata
from collections import Counter
from difflib import get_close_matches

from .catalog import CATALOG
from .ml import predict
from .db import ROOT
from .resources import heavy_work

CATEGORIES = [row[0] for row in CATALOG]
TOPICS = [
    r"pothol|pot hole|asphalt|pavement|road|footpath|sadak|rasta|khadd|गड्ढ|खड्ड|सड़क|सडक|रस्त|फुटपाथ",
    r"garbag|trash|dustbin|solid waste|rubbish|litter|\bbins?\b|kachr|kachar|कचर|कूड़|कुडा|घंटागाडी",
    r"water|pipeline|\bpipes?\b|\btap\b|pani|paani|पाणी|पानी|पाइप|पाईप|नल|नळ",
    r"street\s*(?:light|lamp)|lamp\s*post|road light|light pole|दिव|लाइट|लाईट|बत्ती|प्रकाश",
    r"drain|sewer|sewage|gutter|manhole|waterlog|naali|nala|gatar|नाल|गटार|सांडपाण|जलभराव|मैनहोल",
    r"bench|bridge|railing|walkway|sidewalk|bus stop|public building|playground|school wall|बेंच|बाक|पुल|पूल|भिंत|दीवार",
    r"electric|power (?:line|outage|cut)|wire|transformer|bijli|वीज|बिजली|तार|विद्युत",
    r"harass|molest|following (?:a |the )?(?:child|girl|boy|woman)|stalk|attack|threat|violence|assault|abuse|bully|intimidat|vulnerable|crossing|barrier|junction|traffic signal|danger|hazard|छेड|छेड़|धमक|हिंसा|उत्पीड़|हल्ला|त्रास|खतरा|धोका|signal",
    r"municipal|public toilet|stray dog|tree|pollution|smoke|noise|mosquito|अतिक्रमण|प्रदूषण|झाड|पेड़|मच्छर|डास",
]
FAULT = re.compile(r"pothol|pot hole|crack|crater|damage|deep|broken|leak|overflow|spill|burst|flood|blocked|clog|uncleared|uncollected|dump|pile|piling|accumulat|full|stink|smell|missing|exposed|hanging|sparking|outage|power cut|pressure|danger|unsafe|dark|flicker|open |collaps|fall|injur|threat|harass|molest|following (?:a |the )?(?:child|girl|boy|woman)|stalk|attack|assault|abuse|violence|pollution|no (?:water|supply|light)|without |stopped|is out|(?:not|n't|never|no longer).{0,20}(?:work|clean|collect|pick|run|turn|switch|com|flow|light)|khadd|kharab|tut|toot|bah |band|nahi|bhara|jama|ganda|nikal|गड्ढ|खड्ड|तुट|टूट|बंद|बन्द|नाही|नहीं|जमा|साच|कचरा|कूड़ा|भर|गळ|बह|वाहत|रिस|खराब|अंध|उघड|खुल|धोका|धमक|छेड़|छेड|हल्ला|त्रास|खतरा|गिर|पडले")
RISK = re.compile(r"not safe|unsafe|being followed|being chased|domestic violence|kidnap|abduct|at risk|following (?:a |the )?(?:child|girl|boy|woman)|harass|stalk|abuse|attack|missing child|threat|danger|hazard|molest|assault|violence|vulnerable|असुरक्षित|सुरक्षित नहीं|सुरक्षित नाही|छे[डड़]|धमक|खतरा|धोका|हल्ला|त्रास|dar lag")
PROMOTION = re.compile(r"https?://|www\.|\bbuy now\b|promo code|discount|limited offer|subscribe|order now|\d+% off|click here|sale now")
WORDS = ('pothole garbage streetlight leaking damaged broken drainage overflowing pipeline sewage blocked asphalt '
         'collected rubbish dangerous pavement harassment working electricity').split()
NOISE = set("hello hi hey test testing demo sample blah random nothing xyz abc ok check lorem ipsum नमस्ते टेस्ट".split())

# Local contrast set. Routing has no negative class. Use character n-grams for
# noisy spelling, and abstain when both civic and conversational support are weak.
OFF_TOPIC = (
    "she looks beautiful today", "my partner is very cute", "i have a crush on her",
    "he is incredibly handsome", "darling i miss you", "will you marry me", "what a hot guy",
    "we are good friends", "happy birthday dear", "i love eating burgers", "order a pizza for dinner",
    "my laptop is broken", "a broken phone needs fixing", "my car has a flat tyre",
    "come meet me tonight", "let us watch a movie", "good morning friends",
    "how are you doing today", "we should play games", "my homework is difficult",
    "great discount on our product", "contact us for offers", "special price today",
    "buy shoes online", "follow me on social media", "check my new post",
    "trying this form out", "practice submission only", "dummy entry for checking",
    "hello world this is a trial", "nothing to report", "delete this sample",
    "मुझे तुमसे प्यार है", "आज बहुत सुंदर लग रही हो", "तू खूप छान दिसतेस", "मला भूक लागली",
    "tum bahut ache ho", "aaj movie dekhne chale", "love you yaar",
)


@lru_cache(maxsize=1)
def contrast():
    from sklearn.feature_extraction.text import TfidfVectorizer
    with (ROOT/"datasets"/"routing.csv").open(encoding="utf8") as stream:
        civic = [row["text"] for row in csv.DictReader(stream)]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3,5), max_features=6500)
    matrix = vec.fit_transform([*civic,*OFF_TOPIC])
    return vec, matrix.T, len(civic)


def conversational(parts):
    with heavy_work:
        vec, corpus, k = contrast()
        matches = (vec.transform(parts) @ corpus).toarray()
    return any(row[k:].max()>.36 and row[k:].max()>row[:k].max()+.16 for row in matches)


def normalize(s):
    s = unicodedata.normalize('NFKC', s).casefold()
    def correct(m):
        word = m[0]
        if len(word) < 5 or len(word) > 14 or word in WORDS:
            return word
        return next(iter(get_close_matches(word, WORDS, n=1, cutoff=.82)), word)
    return re.sub(r'[a-z]+', correct, s)

def tokens(s):
    return re.findall(r'[a-z]+|[\u0900-\u097f]+', s)

def noise(words):
    meaningful = [w for w in words if w not in NOISE and len(w)>1]
    if not meaningful or (len(words)>=4 and max(Counter(words).values())/len(words)>.68):
        return True
    def junk(w):
        if re.search(r'(.)\1{3,}|(.{2,4})\2{3,}',w): return True
        if not w.isascii(): return False
        return (len(w)>=5 and (not re.search('[aeiouy]',w) or
                any(w[:5] in s or w[:5] in s[::-1] for s in ['qwertyuiop','asdfghjkl','zxcvbnm'])))
    return sum(map(junk,meaningful)) > len(meaningful)/2

def topic(s):
    hits = [i for i, pattern in enumerate(TOPICS) if re.search(pattern, s)]
    if RISK.search(s) and re.search(TOPICS[7],s) and re.search('harass|stalk|attack|threat|assault|molest|छेड|छेड़|धमक',s):
        return 7
    for i in (4,1,3,2,6,0,5,7,8):
        if i in hits:
            return i
    return None

def evaluate(title, description, category):
    a, b = normalize(title), normalize(description)
    combined = a + ' ' + b
    t, d = topic(a), topic(b)
    issue = d if d is not None else t
    # Landmarks frequently accompany the actual fault.
    if t is not None and (d is None or d==5 or re.search(TOPICS[t], b) or
                          (t in (1,2,3,4,6,7) and d==0 and 'pothol' not in b)):
        issue = t
    routing = predict(combined)
    confident = not routing['needs_review'] and routing['confidence'] >= .40
    safety = bool(RISK.search(combined))
    if safety and (issue is None or re.search("harass|stalk|molest|assault|threat|following |छेड़|छेड|धमक",combined)):
        issue = 7
    chosen = CATEGORIES.index(category) if category in CATEGORIES else 8
    key = issue if issue is not None else chosen
    required = key in (0,1,5) or (key in (2,4,6) and bool(re.search(r'leak|burst|overflow|flood|exposed|broken|गळ|रिस|बह|वाहत|टूट|तुट|खुल',combined)))
    def result(code):
        return dict(status=code, required=required, suggested=CATEGORIES[key] if issue is not None else None)
    if not a.strip() or not b.strip(): return result("DETAILS_NEEDED")
    if PROMOTION.search(combined) or noise(tokens(a)) or noise(tokens(b)):
        return result("INVALID_COMPLAINT")
    if not safety and not FAULT.search(combined) and re.search(r"\b(problem|wrong|issue|concern)\b|समस्या",combined):
        return result("DETAILS_NEEDED")
    if not safety and conversational([a,b]):
        return result("INVALID_COMPLAINT")
    if len(a.strip())<4 or len(b.strip())<10 or len(set(tokens(b)))<3:
        return result("DETAILS_NEEDED")
    if safety and (not FAULT.search(combined) or (not re.search(TOPICS[7],combined) and issue==7)):
        return result("SAFETY_REVIEW")
    if issue is None:
        if re.search(r'\b(problem|wrong|issue|help|unsafe|bad|concern)\b|समस्या',combined):
            return result("DETAILS_NEEDED")
        return result("REVIEW_TEXT" if confident and FAULT.search(b) else "INVALID_COMPLAINT")
    if t is not None and d is not None and t!=d and FAULT.search(a) and FAULT.search(b) and d not in (0,5) and not safety and not (t==2 and d==4) and (t==0 or not re.search(TOPICS[t],b)):
        return result("TEXT_CONFLICT")
    if d is None and not FAULT.search(b) and not safety and not re.search(r"near |outside |beside |traffic|pedestrian|days?|injur|पास|जवळ|समोर",b):
        return result("DETAILS_NEEDED")
    if not FAULT.search(combined) and not safety:
        return result("DETAILS_NEEDED")
    if category and chosen != issue:
        return result("CATEGORY_MISMATCH")
    if t is None and not (FAULT.search(a) or safety or re.search(r'issue|concern|complaint|urgent|problem|report|सहाय|तक्रार|समस्या',a)):
        return result("DETAILS_NEEDED")
    if category and confident and routing['category']!=category and t is None and not safety:
        return result("REVIEW_TEXT")
    return result("VERIFIED")
