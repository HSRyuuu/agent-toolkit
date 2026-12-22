# Write Mode

## Contents

- Overview
- Fast Path vs Full Path
- Core Principles
- Required First Reads
- Optional Obsidian Skill Use
- Input Handling
- Ownership and Evidence
- Fact Check Gate
- Ambiguity Gate
- Multi-document Write
- Security Gate
- Agent Edit Mode Gate
- Document Washing Protocol
- Write Modes
- Index And Log
- Completion Report

## Overview

Add knowledge to a Markdown KB as curated source-of-truth documents. The
maintained document is the truth surface.

**Shared rules:** Read [`conventions.md`](./conventions.md) completely and follow
its rules for KB root resolution, frontmatter, `agent_edit_mode`, uncertainty markers,
`index.md` / `log.jsonl`, security, setup, folder structure, and migration.

If this is the user's first KB write or no registered root resolves, switch to
the config bootstrap in [`manage.md`](./manage.md). Every KB root must be registered before writing.

## Fast Path vs Full Path

Most writes are small. Do not run the full ritual for a one-line note.

- **Fast path** (default): the input is a single topic, contains no
  security-sensitive candidate, and has an obvious owning document (or clearly
  needs one new document). Steps: resolve root → metadata query → read the target
  document → fact check gate → one security scan → write → run the completion
  checks. Skip the routing table and washing prompt; apply their spirit inline.
- **Full path**: use the sections below (Ambiguity Gate, Multi-document Write,
  Security Gate, Document Washing) when the input spans multiple topics, trips a
  security candidate, needs large restructuring, or conflicts with existing facts.

## Core Principles

- Preserve facts, numbers, dates, names, conditions, uncertainty, and user intent.
- Do not mix confirmed facts with guesses. Use the canonical uncertainty markers
  from conventions.
- Follow the conventions Security Principles storage restrictions; do not store
  sensitive values without explicit user approval (see Security Gate).
- Prefer one focused document per topic, system, procedure, decision, or working
  context.
- Update existing documents when the input changes or extends an existing topic;
  create a new document when the input is a distinct topic someone would search
  for later.
- If provenance matters, record a safe `source` value in frontmatter or a short
  body note rather than storing raw source copies.
- Archive retired documents per the Archived Documents rules in [`manage.md`](./manage.md).

## Required First Reads

Before writing:

1. Resolve the KB root and read local root guidance per the conventions Root
   Resolution rules; if no root resolves, stop and switch to the
   [`manage.md`](./manage.md) config bootstrap.
2. Run `kb_meta_search.py --query <terms> --limit 10` to find candidate owners.
   Use `--content` for code identifiers and when metadata does not identify an
   owner. Check `--scope all` before creating a duplicate of an existing draft.
3. Read `index.md` only when a repository-wide overview is actually needed.
4. Read relevant directory `README.md` files when choosing a folder (intent, not
   inventory).
5. Read relevant existing documents before deciding create/append/merge.
6. Check each target document's `agent_edit_mode` before drafting edits.

If the KB has project-local add/search/security/writing rules, follow those over the generic defaults here.

## Optional Obsidian Skill Use

When a write needs Obsidian-specific behavior (wikilinks, embeds, callouts,
`.base` views, `.canvas` maps, vault CLI operations, or web-page extraction),
route the Obsidian-specific part through the skill table in
[`obsidian-skills.md`](./obsidian-skills.md). The write mode stays responsible
for document ownership, factual preservation, the security gate, washing, and
index/log updates. Plain Markdown KB writing must work without these skills;
do not use them just because a KB has `.obsidian/`.

## Input Handling

| Input | Action |
|---|---|
| Pasted text | Treat the provided text as the source context. |
| Local file path | Read the file, then write a curated KB document or update. Do not copy the source into `_raw/`. |
| URL | Read/extract the useful content if available, then store only the curated result and safe source reference. |
| Archive request | Move the document to top-level `_archived/<filename>.md`, set `agent_edit_mode: read_only`, then regenerate `index.md` and append to `log.jsonl` if maintained. |
| Stub or unfinished document | Move it to `_inbox/stubs/` when it only names a future topic or says "to be written". Do not leave it in a normal topic folder where it may look authoritative. |
| Broad question | Do not add. Switch to [`search.md`](./search.md) unless the user explicitly asks to file the answer back. |
| Ambiguous note | Choose the most natural location. If no owner is defensible and `_inbox/` exists, file it there and report the temporary route. |

