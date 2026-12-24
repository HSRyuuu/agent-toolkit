"""KB 검사와 색인 생성. 기계가 확실히 판단할 수 있는 것만 본다. 비밀 값은 출력하지 않는다."""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from kb_core import STATUSES, TYPES, Doc, Kb, as_list, git, is_git, load_docs, nfc, parse

BEGIN, END = "<!-- kb:documents:start -->", "<!-- kb:documents:end -->"
REQUIRED = ("title", "summary", "type", "updated")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LINK = re.compile(r"\[[^\]]*\]\((<[^>]+>|[^()\s]*(?:\([^()]*\)[^()\s]*)*)(?:\s+\"[^\"]*\")?\)")
LINE_REF = re.compile(r"\b[\w/.-]+\.(?:java|kt|ts|tsx|js|jsx|py|sql|xml|ya?ml|properties|swift)`?\s*(?::|#L|\s*L)\d+")
MAX_LINES = {"hub": 120, "flow": 250}
MAX_CODE = 25
TOKENS = [
    ("AWS 키", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("개인 키", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("GitHub 토큰", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_\w{20,})")),
    ("Slack 토큰", re.compile(r"\bxox[a-z]-[A-Za-z0-9-]{10,}")),
    ("JWT", re.compile(r"\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{6,}")),
    ("Bearer 토큰", re.compile(r"\b[Bb]earer\s+(?=[\w.~+/=-]*\d)[\w.~+/=-]{20,}")),
]
SECRET_WORD = re.compile(r"(?i)(?:password|passwd|\bpwd\b|비밀번호|비번|패스워드|secret[_-]?key|api[_-]?key|access[_-]?key)")
# 구분 기호가 있으면 무엇이든, 없으면(예: "비밀번호 ab12") 숫자가 섞인 영문만 값으로 본다.
ASSIGNED = re.compile(r"^[\s'\"`*|]*(?:[:=|]|은|는)+[\s'\"`*]*([^\s'\"`|,)]+)")
BARE = re.compile(r"^\s+[`'\"]?((?=[\w!@#$%^&*]*\d)(?=[\w!@#$%^&*]*[A-Za-z])[\w!@#$%^&*]{4,})", re.ASCII)
PARTIAL = re.compile(r"[A-Za-z0-9!@#$%^&]+\*{2,}|\*{2,}[A-Za-z0-9!@#$%^&]+")


@dataclass
class Finding:
    level: str
    code: str
    rel: str
    line: int | None
    text: str


def _prose(doc: Doc):
    fence = False
    for number, line in enumerate(doc.body.split("\n"), doc.offset + 1):
        if re.match(r"\s*(```|~~~)", line):
            fence = not fence
            continue
        yield number, line, fence


def secrets(rel: str, raw: str) -> list[Finding]:
    out = []
    for number, line in enumerate(raw.split("\n"), 1):
        kind = next((name for name, pattern in TOKENS if pattern.search(line)), None)
        for match in SECRET_WORD.finditer(line):
            rest = line[match.end():]
            assigned, bare = ASSIGNED.match(rest), BARE.match(rest)
            partial = re.match(r"^\s+[`'\"]?([\x21-\x7e]*\*{2,}[\x21-\x7e]*)", rest)
            value = next((m.group(1) for m in (assigned, bare, partial) if m), "")
            if PARTIAL.search(value):
                kind = kind or "일부만 가린 비밀번호"
            elif bare or (assigned and value.isascii() and re.search(r"\d", value) and re.search(r"[A-Za-z]", value)
                          and len(value) >= 4 and not re.match(r"[\[<{$(*/#]", value) and not re.search(r"[_./(]|\.\w+$", value)):
                kind = kind or "비밀번호로 보이는 값"
        if kind:
            out.append(Finding("error", "비밀 값", rel, number, f"{kind}. [REDACTED] 로 모두 바꾸고, 이미 커밋했으면 값을 교체한다"))
    return out


def exists(base: Path, target: str) -> bool:
    path = base / target
    if path.exists():
        return True
    # macOS 의 NFD 파일 이름
    current = base
    for part in Path(target).parts:
        if part == "..":
            current = current.parent
            continue
        found = next((c for c in current.iterdir() if nfc(c.name) == nfc(part)), None) if current.is_dir() else None
        if found is None:
            return False
        current = found
    return True


def links(doc: Doc) -> list[Finding]:
    out = []
    for number, line, fence in _prose(doc):
        if fence:
            continue
        for raw in LINK.findall(re.sub(r"`[^`]*`", "", line)):
            target = unquote(raw.strip("<>")).split("#", 1)[0]
            if not target or re.match(r"^[a-z][a-z0-9+.-]*:", raw.strip("<>"), re.I):
                continue
            if target.startswith("/"):
                out.append(Finding("warn", "절대 경로 링크", doc.rel, number, target))
            elif not exists(doc.path.parent, target):
                out.append(Finding("error", "깨진 링크", doc.rel, number, target))
    return out


def shape(doc: Doc) -> list[Finding]:
    out, meta = [], doc.meta
    err = lambda code, text, line=None: out.append(Finding("error", code, doc.rel, line, text))
    warn = lambda code, text, line=None: out.append(Finding("warn", code, doc.rel, line, text))
    if not meta:
        err("머리말", "frontmatter 가 없다")
        return out
    top = doc.rel.split("/", 1)[0]
    reserved = {"_archived": "historical", "_inbox": "draft"}.get(top)
    for key in REQUIRED:
        if not meta.get(key):
            err("머리말", f"{key} 가 없다")
    kind = meta.get("type")
    if kind and kind not in TYPES:
        err("머리말", f"type 은 {', '.join(TYPES)} 중 하나다")
    if kind == "record" and top != "_archived":
        err("자리", "record 는 _archived/ 에만 둔다")
    if top == "_archived" and kind and kind != "record":
        err("자리", "_archived/ 의 문서는 type: record 다")
    status = meta.get("status")
    if status and status not in STATUSES:
        err("머리말", f"status 는 {', '.join(STATUSES)} 중 하나다")
    elif status and reserved and status != reserved:
        err("자리", f"{top}/ 의 status 는 {reserved} 다")
    elif status == "historical" and not reserved:
        err("자리", "지난 기록은 _archived/ 로 옮긴다")
    for key in ("created", "updated"):
        if meta.get(key) and not DATE.match(str(meta[key])):
            err("머리말", f"{key} 는 YYYY-MM-DD 다")
    head = re.search(r"(?m)^#\s+(.+)$", doc.body)
    if head and meta.get("title") and nfc(head.group(1)).strip() != nfc(meta["title"]).strip():
        warn("제목", "title 과 본문 첫 제목이 다르다")
    if reserved:
        return out
    size = doc.body.count("\n") + 1
    limit = MAX_LINES.get(kind, 400)
    if size > limit:
        warn("길이", f"본문이 {size}줄이다. {kind} 문서는 {limit}줄 안쪽이 좋다. 원본이 답할 수 있는 내용을 먼저 뺀다")
    refs = [n for n, line, _ in _prose(doc) if LINE_REF.search(line)]
    if refs:
        warn("줄 번호", f"코드 줄 번호가 {len(refs)}줄에 있다. 이름만 적는다", refs[0])
    if kind == "flow":
        start, lang = None, ""
        for number, line in enumerate(doc.body.split("\n"), doc.offset + 1):
            fence = re.match(r"\s*(?:```|~~~)\s*(\w*)", line)
            if fence and start is None:
                start, lang = number, fence.group(1).lower()
            elif fence:
                if number - start - 1 > MAX_CODE and lang not in {"mermaid", "sql", "text", ""}:
                    warn("코드", f"{number - start - 1}줄짜리 코드 사본이다. 결론과 진입점 이름만 남긴다", start)
                start = None
    if kind in ("standard", "flow") and not re.search(r"(?m)^\W*(?:확인|정한 날):\s*\d{4}-\d{2}-\d{2}", doc.body):
        warn("확인일", "'확인: YYYY-MM-DD · 근거' 줄이 하나도 없다")
    return out


def protection(kb: Kb, files: set[str] | None) -> list[Finding]:
    """마지막 커밋의 agent_edit_mode 로 판단한다. 고치면서 표시를 지워도 잡힌다."""
    if not is_git(kb.root) or git(kb.root, "rev-parse", "--verify", "-q", "HEAD").returncode:
        return []
    prefix = git(kb.root, "rev-parse", "--show-prefix").stdout.strip()
    out = []
    for rel in filter(None, git(kb.root, "diff", "--name-only", "--no-renames", "--relative", "-z", "HEAD", "--", ".").stdout.split("\0")):
        if not rel.lower().endswith(".md") or (files is not None and nfc(rel) not in files):
            continue
        before = git(kb.root, "show", f"HEAD:{prefix}{rel}")
        if before.returncode:
            continue
        try:
            mode = parse(before.stdout)[0].get("agent_edit_mode")
        except ValueError:
            continue
        path = kb.root / rel
        after = path.read_text(encoding="utf-8") if path.is_file() else ""
        if mode == "read_only":
            out.append(Finding("error", "보호", nfc(rel), None, "read_only 문서가 바뀌었다. 사용자가 의도한 변경인지 묻는다"))
        elif mode == "append_only":
            rest = iter(after.split("\n"))
            if not all(line in rest for line in before.stdout.rstrip("\n").split("\n")):
                out.append(Finding("error", "보호", nfc(rel), None, "append_only 문서의 기존 내용이 바뀌었다. 사용자가 의도한 변경인지 묻는다"))
    return out


# ---------------------------------------------------------------- 색인

def index_text(kb: Kb, docs: list[Doc]) -> str:
    groups: dict[str, list[Doc]] = {}
    for doc in docs:
        groups.setdefault(doc.rel.rsplit("/", 1)[0] if "/" in doc.rel else ".", []).append(doc)
    order = sorted(groups, key=lambda g: (g.startswith("_"), g))
    out = [BEGIN, ""]
    for group in order:
        out += [f"### {group}", ""]
        for doc in sorted(groups[group], key=lambda d: (d.meta.get("type") != "hub", d.rel)):
            summary = re.sub(r"\s+", " ", str(doc.meta.get("summary") or ""))
            out.append(f"- [{doc.title}](<{doc.rel}>) — {summary}")
        out.append("")
    return "\n".join(out + [END])


def index_new(kb: Kb) -> tuple[str, str]:
    path = kb.root / "index.md"
    old = path.read_text(encoding="utf-8") if path.is_file() else "# 문서 목록\n\n`kb.py save` 가 만든다. 직접 고치지 않는다.\n"
    block = index_text(kb, load_docs(kb))
    if BEGIN in old and END in old:
        return old, old[:old.index(BEGIN)] + block + old[old.index(END) + len(END):]
    return old, old.rstrip("\n") + "\n\n" + block + "\n"


def write_index(kb: Kb) -> None:
    path = kb.root / "index.md"
    old, new = index_new(kb)
    if old != new or not path.is_file():
        path.write_text(new, encoding="utf-8")


def removed(kb: Kb, files: set[str]) -> set[str] | None:
    """이번에 옮기거나 지운 파일. 넘겨받은 옛 경로와 마지막 커밋 뒤에 없어진 것이다. git 이 없으면 알 수 없다(None)."""
    if not is_git(kb.root) or git(kb.root, "rev-parse", "--verify", "-q", "HEAD").returncode:
        return None
    listed = git(kb.root, "diff", "--name-only", "--no-renames", "--diff-filter=D", "--relative", "-z", "HEAD", "--", ".").stdout
    return {f for f in files if not (kb.root / f).exists()} | {nfc(rel) for rel in listed.split("\0") if rel}


def run(kb: Kb, files: set[str] | None = None) -> list[Finding]:
    errors: list[tuple[str, str]] = []
    docs = load_docs(kb, errors, guidance=True)
    out = [Finding("error", "읽기", rel, None, why) for rel, why in errors]
    gone = removed(kb, files) if files is not None else set()
    older = 0
    for doc in docs:
        inside = files is None or doc.rel in files
        found = [] if doc.rel == "index.md" else links(doc)
        if not inside:
            # 이번에 옮기거나 지운 파일을 가리키는 링크만 이번 일이다. 전부터 깨진 링크는 수만 알린다.
            for f in (f for f in found if f.level == "error"):
                target = nfc(Path(os.path.normpath(Path(doc.rel).parent / f.text)).as_posix())
                if gone is None or target in gone or any(g.startswith(target + "/") for g in gone):
                    out.append(f)
                else:
                    older += 1
            continue
        out += found
        out += secrets(doc.rel, unicodedata.normalize("NFC", doc.path.read_text(encoding="utf-8")))
        if doc.path.name.lower() not in {"index.md", "readme.md", "agents.md", "claude.md"}:
            found = shape(doc)
            if doc.meta.get("agent_edit_mode") == "read_only":  # 사람이 잠근 문서의 형식은 알리기만 한다
                for f in found:
                    f.level = "warn"
            out += found
    old, new = index_new(kb)
    if old != new:
        out.append(Finding("error", "목록", "index.md", None, "문서와 다르다. kb.py save 로 다시 만든다"))
    if older:
        out.append(Finding("warn", "다른 문서", "-", None, f"전부터 깨진 링크가 {older}건 있다. 이번 일이 아니다. kb.py check 로 본다"))
    return out + protection(kb, files)
