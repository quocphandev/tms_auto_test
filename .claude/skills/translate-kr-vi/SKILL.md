---
name: translate-kr-vi
description: Translate or gloss Korean-language content into Vietnamese inside this HanSung ERP project's requirement docs, TDs, and Q&A/OpenIssues files — and, critically, catch and fix the "glued text" bug where a Korean word ends up stuck directly to an adjacent Vietnamese/English word with no space (e.g. "từng거래처", "phát주", "công장"). Use this skill whenever the user asks to add Vietnamese translations next to Korean terms, rà soát/dịch thuật ngữ tiếng Hàn inside an existing bilingual doc, or reports that Korean and Vietnamese text look mashed together / dính liền / glued in a doc. Also applies going forward (added 2026-08-08, explicit user instruction) to any FRESH Vietnamese-language output this project produces — chat replies, Jira comment drafts, Q&A summaries, analysis writeups — not only edits to existing files: any Korean business/domain term used inside Vietnamese prose must carry a Vietnamese gloss on first use, because a Vietnamese reader cannot be assumed to understand bare Korean. Also use it proactively as a final check after any bulk find-and-replace or translation pass on a bilingual KR/VI document, even if the user didn't ask for verification — this bug has recurred multiple times in this project's docs after prior edits. For a full first-pass translation of a whole document that doesn't have a "_VI"/"_KO" version yet, use the ai-translate-doc skill instead — this skill is for fixing/glossing terms in place, not producing a new translated file from scratch.
---

# Translate Korean → Vietnamese in HanSung ERP docs

## Why this skill exists

This project's requirement docs (`docs/requirements/Module */`) are written by a Korean team (HanSung/Douzone) and read by a Vietnamese dev team. Korean terms get glossed inline in Vietnamese rather than fully replaced, because menu IDs, table/column names, and business terms need to stay traceable to the Korean source (TD, Jira, `.ewp` files) — a pure translation would break that traceability.

**This is not only a fix-existing-file rule.** It governs any Vietnamese-language output produced in this project going forward — chat responses, Jira comment drafts, `*_OpenIssues.md` Q&A entries, analysis summaries — the same way it governs editing an existing bilingual doc. Before sending Vietnamese-language prose that references a Korean business/domain term, check it against the "Gloss format" section below; don't rely on the reader already knowing the Korean.

A specific bug has appeared at least twice in this project's docs: a Korean word ends up **glued directly to the neighboring Vietnamese/English word with no space**, e.g. `từng거래처`, `phát주`, `công장`. This happens two ways:

1. **Pre-existing corruption**: somewhere in this doc's history, a find-and-replace swapped part of a Sino-Korean reading (e.g. `공` → `công`, `발` → `phát`) but left the rest of the Korean word (`장`, `주`) stuck to it with no separating space — producing nonsense hybrids like `công장` (should be `공장`, nhà máy) or `phát주` (should be `발주`, đặt hàng).
2. **Introduced while glossing**: when adding a `(Vietnamese gloss)` next to a Korean term programmatically, it's easy to butt the gloss right up against the Korean text without a space, especially mid-sentence.

