"""절 단위 검색. 한글은 두 글자씩, 영문은 이름 조각으로 잘라 BM25 로 순위를 매긴다."""

from __future__ import annotations

import collections
import difflib
import math
import re
from dataclasses import dataclass

from kb_core import Doc, Kb, as_list, load_docs, load_records, nfc

SYNONYMS = "_synonyms.txt"
SIDE = 0.25
WORD = re.compile(r"[A-Za-z0-9_]+(?:[.\-/][A-Za-z0-9_]+)*|[가-힣]+")
CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")
# 질문에만 나오는 말. 찾을 내용이 아니다.
ASKING = re.compile(
    r"(뭐였더라|뭐였지|뭐야|뭐지|뭐가|뭐라고|뭐로|뭘로|뭔가|뭔지|뭘까|뭐|뭘|모야|무엇|무슨|어떻게|어떤|어디서|어디에|어디로|어디|어느|언제|누가|누구|왜|얼마나|얼마|몇"
    r"|있나요|있어요|있었지|있었더라|있나|있어|있지|있는지|없나|없어|(?<=[가-힣])인가요?|되나요|되나|되는지|돼|했더라|했었지|했지|거야|건가|건지|건데"
    r"|알려줘|찾아줘|보여줘|설명해줘|해줘|하려면|싶은데|궁금해|나한테|우리|지금|혹시|근데|그냥|아직|그거|이거|저거|좀)")
ENDING = re.compile(r"(?<=[가-힣]{2})(에서는|에서|에게|한테|으로|이랑|까지|부터|마다|처럼|보다|하면|하는|해야|했는데|는데|인데|은|는|이|가|을|를|에|의|로|도|만|과|와|랑|야|해|했|할|한)$")
SECRET = re.compile(r"(?i)((?:password|passwd|pwd|비밀번호|비번|패스워드|secret|token|api[_-]?key)['\"`*]*\s*(?:[:=|]|은|는)?\s*[`'\"]?)"
                    r"(?=[^\s|`'\"]*[\d*!@#$%^&])(?![\[<{$])[\x21-\x7e]{4,}")


def pieces(text: str) -> list[str]:
    """색인과 질문에 똑같이 쓰는 조각."""
    out = []
    for word in WORD.findall(text):
        if "가" <= word[0] <= "힣":
            out += [word[i:i + 2] for i in range(len(word) - 1)] or [word]
            continue
        whole = word.lower()
        parts = [p.lower() for chunk in re.split(r"[._\-/]", word) for p in CAMEL.findall(chunk)]
        out.append(whole)
        if len(parts) > 1:
            out += [p for p in parts if len(p) > 1]
            out += [c.lower() for c in re.split(r"[.\-/]", word) if c.lower() != whole and len(c) > 1]
    return out


@dataclass
class Section:
    doc: Doc
    heading: str
    line: int
    text: str
    tf: collections.Counter
    size: float
    date: str = ""


@dataclass
class Hit:
    doc: Doc
    score: float
    sections: list[tuple[float, Section]]


def split_sections(body: str, offset: int) -> list[tuple[str, int, str]]:
    """코드 블록 안의 # 은 제목으로 보지 않는다. 상위 제목을 함께 적어 절만 봐도 뜻이 통하게 한다."""
    out, trail, buf, start, fence = [], [], [], offset + 1, False
    name = ""
    for number, line in enumerate(body.split("\n"), offset + 1):
        if re.match(r"\s*(```|~~~)", line):
            fence = not fence
        head = None if fence else re.match(r"^(#{1,4})\s+(.+?)\s*$", line)
        if head:
            if any(b.strip() for b in buf):
                out.append((name, start, "\n".join(buf)))
            level = len(head.group(1))
            trail = [t for t in trail if t[0] < level] + [(level, head.group(2))]
            name = " > ".join(t[1] for t in trail if t[0] > 1) or head.group(2)
            buf, start = [line], number
        else:
            buf.append(line)
    if any(b.strip() for b in buf):
        out.append((name, start, "\n".join(buf)))
    return out


