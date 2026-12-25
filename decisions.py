"""decision-check: find what people decided in their own records, and check that each quote of it is really there.

python3 -I decisions.py search <folder or file>... --for="words" [--for="other words"] [--limit=N]
python3 -I decisions.py verify <report.md>

search reads .md, .txt, .srt and .vtt files into a full-text index in memory and prints the best passages for each query.
verify reads a report in the format SKILL.md describes and fails unless each quote is in the file, on the line it cites.
Neither writes anything or uses the network.
"""
import argparse, datetime, os, re, sqlite3, sys, textwrap

SUBTITLES = (".srt", ".vtt")
TYPES = (".md", ".txt") + SUBTITLES
SIZE = 1200   # characters in a passage at most
# The start of a turn: "Name: words", "Name [12:03]", "**Name** (00:12:03)", "Name 12:03 PM", with or without a time before it.
TURN = re.compile(r"[\W\d_]*(?:[AaPp][Mm]\b[\W_]*)?(?![a-z])[^\W\d_][\w.'’-]*(?: [\w.'’-]+){0,3}[*_]*"
                  r"(?::[*_]*(?:\s|$)|\s*[\[(]\d?\d:\d\d|\s+\d?\d:\d\d(?::\d\d)?(?: ?[AaPp][Mm])?$)")
MONTH = r"(jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)(?:uary|ruary|ch|il|ust|ember|ober)?\.?"
YEAR = r"((?:19|20)\d\d)(?!\d)"
# Not 03/04/2026: it is 3 April to some and 4 March to others.
DATES = [(re.compile(r"(?<!\d)((?:19|20)\d\d)([-_./]?)(\d\d)\2(\d\d)(?!\d)"), (1, 3, 4)),
         (re.compile(r"(?<!\d)(\d\d?)(?:st|nd|rd|th)?[\s_-]+%s,?[\s_-]+%s" % (MONTH, YEAR)), (3, 2, 1)),
         (re.compile(r"(?<![a-z])%s[\s_-]+(\d\d?)(?:st|nd|rd|th)?,?[\s_-]+%s" % (MONTH, YEAR)), (3, 1, 2))]
QUOTE = re.compile(r'^[ \t]*> ["“](.*\w.*)["”] · .+? · .+? · (.+):(\d+)[ \t]*$', re.M)   # > "words" · who · when · file:line


def find_files(given):
    """The text files in the given files and folders, each once, and a line for every other file saying why not."""
    roots = [os.path.join(os.path.realpath(p), "") for p in given]
    found, skipped = {}, []
    for top in map(os.path.abspath, given):
        if not os.path.exists(top):
            sys.exit("decisions.py: %s does not exist." % top)
        walk = os.walk(top, onerror=lambda e: skipped.append(str(e)))
        if os.path.isfile(top):
            walk = [(os.path.dirname(top), [], [os.path.basename(top)])]
        for folder, dirs, files in walk:
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            for name in dirs + sorted(files):
                path = os.path.join(folder, name)
                real = os.path.realpath(path)
                inside = next((real[len(root):] for root in roots if os.path.join(real, "").startswith(root)), None)
                if inside is None:
                    skipped.append("%s is a link out of the given folders" % path)
                elif "/." in "/" + inside or os.path.isdir(real):
                    continue   # hidden, or a folder, whose files come up on their own
                elif not name.lower().endswith(TYPES):
                    skipped.append("%s is not one of %s" % (path, " ".join(TYPES)))
                else:
                    found.setdefault(real, path)
    return list(found.values()), skipped


def read_lines(path):
    """The file's (line number, text) pairs. Subtitles lose their cue numbers, times and tags, which nobody said."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            lines = [(number, line.strip()) for number, line in enumerate(f, 1)]
    except UnicodeDecodeError:
        raise OSError("%s is not UTF-8 text" % path) from None
    if not path.lower().endswith(SUBTITLES):
        return lines
    times = {number for number, line in lines if "-->" in line}
    return [(number, re.sub(r"</?(?:[A-Za-z]|\d\d:)[^<>]*>", "", re.sub(r"<v[^ >]* ([^>]+)>", r"\1: ", line))) for number, line in lines
            if line and not {number, number + 1} & times]


def passages(lines):
    """(first line, text) pairs: a speaker's turn, or neighbouring paragraphs under one heading, up to SIZE."""
    found, gap = [], False
    for number, line in lines:
        for piece in textwrap.wrap(line, SIZE):   # some exports put a whole call on one line
            room = SIZE // 2 if gap else SIZE   # so a long passage is cut between paragraphs, not inside one
            if not found or line.startswith("#") or TURN.match(piece) or len(found[-1][1]) + len(piece) >= room:
                found.append((number, piece))
            else:
                found[-1] = (found[-1][0], found[-1][1] + "\n" + piece)
        gap = not line
    return found