Because these look like normal text at a glance (they don't break Markdown, tables, or grep for the Korean term alone), they survive casual review. Don't assume a document is clean just because it "reads fine" — check it mechanically.

## When generating fresh Vietnamese content (not editing a file)

If you're writing new Vietnamese prose in this project (a chat answer, a Jira comment draft, a Q&A list) rather than editing an existing doc, apply the gloss rule as you write instead of running the file-based workflow below: every bare Korean business/domain term (기준수량, 처리수량, 고정값, 필수, 선택, 개발목록, etc.) gets `Korean_term (Vietnamese gloss)` on first use in that message. IDs/table/column names (`INTL_DOC_NO`, `TD_PU_010`, `PU_PURRCV_IF`) are not Korean words and don't need glossing. Skip straight to "Gloss format" and "What NOT to translate" below for the exact convention.

## Core workflow (editing an existing file)

1. **Read the target file(s) in full first.** Don't spot-fix based on the one example the user gives you — that example is almost always just the first thing they noticed, not the only instance. Every time this bug has come up in this project, there were multiple other instances in the same file.

2. **Find every Korean term without a nearby Vietnamese gloss.** Grep for the Hangul Unicode range (`[가-힣]`) to list every line containing Korean, then check each one: does it already have a `(Vietnamese translation)` next to it? If not, add one. Keep existing glosses' capitalization/wording consistent across the file (e.g. if you introduce `Tồn kho khả dụng` for `가용재고` once, use that exact phrase everywhere else it appears, not a paraphrase).

3. **Run the glued-text regex check — this is the step that actually catches the bug.** A Korean syllable directly adjacent to a Latin/Vietnamese letter (no space, no punctuation between them) is never correct in these docs — Korean is always either fully separate or followed by a space then its gloss in parentheses. Use ripgrep with this pattern (covers Vietnamese diacritics both directions):

   ```
   [a-zàáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ][가-힣]|[가-힣][a-zàáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ]
   ```

   Run it with `output_mode: content, -o: true` so you see the exact matched fragment plus line number, not just which files matched — you need to see `g거` or `o준` etc. to find the fragment in context. Every match is a bug: insert a space (and a gloss if there isn't one nearby already).

4. **Re-run the same regex after your edits, on the same file.** Zero matches is the actual success criterion here — not "I fixed the ones I noticed." Treat a nonzero result after your edit pass as a signal to keep going, not as noise.

5. **Watch for the same corruption pattern reappearing elsewhere in the repo.** If you find `공장` → `công장` corruption in one file, grep siblings/related files (`SCM_requirements_analysis.md`, its `_VI.md` counterpart, `OpenIssues.md` files in the same folder) for the same broken pattern — it's often not isolated to the one file the user pointed at.

## What NOT to translate

Keep these in Korean/as-is — translating them breaks traceability to the source system and to Jira/GitLab:

- Menu IDs and Design IDs (`SHPSDR00100_Z20660`, `IMCICM00900`)
- Table and column names (`SD_SO_DTL_Z20660`, `COMPANY_CD`)
- SQL/formula fragments (`가용재고 = 현재고 − 출고예정 + 입고예정` — gloss each term once, don't rewrite the formula in Vietnamese)
- File names (`.docx`/`.xlsx`/`.ewp` — these are literal paths, not prose)
- Person names (`권수형`, `정세아`)

Do translate/gloss: business/domain terms (품목, 거래처, 저장위치, 가용재고...), section/field labels in TDs, and status words that appear in prose (진행중, 확정, 미확정).

## Gloss format

Match the style already used across this project's docs: `한국어_용어 (Bản dịch tiếng Việt)` — Korean term first, Vietnamese gloss in parentheses immediately after, capitalized like a short title (`Tồn kho khả dụng`, not `tồn kho khả dụng`) the first time a term is introduced in a section, so it reads as a defined term rather than a stray lowercase phrase. Reuse the exact same gloss on later occurrences in the same document instead of re-wording it.

For dedicated Q&A / Open Issues files (the `*_OpenIssues.md` pattern used across `docs/requirements/Module */`), keep the VDC-style bilingual table columns (`ID | Module | Câu hỏi (tiếng Việt) | Câu hỏi (tiếng Anh/tiếng Hàn) | 상태 | 답변 | 비고 | 추가 답변`) — this skill is about fixing the Korean text inside cells, not about restructuring that table format.

## Example (from this project's actual history)

Before (bug): `khi phân bổ (배분) từ kho bảo thuế cho công장, quyền sở hữu kế toán chuyển sang công장`

After (fixed): `khi phân bổ (배분) từ kho bảo thuế cho 공장 (nhà máy), quyền sở hữu kế toán chuyển sang 공장 (nhà máy)`

Before (bug, user-reported): `수주 EA của từng거래처 / tổng수주`

After (fixed): `수주 (đơn hàng) EA của từng 거래처 (đối tác) / tổng 수주 (đơn hàng)`