## Ownership and Evidence

One document owns each independently maintained answer. A topic hub owns
navigation and boundaries; detailed pages own their rules and procedures.
When a new fact changes a summary or a linked current-state page, read and update
that owning page too. Preserve historical ticket snapshots as historical evidence;
duplicate ownership applies to maintained KB facts, not immutable work records.

Record safe provenance and the relevant scope: source file/symbol and known
revision for code; environment, date/period and conditions for data observations.
Do not upgrade a sample observation, proposal, or partial trace into a universal
claim. Preserve dates, negations and exceptions during washing.

Assign optional `status` per conventions/local rules. An unresolved contradiction
can be preserved as a labeled draft with both safe sources; do not silently
replace the maintained answer. An ownerless safe note goes to `_inbox/` with a
short body note explaining what needs confirmation before promotion.

## Fact Check Gate

Applies to both the fast and full path. Before adding or changing a claim about
code behavior, a condition or rule, or a measured number, confirm it at its
source. A user's or agent's statement and the existing KB text are not proof.

1. List the claims the edit adds, changes, or keeps in the rewritten passage.
2. Read the source yourself: follow code from entry point to the final query or
   action, and re-run or trace the query behind a number. Check that column and
   field names match the real schema, not only the code's property names.
3. If local guidance or the user's instructions name a verification skill, use it
   for this step.
4. Write only what was confirmed. Correct a wrong neighboring claim that the check
   exposed in the same passage. Keep an unconfirmed claim out, or label it with
   the uncertainty markers from conventions when the user wants it recorded.
5. Report what was confirmed, what changed, and what could not be checked.

Skip this gate for typo, link, formatting, index, and move-only edits, and for
personal notes or decisions whose only source is the user.

## Ambiguity Gate

Do not ask by default, but pause before writing when a wrong choice could lose meaning or scatter ownership.

Ask only when:

- several existing documents could own the same fact
- the user asks for a merge but the target section is unclear
- the input conflicts with existing facts and the current source of truth is not obvious

When asking, state what is ambiguous and propose the smallest useful options. Preserve all input until the user decides.

## Multi-document Write

Use this when one input contains multiple durable knowledge units.

1. Split the input into the smallest useful units by topic, system, procedure, decision, or working context.
2. For each unit, choose one route:
   - `merge`: update an existing source-of-truth document
   - `append`: add to an intentionally accumulating document
   - `create`: make a new document when no existing document naturally owns it
   - `skip`: do not store broad questions, duplicates, or unsafe details
3. Run metadata/body queries as needed, then read relevant directory `README.md` files and
   candidate target documents before final routing.
4. Route clear units directly when there is no content conflict, security gate
   issue, or protected edit-mode issue.
5. Route a safe but ownerless unit to `_inbox/` when available and report it.
   Ask only when candidate documents disagree about source-of-truth ownership or
   no safe fallback exists.

Candidate routing format:

| Unit | Candidate target | Route | Why this target | Decision needed |
|---|---|---|---|---|
| Short unit label | `path/to/doc.md` or new path | `merge/create/append/skip` | One-line reason | Ask the user to choose or confirm |

Do not scatter facts across documents by guessing. Preserve the original input until the user resolves ambiguous routing.

## Security Gate

Pause and ask before writing when the input or target document matches the
conventions Security Principles storage-restriction list.

Ask with value-free wording:

```text
문서에 넣기 전에 보안 확인이 필요합니다.

- 후보: [값을 직접 반복하지 않고 종류와 위치만]
- 위험: [유출 시 문제]
- 권장: [마스킹/요약/제외/확인 필요]

원문 그대로 포함할까요, 마스킹/요약해서 남길까요, 아니면 제외할까요?
```

Use this internal review prompt before every write:

```text
Security review:
1. Does the input or target document include credentials, secrets, internal access details, private infrastructure, personal data, customer/partner identifiers, or exploit-level vulnerability details?
2. If yes, classify the candidate conservatively and stop before writing. Do not repeat the sensitive value. Ask whether to keep, mask, summarize, or exclude it.
3. If no, continue.
4. Before the final write, scan the draft again for unapproved sensitive values.
```

Redaction rules:

- Passwords, tokens, secrets, private keys, API keys, cookies, and sessions are not stored verbatim by default. Use `[REDACTED]`, `[token omitted]`, or a local-language equivalent when a marker is useful.
- Internal hosts, IPs, production/staging endpoints, database connection details, VPN/SSH/RDP details, and admin URLs require explicit approval if exact values are necessary. Usually summarize them by role, such as `internal API server`, `production database`, or `VPN-only service`.
- Preserve procedural knowledge, but summarize or withhold steps that would enable privilege bypass, unauthorized access, or exploitation.
- Keep only the minimum necessary personal/account/customer/partner context.
- If new input reveals that existing KB content already contains sensitive values, ask whether to clean the existing document before adding more.
- If redaction would make the document misleading or unusable, mark the gap as `needs confirmation` or the local equivalent.

Completion check:

- No unapproved secret, credential, key, token, session, or password remains.
- Exact internal hosts/IPs/URLs/account identifiers have an approval reason if retained.
- Sensitive procedures are not more detailed than necessary.
- Redacted sections still preserve the useful meaning or explicitly mark the missing context.

## Agent Edit Mode Gate

Apply the authoritative `agent_edit_mode` rules from conventions (Agent Edit
Mode) before drafting edits. Write-specific note: for `append_only` additions,
prefer `>` blockquotes for commentary.

In a git-backed KB, after writing and before completion or any git action, run
the Git Guard from conventions (`scripts/check_agent_edit_mode.py`), scoped with
`--files` to the documents this task touched. If it reports a violation, stop,
name the protected file, and ask whether the change was intentional.

In a non-git KB, the guard cannot compare against tracked history. Respect the field directly and ask before any protected change.

## Document Washing Protocol

Apply this internal prompt when turning rough input into a KB document:

```text
Document wash:
1. Preserve facts, numbers, conditions, dates, names, responsibility boundaries, technical terms, conclusions, and user intent.
2. Improve sentence length, duplicate phrasing, heading hierarchy, list structure, table structure, and reading order.
3. Do not add facts, background knowledge, stronger claims, or inferred conclusions.
4. Keep uncertainty visible with `확인 필요`, `미정`, `추정`, or `과거 정보`.
5. Prefer conservative work-document tone unless local rules say otherwise.
6. Use tables only when they improve scanning or comparison.
7. Final check: the title, headings, and lists should let a reader understand the document quickly without losing the original meaning.
```

Default editing level:

- Light wash: preserve order and meaning; fix wording, duplication, and clarity.
- Structure wash: reorganize headings, sections, lists, or tables when the input is long or scattered.
- Tone wash: change tone only when the user or local rules request it.

Preservation rules:

- Do not fill missing background from general knowledge.
- Keep negations, limitations, exceptions, dates, numbers, owners, system names, and responsibility boundaries intact.
- If a phrase carries the author's intent or local working context, do not erase it just to make the prose smoother.
- If the user asks for "only typos", "expression only", or "preserve as much as possible", narrow the edit.
- If the user asks for "make it readable", "document style", or "report style", improve structure and flow while preserving meaning.

## Write Modes

### Create New Document

Use when no existing document naturally owns the topic.

- Choose the most natural filename language.
- Follow the target folder's `README.md` when present.
- Korean business docs: `한글_파일명.md`.
- English technical terms: `lower-kebab-case.md`.
- Add YAML frontmatter using the schema in conventions (Frontmatter) when the KB
  uses it.

### Merge Into Existing Document

Use when the new input updates current knowledge.