def date_in(text):
    """The first full date written in the text, as YYYY-MM-DD, or None."""
    dates = []
    for pattern, order in DATES:
        for m in pattern.finditer(text.lower()):
            year, month, day = (m.group(i) for i in order)
            month = month if month.isdigit() else "janfebmaraprmayjunjulaugsepoctnovdec".index(month[:3]) // 3 + 1
            try:
                dates.append((m.start(), datetime.date(int(year), int(month), int(day)).isoformat()))
            except ValueError:   # digits that are no date
                pass
    return min(dates)[1] if dates else None


def search(given, queries, limit):
    files, skipped = find_files(given)
    db = sqlite3.connect(":memory:")
    db.execute("CREATE VIRTUAL TABLE passages USING fts5(text, place UNINDEXED, date UNINDEXED, tokenize='porter')")
    read = 0
    for path in files:
        try:
            lines = read_lines(path)
        except OSError as e:
            skipped.append(str(e))
            continue
        read += 1
        written = date_in("\n".join(line for _, line in lines[:10]))
        date = date_in(os.path.basename(path)) or (written + " (from its first lines)" if written else "date unknown")
        db.executemany("INSERT INTO passages VALUES (?, ?, ?)",
                       ((text, "%s:%d" % (path, number), date) for number, text in passages(lines)))
    summary = "\n  ".join(["Files read: %d. Skipped: %d%s" % (read, len(skipped), "," if skipped else ".")] + skipped)
    if not read:
        sys.exit("decisions.py: nothing was searched. " + summary)
    shown = set()
    for query in queries:
        print("=== %s\n" % query)
        # Each word is quoted and holds no quote mark, so nothing typed is read as FTS5's query syntax.
        words = " OR ".join('"%s"' % word for word in re.findall(r"\w+(?:['’-]\w+)*", query))
        rows = db.execute("SELECT text, place, date FROM passages WHERE passages MATCH ? ORDER BY rank LIMIT ?",
                          (words or '""', limit)).fetchall()
        for row in rows:
            text, place, date = row
            print("%s · %s\n%s\n" % (place, date, "(shown above)" if row in shown else text))
            shown.add(row)
        if not rows:
            print("No passage has any of these words.\n")
    print(summary)


def plain(text):
    return " ".join(text.translate(str.maketrans("“”„«»‘’‚", "\"\"\"\"\"'''")).casefold().split())


def lines_with(words, lines):
    """The numbers of the lines on which these words start: the same words, whatever the spacing, case and quote marks."""
    text, starts = "", []
    for number, line in lines:
        if plain(line):
            starts.append((len(text), number))
            text += plain(line) + " "
    # Whole words only, so that "we can" is not found in "we can't", nor "refundable" in "non-refundable".
    found = re.finditer(r"(?<!\w)(?<!\w['-])%s(?!['-]?\w)" % re.escape(plain(words)), text)
    return [max(number for start, number in starts if start <= m.start()) for m in found]


def verify(report):
    with open(report, encoding="utf-8") as f:
        text = f.read()
    quotes, problems = QUOTE.findall(text), []
    for words, path, line in quotes:
        try:
            if os.path.samefile(path, report):
                raise OSError("%s is the report itself, which proves nothing" % path)
            at = lines_with(words, read_lines(path))
        except OSError as e:
            problems.append(str(e))
            continue
        if int(line) not in at:
            problems.append('"%s" is not at %s:%s, %s' % (words, path, line, "but at line %s" % ", ".join(map(str, at)) if at
                                                          else "nor anywhere else in that file"))
    problems += ["line %d is not a quote with its source: %s" % (number, line.strip())
                 for number, line in enumerate(text.split("\n"), 1) if line.lstrip().startswith(">") and not QUOTE.match(line)]
    sections = re.split(r"^## ", text, flags=re.M)
    decided = [section for section in sections if not section.startswith("Not decided")]
    problems += ["no quote under: %s" % item.split("\n")[0]
                 for section in decided for item in re.split(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+", section, flags=re.M)[1:] if not QUOTE.search(item)]
    if not quotes and decided == sections:
        problems.append("no quote and no \"Not decided\" section: not the format SKILL.md describes")
    if problems:
        sys.exit("\n  ".join(["decisions.py: %d problem(s) in %s:" % (len(problems), report)] + problems))
    print("Quotes checked: %d. Each is in its file, on the line cited." % len(quotes))


def main():
    parser = argparse.ArgumentParser(prog="decisions.py")
    commands = parser.add_subparsers(dest="command", required=True)
    finder = commands.add_parser("search")
    finder.add_argument("given", nargs="+", metavar="folder or file")
    finder.add_argument("--for", dest="queries", action="append", required=True, metavar="WORDS")
    finder.add_argument("--limit", type=int, default=5, help="passages per query (default 5)")
    commands.add_parser("verify").add_argument("report")
    args = parser.parse_args()
    try:
        search(args.given, args.queries, args.limit) if args.command == "search" else verify(args.report)
    except OSError as e:
        sys.exit("decisions.py: %s" % e)


if __name__ == "__main__":
    main()
