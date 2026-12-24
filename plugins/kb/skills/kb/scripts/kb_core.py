"""KB 공통: 설정, 파일 읽기, frontmatter. 표준 라이브러리만 쓴다."""

from __future__ import annotations

import json
import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

CONFIG = Path(os.environ.get("KB_CONFIG") or Path.home() / ".config/kb/kb-config.json")
GUIDANCE = {"index.md", "readme.md", "agents.md", "claude.md"}
SKIP_DIRS = {"node_modules", "_personal", "_src", "_images"}
TYPES = ("hub", "standard", "flow", "howto", "reference", "record")
STATUSES = ("maintained", "draft", "historical")


class KbError(Exception):
    """사용자에게 그대로 보여 줄 오류."""


def nfc(text: object) -> str:
    return unicodedata.normalize("NFC", str(text))


@dataclass
class Kb:
    name: str
    root: Path
    records: list[str] = field(default_factory=list)
    auto_commit: bool = False


@dataclass
class Doc:
    path: Path
    rel: str
    meta: dict
    body: str
    offset: int  # 본문 첫 줄 앞에 있는 줄 수
    record: bool = False

    @property
    def status(self) -> str:
        top = self.rel.split("/", 1)[0]
        if self.record or top == "_archived":
            return "historical"
        if top == "_inbox":
            return "draft"
        return self.meta.get("status") or "maintained"

    @property
    def title(self) -> str:
        if self.meta.get("title"):
            return str(self.meta["title"])
        heading = re.search(r"(?m)^#\s+(.+)$", self.body)
        return heading.group(1).strip() if heading else self.path.stem


# ---------------------------------------------------------------- 설정

def load_config() -> tuple[dict[str, Kb], str | None]:
    if not CONFIG.is_file():
        raise KbError(f"설정이 없다: {CONFIG}. references/setup.md 의 '등록'을 따른다")
    try:
        raw = json.loads(CONFIG.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise KbError(f"설정이 올바른 JSON 이 아니다: {CONFIG}") from exc
    entries = raw.get("kbs")
    if entries is None:
        path = raw.get("path") or raw.get("kb_root") or raw.get("root")
        entries = {"default": {**raw, "path": path}} if path else {}
    kbs = {}
    for name, value in entries.items():
        item = {"path": value} if isinstance(value, str) else dict(value)
        if not item.get("path"):
            raise KbError(f"KB '{name}' 에 path 가 없다")
        kbs[name] = Kb(name, Path(item["path"]).expanduser().resolve(),
                       list(item.get("records") or []), bool(item.get("auto_commit")))
    if not kbs:
        raise KbError(f"등록한 KB 가 없다: {CONFIG}")
    return kbs, raw.get("default")


def resolve(name: str | None = None) -> Kb:
    """이름이나 경로 → 지금 폴더 → 기본값 → 하나뿐인 KB. 등록하지 않은 폴더는 받지 않는다."""
    kbs, default = load_config()
    kb = None
    if name:
        kb = kbs.get(name) or next((k for k in kbs.values() if k.root == Path(name).expanduser().resolve()), None)
        if kb is None:
            raise KbError(f"등록하지 않은 KB 다: {name}. 등록된 이름: {', '.join(kbs)}")
    else:
        here = Path.cwd().resolve()
        inside = [k for k in kbs.values() if here == k.root or k.root in here.parents]
        kb = (max(inside, key=lambda k: len(k.root.parts)) if inside else kbs.get(default or "")
              or (next(iter(kbs.values())) if len(kbs) == 1 else None))
        if kb is None:
            raise KbError(f"어느 KB 인지 정한다: --kb {'|'.join(kbs)}")
    if not kb.root.is_dir():
        raise KbError(f"KB 폴더가 없다: {kb.root}")
    return kb


# ---------------------------------------------------------------- frontmatter

_KEY = re.compile(r"^([A-Za-z_][\w-]*):(?:\s+(.*)|)$")


def _scalar(text: str) -> object:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] == '"':
        try:
            return json.loads(text)
        except ValueError:
            return text[1:-1].replace('\\"', '"')
    if len(text) >= 2 and text[0] == text[-1] == "'":
        return text[1:-1].replace("''", "'")
    text = re.sub(r"\s+#.*$", "", text)
    return text


