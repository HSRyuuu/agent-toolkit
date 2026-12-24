#!/usr/bin/env python3
"""KB 명령 하나. 표준 라이브러리만 쓴다(Python 3.9 이상).

    kb.py find "질문 문장"          KB 와 기록에서 찾는다
    kb.py similar "제목이나 문장"   새로 적기 전에 이미 있는 절을 본다
    kb.py save <파일...>           색인을 다시 만들고 바꾼 문서를 검사한다
    kb.py check                    KB 전체를 검사한다
    kb.py gaps                     잘 못 찾은 질문을 본다
    kb.py where                    어느 KB 를 쓰는지 본다
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kb_check
import kb_search
from kb_core import KbError, git, is_git, load_docs, nfc, resolve

STATE = Path(os.environ.get("KB_STATE") or Path.home() / ".local/state/kb")


def log_query(name: str, query: str, result: kb_search.Result, weak: bool) -> None:
    """질문과 1위 문서만 이 컴퓨터에 남긴다. 실패해도 검색은 계속한다."""
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        row = {"at": dt.datetime.now().isoformat(timespec="seconds"), "q": kb_search.mask(query)[:200],
               "top": result.kb[0].doc.rel if result.kb else None, "weak": weak, "missing": result.missing}
        with open(STATE / f"{name}.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kb", help="등록한 이름이나 경로")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("find")
    p.add_argument("query", nargs="+")
    p.add_argument("-n", type=int, default=5)
    p.add_argument("--no-records", action="store_true")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("similar")
    p.add_argument("query", nargs="+")
    p = sub.add_parser("save")
    p.add_argument("files", nargs="+")
    p.add_argument("--confirmed", action="store_true", help="보호 문서 변경을 사용자가 확인했다")
    sub.add_parser("check")
    p = sub.add_parser("gaps")
    p.add_argument("--days", type=int, default=30)
    sub.add_parser("where")
    args = parser.parse_args()
    kb = resolve(args.kb)

    if args.cmd == "where":
        print(f"{kb.name}\t{kb.root}\n기록\t{', '.join(kb.records) or '없음'}\n자동 커밋\t{'켬' if kb.auto_commit else '끔'}")
        return 0

    if args.cmd in ("find", "similar"):
        query = " ".join(args.query)
        errors: list = []
        result = kb_search.find(kb, query, getattr(args, "n", 5), args.cmd == "find" and not args.no_records, errors)
        if args.cmd == "similar":
            for hit in result.kb:
                for _, section in hit.sections[:2]:
                    print(f"{hit.doc.rel}:{section.line} — {section.heading}")
        elif args.json:
            row = lambda h: {"path": h.doc.rel, "score": round(h.score, 2), "line": h.sections[0][1].line, "heading": h.sections[0][1].heading}
            print(json.dumps({"kb": [row(h) for h in result.kb], "records": [row(h) for h in result.records], "missing": result.missing}, ensure_ascii=False))
        else:
            text = kb_search.render(kb, result)
            print(text)
            best = max((kb_search.coverage(h, result.terms, result.kb_index) for h in result.kb[:3]), default=0)
            log_query(kb.name, query, result, best < 0.4)
        for rel, why in errors:
            print(f"읽지 못한 문서: {rel} ({why})", file=sys.stderr)
        return 2 if errors else 0

    if args.cmd == "gaps":
        path = STATE / f"{kb.name}.jsonl"
        since = (dt.datetime.now() - dt.timedelta(days=args.days)).isoformat()
        rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []
        rows = [r for r in rows if r["at"] >= since]
        weak = [r for r in rows if r["weak"]]
        print(f"최근 {args.days}일: 질문 {len(rows)}개, 잘 못 찾은 것 {len(weak)}개")
        latest = {r["q"]: r for r in weak}  # 같은 질문은 마지막 것만
        for r in list(latest.values())[-40:]:
            print(f"- {r['at'][:10]} {r['q']}" + (f" (없는 말: {', '.join(r['missing'])})" if r["missing"] else ""))
        return 0

    files = None
    if args.cmd == "save":
        files = set()
        for raw in args.files:
            path = Path(raw).expanduser()
            path = path if path.is_absolute() else (kb.root / path if (kb.root / path).exists() or not path.exists() else path)
            try:
                files.add(nfc(path.resolve().relative_to(kb.root).as_posix()))
            except ValueError:
                raise KbError(f"KB 밖의 파일이다: {raw}")
        kb_check.write_index(kb)
    findings = kb_check.run(kb, files)
    stop = [f for f in findings if f.level == "error" and not (f.code == "보호" and getattr(args, "confirmed", False))]
    for f in sorted(findings, key=lambda f: (f.level != "error", f.rel, f.line or 0)):
        print(f"[{'고칠 것' if f in stop else '참고'}] {f.rel}{':' + str(f.line) if f.line else ''} {f.code}: {f.text}")
    print(f"검사: 고칠 것 {len(stop)}, 참고 {len(findings) - len(stop)}")
    if args.cmd == "save" and not stop and kb.auto_commit and is_git(kb.root):
        # 다른 작업의 변경을 섞지 않으려고 넘겨받은 파일과 색인만 커밋한다.
        paths = sorted(files | {"index.md"})
        git(kb.root, "add", "-A", "--", *paths, check=True)
        if git(kb.root, "diff", "--cached", "--quiet", "--", *paths).returncode:
            names = ", ".join(Path(p).stem for p in sorted(files))
            git(kb.root, "commit", "-q", "-m", f"kb: {names[:100]}", "--", *paths, check=True)
            print("커밋함: " + git(kb.root, "log", "-1", "--format=%h %s").stdout.strip())
    return 1 if stop else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KbError as exc:
        print(f"KB 오류: {exc}", file=sys.stderr)
        sys.exit(2)
