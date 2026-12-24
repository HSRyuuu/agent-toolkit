# kb

Markdown 지식베이스에서 질문 문장으로 답을 찾고, 새로 확정된 지식을 제자리에 쌓는 스킬이다.

- Python 3.9 이상이면 된다. 설치할 패키지가 없다.
- 문서는 평범한 Markdown 이다. 도구가 없어도 읽고 고칠 수 있다.
- 색인 파일이나 서버가 없다. 검색할 때마다 문서를 바로 읽는다.

```text
kb find "질문 문장"      KB 와 기록 폴더에서 찾는다
kb similar "적을 내용"   이미 적힌 절을 찾는다
kb save <파일...>        문서 목록을 다시 만들고 검사한다
kb check                 KB 전체를 검사한다
kb gaps                  잘 못 찾은 질문을 본다
```

| 파일 | 내용 |
|---|---|
| [`SKILL.md`](./SKILL.md) | 에이전트가 찾고 쌓는 순서 |
| [`references/structure.md`](./references/structure.md) | 문서의 역할, 머리말, 적는 형식 |
| [`references/setup.md`](./references/setup.md) | 등록, 새 KB, 옛 KB 옮기기 |
| `scripts/test_kb.py` | 시험. `python3 scripts/test_kb.py` |

처음이면 "kb 를 처음 설정해줘" 라고 말한다.
