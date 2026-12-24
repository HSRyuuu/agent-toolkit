# 설정

## 등록

`~/.config/kb/kb-config.json` 한 파일이다. 내용을 보이고 확인받은 뒤 쓴다.

```json
{
  "kbs": {
    "notes": {
      "path": "~/KnowledgeBase",
      "records": ["~/work-log", "~/tickets"],
      "auto_commit": false
    }
  },
  "default": "notes"
}
```

| 키 | 뜻 |
|---|---|
| `path` | KB 폴더. 경로 문자열만 적어도 된다: `"notes": "~/KnowledgeBase"` |
| `records` | 함께 찾을 기록 폴더. 읽기만 한다. 결과의 "기록" 칸에 나온다 |
| `auto_commit` | `true` 면 `kb save` 가 넘겨받은 파일과 색인만 커밋한다. push 는 하지 않는다. 사용자가 켜 달라고 했을 때만 켠다 |

KB 를 고르는 순서는 `--kb` → 지금 폴더가 속한 KB → `default` 다. 등록하지 않은 폴더는 읽지도 쓰지도 않는다.

## 새 KB

1. 폴더를 만들고 등록한다.
2. `templates/AGENTS.md` 를 KB 루트에 복사해 그 KB 만의 규칙을 적는다.
3. 첫 문서를 [`structure.md`](structure.md) 에 맞춰 쓰고 `kb save` 를 돌린다. `index.md` 가 생긴다.

폴더는 첫 문서가 생길 때 만든다: `topics/<주제>/`, `reference/`, `work/`, `_inbox/`, `_archived/`.

## 다른 이름

`_synonyms.txt` 는 KB 루트에 둔다. 한 줄에 같은 뜻의 말을 쉼표로 적는다. `#` 뒤는 설명이다.

```text
결제사, PG, 페이먼트
레디스, redis, 캐시
```

문서 하나에만 해당하는 이름은 그 문서의 `aliases` 에 적는다.

## 옛 KB 옮기기

1. git 이면 새 브랜치나 워크트리에서 한다. 원본 폴더는 건드리지 않는다.
2. 자주 묻는 질문 20개쯤을 정답 문서와 함께 먼저 적어 두고 `kb find` 로 재 본다.
3. 문서마다 `type` 을 붙인다. `kb check` 가 빠진 것을 알려 준다.
4. 역할이 섞인 문서를 덜어내고, 겹치는 사실의 주인을 정한다.
5. 같은 질문으로 다시 잰다. 못 찾게 된 질문이 있으면 고친다.

## 남는 것

`kb find` 는 질문과 1위 문서 이름을 `~/.local/state/kb/<이름>.jsonl` 에 적는다. 이 컴퓨터에만 있고 `kb gaps` 가 읽는다.