def _inline_list(text: str) -> list:
    items = re.findall(r'\s*("(?:[^"\\]|\\.)*"|\'(?:[^\']|\'\')*\'|[^,]+)', text[1:-1])
    return [_scalar(item) for item in items if item.strip()]


def parse(raw: str) -> tuple[dict, str, int]:
    """(메타데이터, 본문, 본문 앞 줄 수). 쓰는 YAML 은 스칼라와 목록뿐이다. 그 밖의 문법은 오류로 알린다."""
    raw = raw.lstrip("\ufeff").replace("\r\n", "\n")
    lines = raw.split("\n")
    if lines[0].rstrip() != "---":
        return {}, raw, 0
    end = next((i for i, line in enumerate(lines[1:], 1) if line.rstrip() == "---"), None)
    if end is None:
        raise ValueError("frontmatter 를 닫는 --- 가 없다")
    meta: dict = {}
    key = None
    for number, line in enumerate(lines[1:end], 2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"^\s*-\s+(.*)$", line)
        if item and key is not None and (meta[key] == "" or isinstance(meta[key], list)):
            meta[key] = (meta[key] or []) + [_scalar(item.group(1))]
            continue
        match = _KEY.match(line)
        if not match:
            raise ValueError(f"{number}번째 줄을 읽을 수 없다")
        key, value = match.group(1), (match.group(2) or "").strip()
        if value[:1] in {"|", ">", "{", "&", "*"}:
            raise ValueError(f"{number}번째 줄에 지원하지 않는 YAML 문법이 있다")
        meta[key] = _inline_list(value) if value.startswith("[") and value.endswith("]") else _scalar(value)
    return meta, "\n".join(lines[end + 1:]), end + 1


def as_list(value: object) -> list[str]:
    if value in (None, ""):
        return []
    return [str(v) for v in value] if isinstance(value, list) else [str(value)]


# ---------------------------------------------------------------- 파일

def git(root: Path, *args: str, check: bool = False, stdin: str | None = None) -> subprocess.CompletedProcess:
    # quotepath 를 끄지 않으면 ASCII 가 아닌 경로가 따옴표로 감싸여 조용히 빠진다.
    result = subprocess.run(["git", "-c", "core.quotepath=false", "-C", str(root), *args], input=stdin,
                            text=True, encoding="utf-8", errors="replace", capture_output=True)
    if check and result.returncode:
        raise KbError(result.stderr.strip() or f"git {args[0]} 실패")
    return result


def is_git(root: Path) -> bool:
    try:
        return git(root, "rev-parse", "--is-inside-work-tree").returncode == 0
    except OSError:
        return False


def _walk(root: Path):
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS
                         and not (Path(base) / d).is_symlink())
        for name in sorted(files):
            path = Path(base) / name
            if name.lower().endswith(".md") and not name.startswith(".") and not path.is_symlink():
                yield path


def markdown_files(root: Path) -> list[Path]:
    paths = list(_walk(root))
    if paths and is_git(root):
        names = "\0".join(p.relative_to(root).as_posix() for p in paths) + "\0"
        ignored = set(git(root, "check-ignore", "-z", "--stdin", stdin=names).stdout.split("\0"))
        paths = [p for p in paths if p.relative_to(root).as_posix() not in ignored]
    return paths


def load_docs(kb: Kb, errors: list[tuple[str, str]] | None = None, guidance: bool = False) -> list[Doc]:
    docs = []
    for path in markdown_files(kb.root):
        if path.name.lower() in GUIDANCE and not guidance:
            continue
        rel = nfc(path.relative_to(kb.root).as_posix())
        try:
            meta, body, offset = parse(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            # 원문 줄은 비밀 값일 수 있어 오류에 넣지 않는다.
            if errors is not None:
                errors.append((rel, str(exc) if type(exc) is ValueError else type(exc).__name__))
            continue
        docs.append(Doc(path, rel, meta, body, offset))
    return docs


def load_records(kb: Kb) -> list[Doc]:
    """KB 밖의 기록(티켓 폴더, 업무 일지). 읽기만 하고, 못 읽는 파일은 건너뛴다."""
    docs = []
    for place in kb.records:
        root = Path(place).expanduser()
        for path in _walk(root) if root.is_dir() else []:
            try:
                raw = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                continue
            try:
                meta, body, offset = parse(raw)
            except ValueError:
                meta, body, offset = {}, raw, 0
            docs.append(Doc(path, nfc(path), meta, body, offset, record=True))
    return docs