class Index:
    def __init__(self, docs: list[Doc]):
        self.sections: list[Section] = []
        for doc in docs:
            stem = re.sub(r"[_\-]", " ", doc.path.stem)
            top = collections.Counter(pieces(f"{doc.title} {stem} {' '.join(as_list(doc.meta.get('aliases')))}"))
            low = collections.Counter(pieces(f"{doc.meta.get('summary') or ''} {' '.join(as_list(doc.meta.get('tags')))}"))
            dates: list[tuple[int, str]] = []
            for heading, line, text in split_sections(nfc(doc.body), doc.offset):
                level = len(re.match(r"#*", text).group())
                # 하위 절은 위 절의 확인일을 물려받는다. 문서 첫 제목(#)의 것은 머리글에만 쓴다.
                dates = [d for d in dates if d[0] < level]
                date = checked_on(text) or next((d for _, d in reversed(dates) if d), "")
                if level > 1:
                    dates.append((level, date))
                body = pieces(text)
                tf = collections.Counter(body)
                for extra, weight in ((collections.Counter(pieces(heading)), 2), (top, 2), (low, 1)):
                    for key, count in extra.items():
                        tf[key] += count * weight
                self.sections.append(Section(doc, heading, line, text, tf, len(body) + 40, date))
        self.count = len(self.sections)
        self.mean = sum(s.size for s in self.sections) / max(self.count, 1)
        self.df = collections.Counter(k for s in self.sections for k in s.tf)

    def idf(self, key: str) -> float:
        return math.log(1 + (self.count - self.df[key] + 0.5) / (self.df[key] + 0.5))

    def search(self, terms: dict[str, float], limit: int) -> list[Hit]:
        found: dict[str, Hit] = {}
        for sec in self.sections:
            norm = 1.2 * (0.35 + 0.65 * sec.size / self.mean)
            score = sum(w * self.idf(k) * sec.tf[k] * 2.2 / (sec.tf[k] + norm) for k, w in terms.items() if k in sec.tf)
            if score > 0:
                hit = found.setdefault(sec.doc.rel, Hit(sec.doc, 0, []))
                hit.sections.append((score, sec))
        for hit in found.values():
            hit.sections.sort(key=lambda x: -x[0])
            best = [s for s, _ in hit.sections[:3]]
            hit.score = best[0] + 0.15 * sum(best[1:])
        return sorted(found.values(), key=lambda h: (-h.score, h.doc.rel))[:limit]


# ---------------------------------------------------------------- 질문 넓히기

def load_synonyms(kb: Kb) -> list[list[str]]:
    path = kb.root / SYNONYMS
    if not path.is_file():
        return []
    rows = (line.split("#", 1)[0] for line in nfc(path.read_text(encoding="utf-8")).split("\n"))
    return [group for row in rows if len(group := [w.strip() for w in row.split(",") if w.strip()]) > 1]


