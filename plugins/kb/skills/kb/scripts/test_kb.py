#!/usr/bin/env python3
"""kb.py 시험. 임시 폴더만 쓴다. 실행: python3 test_kb.py"""

import json
import os
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kb_check
import kb_search
from kb_core import parse

HEAD = '---\ntitle: "{t}"\nsummary: "{s}"\ntype: {k}\naliases: [{a}]\nupdated: "2026-01-31"\n{x}---\n\n# {t}\n\n{b}\n'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kb-test-")).resolve()
        self.root, self.rec = self.tmp / "kb", self.tmp / "log"
        self.root.mkdir(), self.rec.mkdir()
        self.config(auto_commit=False)
        self.doc("topics/주문/주문.md", "주문", "주문 문서의 길잡이", "hub", "- [기준](./주문_데이터_기준.md)")
        self.doc("topics/주문/주문_데이터_기준.md", "주문 데이터 기준", "주문 건수를 세는 기준", "standard",
                 "## 대기 주문을 세나\n\n답: 세지 않는다. `ORDER_PENDING` 은 뺀다.\n정한 날: 2026-01-31\n\n"
                 "## 매출을 어떻게 더하나\n\n확인: 2026-01-30 · order-api@1a2b3c4 · `SalesService.sum`\n\n`sales_daily` 의 금액을 더한다.")
        self.doc("reference/redis.md", "레디스 키 이름", "캐시 키 앞말 규칙", "reference", "## 로컬 접두사\n\n로컬은 `dev::` 를 붙인다.", a="redis")
        (self.rec / "2026-01-05.md").write_text("# 일지\n\n## 장애\n\n창고 연동이 이모지 때문에 실패했다.\n", encoding="utf-8")

    def config(self, **extra):
        (self.tmp / "c.json").write_text(json.dumps({"kbs": {"t": {"path": str(self.root), "records": [str(self.rec)], **extra}}}))

    def doc(self, rel, t, s, k, b, a="", x=""):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(HEAD.format(t=t, s=s, k=k, b=b, a=a, x=x), encoding="utf-8")
        return path

    def kb(self, *args, cwd=None):
        env = {**os.environ, "KB_CONFIG": str(self.tmp / "c.json"), "KB_STATE": str(self.tmp / "state")}
        return subprocess.run([sys.executable, str(HERE / "kb.py"), *args], env=env, cwd=cwd or self.tmp, text=True, capture_output=True)

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                              text=True, capture_output=True, check=True).stdout

    def commit(self):
        self.git("init", "-q")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.com")
        self.kb("save", "topics/주문/주문.md")
        self.git("add", "-A")
        self.git("commit", "-qm", "first")

    def top(self, query):
        out = json.loads(self.kb("find", "--json", query).stdout)
        return (out["kb"] or [{}])[0].get("path"), out