- Read the full relevant section first.
- Respect `agent_edit_mode` before merging; `read_only` cannot be merged into, and `append_only` can only receive additive notes.
- Preserve existing facts unless the new input clearly supersedes them.
- If new and old information conflict, do not silently choose; mark the conflict and what needs confirmation.
- Update `updated` when the KB uses that frontmatter field and the file is `editable`; for `append_only`, add an update note instead unless the user approves changing frontmatter.

### Append To Existing Document

Use when the document intentionally accumulates dated notes, examples, or change history.

- Add the new material where it fits the existing structure.
- For `append_only`, preserve the original text exactly and add content around it without rewriting it.
- Avoid repeating the same fact in multiple sections.
- Include exact dates when dates affect meaning.

### Archive Existing Document

Use when the user wants to retire a KB document without deleting it.

- Follow the `_archived/` rules from [`manage.md`](./manage.md).
- Preserve the original filename unless `_archived/` already has that file.
- Keep the document content intact except for the minimum frontmatter change needed to set `agent_edit_mode: read_only`.
- Do not invent extra archive metadata unless local KB rules require it or the user asks.

### Move To Inbox Stub

Use when a document is only a placeholder and does not yet contain maintained knowledge.

- Move it under top-level `_inbox/stubs/`.
- Keep or add frontmatter so it remains searchable.
- Add tags such as `inbox` and `stub` while preserving useful topic tags.
- Regenerate `index.md` after the move. The generator files it under the labeled `_inbox/` section on its own; do not move the row by hand.
- When the stub becomes a real document, move it to the owning folder, update `summary`, `tags`, and related links, then regenerate `index.md` and append to `log.jsonl` if maintained.

### Related Document Links

Add a small related-documents section when it improves human navigation and search follow-up.

Best candidates:

- a concept/system page and its usage/procedure page
- an architecture page and a troubleshooting page
- a glossary page and a domain/system page that depends on the term

Keep links selective. Do not bulk-add wikilinks or graph-style links. Use normal Markdown links unless local Obsidian rules say otherwise.

## Index And Log

After successful writes, run this automatic completion sequence without asking:

1. Regenerate `index.md` if present. Do not hand-edit its Documents catalog — it
   is generated from frontmatter per conventions (index.md).
   - Run `scripts/kb_build_index.py --write <root>` with the runtime from
     [`getting-started.md`](./getting-started.md).
   - Verify with `--check` (exit 1 means still out of date).
   - Fix a wrong row by correcting that document's frontmatter and regenerating,
     never by editing the row.
2. In a non-git KB, append one JSON object to `log.jsonl`. In a git-backed KB,
   use Git history and do not duplicate the entry unless local rules explicitly
   maintain both.
3. Run `check_agent_edit_mode.py --files <touched Markdown>` in git-backed KBs.
4. Run `kb_lint.py <root> --files <touched Markdown>` for scoped checks, adding
   `--require-status` when the local KB requires it. Run full lint after moves or
   deletions and at migration-batch completion; inspect incoming links to moved
   paths. Distinguish existing findings from regressions caused by this write.
5. Search again using one realistic user phrase and one alternate phrase or code
   identifier. Use `--content` and `--scope all` when applicable. Verify the new
   answer/section is discoverable; fix the title/summary/alias only when that
   field should genuinely contain the term. Do not stuff body tokens into aliases.

Every write that adds, moves, renames, or deletes a document needs step 1. Skipping
it is what makes a catalog drift: manage and lint regenerate, so a write that
hand-edits instead leaves the two out of sync and the next `--check` fails.

If `index.md` does not exist, do not create it unless the user asked for KB
setup/management or local rules require it. Create a missing `log.jsonl` only
for a non-git KB. A history problem never blocks the document write itself.

When the user commits KB work in a git-backed KB, suggest the commit-message convention from conventions (Work History).

## Completion Report

Report briefly:

- created/modified files
- mode used: create, merge, append
- routing summary when one input was split across multiple documents
- any index/log updates
- `agent_edit_mode` guard result when protected files were touched
- security-sensitive items excluded or masked
- remaining `확인 필요` items

Do not claim the KB is fully up to date unless the index, applicable history
trail, related documents, edit guard, and lint result were checked.
