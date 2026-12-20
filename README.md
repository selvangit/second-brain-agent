# Second Brain Agent

Local-first personal AI agent / second brain. Capture links, notes, code tricks; it organizes them into Markdown notes (Obsidian-compatible), indexes for search, and can run tryouts in a sandbox with approval gates.

## Quick start
```bash
python3 -m second_brain capture "Claude Code cost trick: use /compact" --tag claude-code
python3 -m second_brain ingest inbox/
python3 -m second_brain reindex
python3 -m second_brain ask "claude code cost"
python3 -m second_brain tryout notes/<note>.md --approve
```

Run `reindex` after `git pull` or after adding/editing notes by hand: it rebuilds the search index from existing `notes/*.md` without creating new notes. The index (`second_brain.db`) is local and not tracked by git, so a fresh clone needs one `reindex` before `ask` finds anything.

## Design
- Capture -> Organize (summarize/tag/link) -> Store (Markdown + SQLite FTS) -> Recall (search + answer with sources) -> Tryout (sandbox run, PASS/FAIL evidence)
- Local-first: no cloud required. Optional LLM via Ollama (local) or any OpenAI-compatible endpoint via env vars.
- Enterprise-safe: approval gate before executing code, audit log, no secrets in notes, generic (no company data).

## Config (optional)
```bash
export SECOND_BRAIN_LLM_URL=http://localhost:11434/v1
export SECOND_BRAIN_LLM_MODEL=llama3.1
export SECOND_BRAIN_LLM_KEY=local
```
Without LLM, rule-based tagging/summary still works.