class Find(Base):
    def test_sentence_finds_section(self):
        path, out = self.top("대기 중인 주문도 건수에 넣어서 세야 하나?")
        self.assertEqual(path, "topics/주문/주문_데이터_기준.md")
        self.assertEqual(out["kb"][0]["heading"], "대기 주문을 세나")

    def test_part_of_identifier_and_case(self):
        for query in ("order_pending", "PENDING", "salesservice", "SalesServ"):
            self.assertEqual(self.top(query)[0], "topics/주문/주문_데이터_기준.md", query)

    def test_typo_spacing_and_nfd(self):
        for query in ("대기주문", "대기 쥬문", unicodedata.normalize("NFD", "대기 주문")):
            self.assertEqual(self.top(query)[0], "topics/주문/주문_데이터_기준.md", query)

    def test_synonym(self):
        self.doc("topics/배송/배송.md", "배송", "배송 길잡이", "hub", "택배사를 고른다.")
        self.assertNotEqual(self.top("딜리버리")[0], "topics/배송/배송.md")
        (self.root / "_synonyms.txt").write_text("# 설명\n배송, 딜리버리\n", encoding="utf-8")
        self.assertEqual(self.top("딜리버리")[0], "topics/배송/배송.md")

    def test_records_are_apart(self):
        out = self.top("이모지 때문에 실패한 장애")[1]
        self.assertTrue(out["records"][0]["path"].endswith("2026-01-05.md"))
        self.assertFalse([h for h in out["kb"] if "2026-01-05" in h["path"]])

    def test_archive_goes_to_records(self):
        self.doc("_archived/옛_창고.md", "옛 창고", "옛 창고 기록", "record", "창고 번호는 셋이었다.", x="status: historical\n")
        out = self.top("창고 번호")[1]
        self.assertIn("_archived/옛_창고.md", [h["path"] for h in out["records"]])

    def test_absent_word_is_shown(self):
        out = self.kb("find", "렌터카 주문은 어떻게 세?").stdout
        self.assertIn("없는 질문의 말 — 렌터카", out)
        self.assertNotIn("주의:", self.kb("find", "대기 주문").stdout)

    def test_odd_queries_do_not_crash(self):
        for query in ("", " ", "?", "!!!", "ㅋㅋ", "🙂", "(", "a", "가", "*.md", "SELECT * FROM t WHERE a='b'", "주문 " * 300):
            result = self.kb("find", query)
            self.assertEqual((result.returncode, result.stderr), (0, ""), query)

    def test_checked_date(self):
        self.assertIn("확인 2026-01-30", self.kb("find", "매출을 어떻게 더하나").stdout)
        self.assertIn("확인일 모름", self.kb("find", "로컬 접두사").stdout)

    def test_child_section_inherits_checked_date(self):
        self.doc("reference/배송.md", "배송", "배송 규칙", "reference",
                 "## 요금\n\n확인: 2026-01-20 · a@1\n\n본문\n\n### 도서산간 추가요금\n\n추가로 받는다.\n\n## 반품 수거\n\n수거한다.")
        self.assertIn("확인 2026-01-20", self.kb("find", "도서산간 추가요금").stdout.split("\n2.")[0])
        self.assertIn("확인일 모름", self.kb("find", "반품 수거").stdout.split("\n2.")[0])

    def test_output_hides_secret(self):
        (self.rec / "a.md").write_text("# 접속\n\n관리 화면 비밀번호: zx81qq!\n계정 password=hunter22\n", encoding="utf-8")
        out = self.kb("find", "관리 화면 비밀번호").stdout
        self.assertIn("[가림]", out)
        self.assertNotIn("zx81", out)
        self.assertNotIn("hunter22", out)

    def test_broken_doc_is_reported(self):
        (self.root / "bad.md").write_text("---\ntitle: |\n  x\n---\n본문 hunter22", encoding="utf-8")
        result = self.kb("find", "주문")
        self.assertEqual(result.returncode, 2)
        self.assertIn("bad.md", result.stderr)
        self.assertNotIn("hunter22", result.stderr)

    def test_gaps(self):
        self.kb("find", "렌터카 반납 위치")
        self.assertIn("렌터카 반납 위치", self.kb("gaps").stdout)


class Where(Base):
    def test_unregistered_folder_is_refused(self):
        other = self.tmp / "other"
        other.mkdir()
        self.assertEqual(self.kb("--kb", str(other), "find", "주문").returncode, 2)
        self.assertEqual(self.kb("save", str(other / "x.md")).returncode, 2)
        self.assertFalse((other / "index.md").exists())

    def test_current_folder_does_not_replace_the_registered_kb(self):
        self.assertIn(str(self.root), self.kb("where", cwd=self.tmp).stdout)

    def test_nearest_registered_kb_wins_then_default(self):
        two = self.tmp / "two"
        two.mkdir()
        (self.tmp / "c.json").write_text(json.dumps({"kbs": {"t": str(self.root), "u": str(two)}}))
        self.assertIn(str(two), self.kb("where", cwd=two).stdout)
        self.assertEqual(self.kb("where", cwd=self.tmp).returncode, 2)


