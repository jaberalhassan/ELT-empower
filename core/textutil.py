"""Text cleaning, normalization and tokenization (Arabic + English)."""
import re, unicodedata

_AR_DIAC = re.compile(r'[ؐ-ًؚ-ٰٟۖ-ۭـ]')
_STOP_EN = set('a an the and or of to in on at for with is are was were be been it its this that these those as by from you your i we they he she them his her our their do does did have has had will would can could should may might not no yes if then so than but into about up down out over under again'.split())
_STOP_AR = set('في من على الى إلى عن مع هل ما ماذا كيف لماذا هذا هذه ذلك تلك التي الذي أن إن او أو و ثم كل بعد قبل عند لدي لدى انا أنا هو هي نحن'.split())


def clean_page_text(t: str) -> str:
    """Remove markdown artefacts left by PDF extraction; keep sentence content."""
    t = t.replace('\\!', '!').replace('\\&', '&').replace('\\_', '_')
    t = re.sub(r'\*{1,3}', '', t)
    t = re.sub(r'\s+', ' ', t)
    return t.strip()


def norm_ar(w: str) -> str:
    w = _AR_DIAC.sub('', w)
    w = re.sub('[إأآا]', 'ا', w)
    w = w.replace('ى', 'ي').replace('ة', 'ه')
    if len(w) > 4 and w.startswith('ال'):
        w = w[2:]
    return w


def stem_en(w: str) -> str:
    for suf in ('ingly', 'ing', 'ied', 'ies', 'ed', 'es', 's'):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)]
            if suf in ('ied', 'ies'):
                w += 'y'
            break
    return w


def tokenize(text: str):
    text = unicodedata.normalize('NFKC', text).lower()
    out = []
    for w in re.findall(r"[a-z]+|[؀-ۿ]+", text):
        if re.match(r'[a-z]', w):
            if w in _STOP_EN or len(w) < 2:
                continue
            out.append(stem_en(w))
        else:
            n = norm_ar(w)
            if n in _STOP_AR or len(n) < 2:
                continue
            out.append(n)
    return out


def split_sentences(t: str):
    parts = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"“(])', t)
    return [p.strip() for p in parts if p.strip()]