def _jamo(word: str) -> str:
    out = []
    for ch in word:
        code = ord(ch) - 0xAC00
        out.append(chr(0x1100 + code // 588) + chr(0x1161 + code % 588 // 28) + (chr(0x11A7 + code % 28) if code % 28 else "")
                   if 0 <= code < 11172 else ch)
    return "".join(out)


def _nearest(word: str, vocab: collections.Counter) -> list[str]:
    """색인에 없는 말을 가장 비슷한 말로 바꾼다. 오타와 식별자 일부를 살린다."""
    korean = "가" <= word[0] <= "힣"
    if len(word) < (3 if korean else 4):
        return []
    if not korean:
        part = sorted((v for v in vocab if word in v), key=lambda v: (len(v), v))[:3]
        if part:
            return part
        return difflib.get_close_matches(word, [v for v in vocab if v[0] == word[0] and abs(len(v) - len(word)) < 3], 1, 0.82)
    target, best = _jamo(word), (0.0, "")
    for v in vocab:
        if "가" <= v[0] <= "힣" and abs(len(v) - len(word)) <= 1 and (v[0] == word[0] or v[-1] == word[-1]):
            ratio = difflib.SequenceMatcher(None, target, _jamo(v)).ratio()
            best = max(best, (ratio, v))
    return [best[1]] if best[0] >= 0.85 else []


def core_words(query: str) -> list[str]:
    """질문투와 조사를 뗀 말."""
    out = []
    for word in WORD.findall(nfc(query)):
        out += [ENDING.sub("", w) for w in ASKING.sub(" ", word).split()] if "가" <= word[0] <= "힣" else [word]
    return out


def expand(query: str, synonyms: list[list[str]], indexes: list[Index], vocab: collections.Counter) -> tuple[dict[str, float], list[str]]:
    """(조각별 무게, 자료에 없는 말)."""
    query = nfc(query)
    core = " ".join(core_words(query))
    terms: dict[str, float] = {}
    for key in pieces(core) or pieces(query):
        terms[key] = 1.0
    known = lambda key: any(ix.df[key] for ix in indexes)
    squeezed = re.sub(r"\s+", "", query).lower()
    words = {p for w in WORD.findall(query) for p in (w.lower(), *pieces(w))}
    for group in synonyms:
        used = [t for t in group if (t.lower() in words if t.isascii() and " " not in t else re.sub(r"\s+", "", t).lower() in squeezed)]
        # 질문의 말이 자료에 흔하면 동의어는 거들기만 한다. 드물면 동의어가 대신한다.
        common = any(all(sum(ix.df[k] for ix in indexes) >= 5 for k in pieces(t)) for t in used)
        for term in group if used else []:
            for key in pieces(term):
                terms.setdefault(key, SIDE if common else 0.8)
    missing = []
    for word in WORD.findall(core):
        keys = pieces(word)
        if all(known(k) for k in keys):
            continue
        near = _nearest(word.lower(), vocab)
        for v in near:
            for key in pieces(v):
                terms.setdefault(key, 0.7)
        if not near and len(word) > 1 and not any(known(k) for k in keys):
            missing.append(word)
    return terms, missing


# ---------------------------------------------------------------- 보여 주기

def excerpt(section: Section, terms: dict[str, float], index: Index, limit: int) -> str:
    """질문과 가장 많이 겹치는 곳을 중심으로 잘라 낸다. 표는 머리줄을 함께 보인다."""
    lines = [l.rstrip() for l in section.text.split("\n")]
    body = [i for i, l in enumerate(lines) if l.strip() and not l.lstrip().startswith("#")]
    if sum(len(lines[i]) + 1 for i in body) <= limit:
        return mask("\n".join(lines[i] for i in body))
    value = {i: sum(terms[k] * index.idf(k) for k in set(pieces(lines[i])) if k in terms) / (1 + len(lines[i]) / 600) for i in body}
    chosen: set[int] = set()
    used = 0
    for i in sorted(body, key=lambda i: (-value[i], i)):
        near = [i] + [j for j in (i - 1, i + 1) if j in value]
        if lines[i].startswith("|"):
            top = i
            while top - 1 in value and lines[top - 1].startswith("|"):
                top -= 1
            near = [i, top]
        for j in near:
            if j not in chosen and (used + len(lines[j]) <= limit or not chosen):
                chosen.add(j)
                used += len(lines[j]) + 1
        if used > limit * 0.85:
            break
    out, last = [], None
    for i in sorted(chosen):
        if last is not None and i > last + 1:
            out.append("…")
        out.append(lines[i][:limit])
        last = i
    return mask("\n".join(out))


def mask(text: str) -> str:
    return SECRET.sub(lambda m: f"{m.group(1)}[가림]", text)


def checked_on(text: str) -> str:
    match = re.search(r"(?m)^\W*확인:\s*(\d{4}-\d{2}-\d{2})", text) or re.search(r"(?m)^\W*정한 날:\s*(\d{4}-\d{2}-\d{2})", text)
    return match.group(1) if match else ""


def checked(section: Section) -> str:
    """절의 확인일. 없으면 문서 수정일을 알리고 확인일로 쓰지 않는다."""
    if section.date:
        return f"확인 {section.date}"
    return f"확인일 모름, 수정 {section.doc.meta.get('updated') or '?'}"


@dataclass
class Result:
    kb: list[Hit]
    records: list[Hit]
    terms: dict[str, float]
    missing: list[str]
    kb_index: Index
    record_index: Index
    words: list[str]
    synonyms: list[list[str]]


def find(kb: Kb, query: str, limit: int = 5, records: bool = True, errors: list | None = None) -> Result:
    docs = load_docs(kb, errors)
    main = Index([d for d in docs if d.status != "historical"])
    past = Index([d for d in docs if d.status == "historical"] + (load_records(kb) if records else []))
    vocab = collections.Counter(w.lower() for ix in (main, past) for s in ix.sections
                                for w in WORD.findall(s.text + " " + s.doc.title))
    synonyms = load_synonyms(kb)
    terms, missing = expand(query, synonyms, [main, past], vocab)
    now, then = main.search(terms, limit), past.search(terms, limit)
    # KB 보다 훨씬 덜 맞는 기록은 보이지 않는다.
    then = [h for h in then if not now or h.score >= 0.7 * now[0].score]
    return Result(now, then, terms, missing, main, past, core_words(query), synonyms)


def coverage(hit: Hit, terms: dict[str, float], index: Index) -> float:
    """질문의 드문 말을 문서가 얼마나 담고 있나(0~1)."""
    total = sum(w * index.idf(k) for k, w in terms.items() if w == 1.0) or 1
    have = set().union(*(s.tf.keys() for _, s in hit.sections))
    return sum(w * index.idf(k) for k, w in terms.items() if w == 1.0 and k in have) / total


def absent(result: Result) -> list[str]:
    """질문의 말 가운데 위에 보인 KB 문서 어디에도 없는 것. 답이 있는지는 읽는 쪽이 정한다."""
    text = re.sub(r"\s+", "", nfc(" ".join(h.doc.title + str(h.doc.meta.get("aliases")) + h.doc.body for h in result.kb[:3]))).lower()
    shown = []
    for word in result.words:
        flat = word.lower()
        group = next((g for g in result.synonyms if any(re.sub(r"\s+", "", t).lower() == flat for t in g)), [word])
        if len(flat) > 1 and word not in shown and not any(re.sub(r"\s+", "", t).lower() in text for t in group):
            shown.append(word)
    return shown[:6]


def render(kb: Kb, result: Result) -> str:
    out = [f"## KB ({kb.name}: {kb.root})"]
    for rank, hit in enumerate(result.kb, 1):
        section = hit.sections[0][1]
        kind = hit.doc.meta.get("type") or "-"
        flag = " · 초안" if hit.doc.status == "draft" else ""
        out.append(f"\n{rank}. {hit.doc.rel}:{section.line} — {section.heading} [{kind} · {checked(section)}{flag}]")
        if rank <= 3:
            out.append(excerpt(section, result.terms, result.kb_index, 900 if rank == 1 else 600))
            others = [f"{s.heading}(:{s.line})" for score, s in hit.sections[1:3] if score > 0.6 * hit.sections[0][0]]
            if others:
                out.append("같은 문서: " + ", ".join(others))
        else:
            out.append(str(hit.doc.meta.get("summary") or "")[:160])
    if not result.kb:
        out.append("\n결과 없음")
    if result.records:
        out.append("\n## 기록 (당시 사실이다. 지금 사실로 말하지 않는다)")
        for rank, hit in enumerate(result.records[:4], 1):
            section = hit.sections[0][1]
            path = hit.doc.rel if hit.doc.record else str(kb.root / hit.doc.rel)
            out.append(f"\n{rank}. {path}:{section.line} — {section.heading}")
            out.append(excerpt(section, result.terms, result.record_index, 350))
    gone = absent(result)
    if gone:
        out.append(f"\n주의: 위 KB 문서에 없는 질문의 말 — {', '.join(gone)}. 이 말이 질문의 핵심이면 KB 에 답이 없는 것이다.")
    return "\n".join(out)