class Check(Base):
    def codes(self, *args):
        out = self.kb(*(args or ("check",)))
        return out.returncode, out.stdout

    def test_clean_after_save(self):
        self.assertIn("목록", self.codes()[1])
        self.assertEqual(self.codes("save", "topics/주문/주문.md")[0], 0)
        self.assertEqual(self.codes()[0], 0)

    def test_broken_link_after_move(self):
        os.rename(self.root / "topics/주문/주문_데이터_기준.md", self.root / "topics/주문/새_기준.md")
        code, out = self.codes("save", "topics/주문/새_기준.md")
        self.assertEqual(code, 1)
        self.assertIn("깨진 링크", out)

    def test_old_broken_link_elsewhere_does_not_block_save(self):
        self.doc("reference/옛것.md", "옛것", "옛 문서", "reference", "[없음](./없는_문서.md)")
        self.git("init", "-q"), self.git("add", "-A"), self.git("commit", "-q", "-m", "a")
        out = self.kb("save", "reference/redis.md")
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertIn("전부터 깨진 링크가 1건", out.stdout)
        self.assertEqual(self.kb("check").returncode, 1)
        os.rename(self.root / "topics/주문/주문_데이터_기준.md", self.root / "topics/주문/새_기준.md")
        out = self.kb("save", "topics/주문/새_기준.md")
        self.assertEqual(out.returncode, 1)
        self.assertIn("주문.md", out.stdout)

    def test_bad_header(self):
        self.doc("a.md", "가", "나", "essay", "다")
        (self.root / "b.md").write_text("머리말 없음", encoding="utf-8")
        out = self.codes()[1]
        self.assertIn("a.md 머리말: type", out)
        self.assertIn("b.md 머리말", out)

    def test_record_only_in_archive(self):
        self.doc("reference/r.md", "가", "나", "record", "다")
        self.doc("_archived/s.md", "가", "나", "howto", "다")
        self.assertEqual(self.codes()[1].count(" 자리:"), 2)

    def test_secret_forms(self):
        bad = ["비밀번호: abcd1234", "비번은 q1w2e3r4", "비밀번호 ab12cd", "password = hunter22", "비밀번호 ab****", "pwd: **cd12", "AKIA" + "A1B2C3D4E5F6G7H8"]
        good = ["비밀번호는 [REDACTED]", "비밀번호를 바꾼다", "password: ${DB_PASSWORD}", "비밀번호: 관리자에게 묻는다", "| password | 암호화한 값 |",
                "`password_hash` 컬럼", "api key 는 콘솔에서 만든다", "비밀번호: ****", "secret_key: <your-key>"]
        for line in bad:
            self.assertTrue(kb_check.secrets("x", line), line)
        for line in good:
            self.assertFalse(kb_check.secrets("x", line), line)

    def test_secret_value_is_not_printed(self):
        self.doc("a.md", "가", "나", "howto", "비밀번호: abcd1234")
        out = self.codes()[1]
        self.assertIn("비밀 값", out)
        self.assertNotIn("abcd1234", out)

    def test_read_only_korean_path(self):
        path = self.doc("work/잠긴_문서.md", "잠긴 문서", "요약", "howto", "원문", x="agent_edit_mode: read_only\n")
        self.commit()
        self.assertEqual(self.codes()[0], 0)
        path.write_text(path.read_text(encoding="utf-8").replace("read_only", "editable").replace("원문", "바꿈"), encoding="utf-8")
        self.assertIn("잠긴_문서.md 보호", self.codes()[1])
        self.assertEqual(self.codes("save", "work/잠긴_문서.md")[0], 1)
        self.assertEqual(self.codes("save", "--confirmed", "work/잠긴_문서.md")[0], 0)

    def test_append_only(self):
        path = self.doc("work/일지.md", "일지", "요약", "howto", "첫 줄", x="agent_edit_mode: append_only\n")
        self.commit()
        path.write_text(path.read_text(encoding="utf-8") + "\n더한 줄\n", encoding="utf-8")
        self.assertNotIn("보호", self.codes()[1])
        path.write_text(path.read_text(encoding="utf-8").replace("첫 줄", "고친 줄"), encoding="utf-8")
        self.assertIn("보호", self.codes()[1])

    def test_auto_commit_takes_only_given_files(self):
        self.commit()
        self.config(auto_commit=True)
        a = self.doc("reference/redis.md", "레디스 키 이름", "캐시 키 앞말 규칙", "reference", "바꿨다.")
        b = self.doc("topics/주문/주문.md", "주문", "다른 사람이 고치는 중", "hub", "중간")
        self.assertEqual(self.codes("save", str(a))[0], 0)
        changed = self.git("-c", "core.quotepath=false", "show", "--name-only", "--format=").split()
        self.assertEqual(changed, ["index.md", "reference/redis.md"])
        self.assertIn("주문.md", self.git("-c", "core.quotepath=false", "status", "--short"))
        self.assertTrue(b.exists())

    def test_ignored_files_stay_out(self):
        self.doc("private/x.md", "숨김", "숨김", "howto", "비공개 창고")
        (self.root / ".gitignore").write_text("private/\n")
        self.commit()
        self.assertNotIn("private/x.md", self.kb("find", "비공개 창고").stdout)


class Parse(unittest.TestCase):
    def test_forms(self):
        meta, body, offset = parse('---\na: "x: y"\nb: [1, "두, 개"]\nc:\n  - \'하나\'\n  - 둘\nd:\n---\n본문')
        self.assertEqual(meta, {"a": "x: y", "b": ["1", "두, 개"], "c": ["하나", "둘"], "d": ""})
        self.assertEqual((body, offset), ("본문", 8))

    def test_heading_in_code_is_not_a_section(self):
        rows = kb_search.split_sections("# 가\n## 나\n```\n# 주석\n```\n### 다\n끝", 0)
        self.assertEqual([r[0] for r in rows], ["가", "나", "나 > 다"])


if __name__ == "__main__":
    unittest.main()
