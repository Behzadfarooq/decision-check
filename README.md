# decision-check

A skill for Claude Code and Codex. Teams decide things in calls and chat, and later a person or an agent builds something that goes against them. Type `/decision-check` (Claude Code) or `$decision-check` (Codex), point it at a plan, a diff or a sentence and at your folders of transcripts, chat exports and notes, and it answers:

- which parts go against something already decided,
- which parts nobody has decided,
- which parts are backed by a decision,

each with who said it, when, the exact words, and the file and line.

```markdown
## Goes against a decision

- The plan keeps loan records for ninety days. Tomas chose ninety in March, then changed it to thirty in April.
  > "We keep them for thirty days from now on." · Tomas · 2026-04-06 · /records/2026-04-06 planning.md:9
  > "Keep loan records for ninety days, that's final." · Tomas · 2026-03-04 · /records/2026-03-04 weekly call.txt:2
```

**How it works:** the agent splits the plan into claims and searches your records for each in several wordings. `decisions.py` does the search with SQLite's full-text index. The agent reads around what it finds, judges what was really decided, and writes the report. Then `decisions.py` checks the report: a quote that is not word for word in that file, on that line, makes it fail, so an invented quote does not pass.

## Needs

- Claude Code or Codex.
- macOS or Linux (tested on macOS), Python 3.9 or newer, standard library only. SQLite's FTS5 search comes with most Python builds.
- Records as UTF-8 `.md`, `.txt`, `.srt` or `.vtt` files. Export PDFs, Word files and recordings to text first.

## Install

```bash
git clone https://github.com/Behzadfarooq/decision-check ~/.claude/skills/decision-check
mkdir -p ~/.agents/skills && ln -s ~/.claude/skills/decision-check ~/.agents/skills/   # also use it from Codex
```

With Codex only, clone it to `~/.agents/skills/decision-check` instead.

## Use

`/decision-check docs/plan.md against ~/calls and ~/notes`, or in your own words: "does this diff go against anything in ~/calls?" The agent's instructions are in [SKILL.md](SKILL.md). The two commands also work on their own:

```bash
python3 decisions.py search ~/calls ~/notes --for="loan records" --for="how long do we keep"
python3 decisions.py verify report.md
```

Tests: `python3 -m unittest test_decisions` in this folder.

## Known limits

- Tried so far on macOS: with a made-up team's records in both Claude Code and Codex, and with one real set of call transcripts in Claude Code.
- **The check proves the words, not the judgement.** It cannot tell whether they were a decision or a joke, who said them, when, or whether the agent left out the next sentence. Open the file at the line when it matters.
- **"Not decided" means not found** in the files that were read, with the searches listed. The search matches words and their English endings, not meaning.
- A file's date is the first full date in its name, otherwise in its first ten lines, and could be a date they mention. `03/04/2026` is not read, because it means two different days; neither are dates in other languages.
- One call saved in several formats comes up several times. Point at one of them, or raise `--limit`.
- Hidden files and links that lead out of the folders you give are not read.
- Languages written without spaces between words are searched poorly.

## What leaves your machine

- **`decisions.py` sends nothing.** It only reads, and its index lives in memory until the command ends.
- **What the agent reads goes to its provider:** the plan, the passages each search prints, and the parts of files it opens, to Anthropic from Claude Code or to OpenAI from Codex, under their terms for your plan. Point it only at records you may share with them.
- **What stays on your machine:** your records, unchanged, and the session your agent app saves as usual, which includes the passages it read.
