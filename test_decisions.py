"""What decisions.py finds, and which reports it refuses. Run: python3 -m unittest test_decisions (in this folder)."""
import os, subprocess, sys, tempfile, unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "decisions.py")

# A made-up team that builds an app for a library.
RECORDS = {
    "2026-03-04 weekly call.txt": "Mira: How long do we keep loan records?\n"
                                  "Tomas: Keep loan records for ninety days, that's final.\n"
                                  "Mira: Good, ninety it is.\n",
    "notes.md": "# Planning call\n\n- When: 6 April 2026\n\n"
                "**Tomas** (00:12:03)\n\nI changed my mind about the loan records.\n\nWe keep them for thirty days\nfrom now on.\n\n"
                "**Ines** (00:12:40)\n\nThirty days, noted.\n",
    "chat.txt": "Ines [12:03]\nThe barcode scanner stays out of version one.\nWe can’t test it in time.\n"
                "Mira [12:05]\nAgreed, no scanner. The card fee is non-refundable.\n",
    "call.srt": "1\n00:00:01,000 --> 00:00:04,000\nTomas: The late fee is\n\n"
                "2\n00:00:04,000 --> 00:00:06,000\ntwo euros a week.\n",
    "call.vtt": "WEBVTT\n\nintro\n00:01.000 --> 00:04.000\n<v Ines>Reminders go out by <i>letter</i>, not by email.</v>\n",
}


class Decisions(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = folder.name
        self.records = os.path.join(self.top, "records")
        os.mkdir(self.records)

    def write(self, name, text):
        path = os.path.join(self.records, name)
        with open(path, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode())
        return path

    def run_script(self, *args):
        run = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True, encoding="utf-8")
        self.assertNotIn("Traceback", run.stderr)
        return run.returncode, run.stdout + run.stderr

    def search(self, *queries, options=()):
        return self.run_script("search", self.records, *["--for=" + q for q in queries], *options)

    def verify(self, report):
        path = os.path.join(self.top, "report.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(report)
        return self.run_script("verify", path)


class Search(Decisions):
    def setUp(self):
        super().setUp()
        for name, text in RECORDS.items():
            self.write(name, text)

    def passage(self, query):
        """The best passage: its file and line, its date, and its text."""
        head, text = self.search(query, options=["--limit=1"])[1].split("\n\n")[1].split("\n", 1)
        place, date = head.split(" · ")
        return os.path.basename(place), date, text

    def test_a_reversed_decision_shows_both_with_their_dates(self):
        out = self.search("keep loan records days")[1]
        self.assertIn("2026-03-04 weekly call.txt:2 · 2026-03-04\nTomas: Keep loan records for ninety days, that's final.\n\n", out)
        self.assertIn("notes.md:5 · 2026-04-06 (from its first lines)\n**Tomas** (00:12:03)\nI changed my mind about the loan records.\n"
                      "We keep them for thirty days\nfrom now on.\n\n", out)

    def test_a_turn_stays_whole_when_the_name_is_on_its_own_line(self):
        self.assertEqual(self.passage("barcodes"), ("chat.txt:1", "date unknown", "Ines [12:03]\nThe barcode scanner stays out of version one.\nWe can’t test it in time."))

    def test_a_name_in_any_layout_or_a_heading_starts_a_passage(self):
        for turn in ["Speaker 1: walrus", "**Mira:** walrus", "**Mira Holt** (00:12:03)\nwalrus", "Mira 12:03 PM\nwalrus", "12:03 Mira: walrus",
                     "[04/03/2026, 12:03:33 PM] Mira: walrus", "# Colour\nwalrus"]:
            self.write("turns.txt", "Tomas: otter\n" + turn + "\nInes: heron")
            self.assertEqual(self.passage("walrus"), ("turns.txt:2", "date unknown", turn))

    def test_subtitles_are_read_as_speech(self):
        self.assertEqual(self.passage("late fee"), ("call.srt:3", "date unknown", "Tomas: The late fee is\ntwo euros a week."))
        self.assertEqual(self.passage("letter"), ("call.vtt:5", "date unknown", "Ines: Reminders go out by letter, not by email."))

    def test_the_rarest_word_ranks_highest(self):
        self.assertEqual(self.passage("keep letter")[0], "call.vtt:5")

    def test_dates(self):
        for name, first, date in [("20260511_call.txt", "", "2026-05-11"), ("call-12-2026-05-12.txt", "", "2026-05-12"),
                                  ("standup 3rd Sept 2026.txt", "", "2026-09-03"), ("a.txt", "May 13, 2026", "2026-05-13 (from its first lines)"),
                                  ("a.txt", "6 May 2026, after 2026-01-02", "2026-05-06 (from its first lines)"),
                                  ("b.txt", "03/04/2026", "date unknown"), ("decision-12-2026.txt", "2026-13-45", "date unknown")]:
            path = self.write(name, first + "\n\nPenguin")
            self.assertEqual(self.passage("penguin")[:2], (name + ":" + ("1" if first else "3"), date))
            os.remove(path)

    def test_long_text_is_cut_between_paragraphs_and_a_long_line_inside(self):
        self.write("long.md", "alpha " * 110 + "\n\nzebra" + " beta" * 60 + "\nbeta" + " beta" * 60 + "\n\nheron " + "gamma " * 1000 + "walrus")
        self.assertEqual(self.passage("zebra"), ("long.md:3", "date unknown", "zebra" + " beta" * 60 + "\nbeta" + " beta" * 60))
        place, _, text = self.passage("walrus")
        self.assertEqual(place, "long.md:6")
        self.assertLessEqual(len(text), 1200)
        self.assertNotIn("(shown above)", self.search("heron walrus")[1])   # other parts of the same line

    def test_typed_words_are_never_query_syntax(self):
        for query in ['"', '"late', "late*", "NEAR(late", "late AND", "NOT late", "text:late", "-late", "^late", "{late}", "late;--", "--force late"]:
            code, out = self.search(query)
            self.assertEqual((code, "call.srt:3" in out), (0, query != '"'), query)
        self.assertIn("No passage has any of these words.", self.search("")[1])

    def test_a_passage_found_twice_is_printed_once(self):
        self.assertEqual(self.search("barcode", "scanner")[1].count("The barcode scanner"), 1)

    def test_a_file_can_be_given_and_is_read_once(self):
        self.assertIn("Files read: 1. Skipped: 0.", self.run_script("search", os.path.join(self.records, "chat.txt"), "--for=scanner")[1])
        self.assertIn("Files read: 5. Skipped: 0.", self.run_script("search", self.records, os.path.join(self.records, "chat.txt"), "--for=scanner")[1])

    def test_what_was_not_read_is_listed_with_the_reason(self):
        self.write("latin.txt", b"caf\xe9")
        self.write("board.pdf", "")
        self.write(".hidden.txt", "secret")
        os.chmod(self.write("locked.txt", "secret"), 0)
        os.mkdir(os.path.join(self.records, "closed"), 0)
        with open(os.path.join(self.top, "outside.txt"), "w") as f:
            f.write("elsewhere")
        os.symlink(os.path.join(self.top, "outside.txt"), os.path.join(self.records, "link.txt"))
        os.symlink(self.top, os.path.join(self.records, "up"))
        os.symlink(os.path.join(self.records, "chat.txt"), os.path.join(self.records, "same.txt"))
        out = self.search("elsewhere secret")[1]
        self.assertIn("No passage has any of these words.", out)
        self.assertIn("Files read: 5. Skipped: 6,", out)
        for reason in ["latin.txt is not UTF-8 text", "board.pdf is not one of .md .txt .srt .vtt", "link.txt is a link out of", "up is a link out of"]:
            self.assertIn(reason, out)
        for name in ["locked.txt", "closed"]:
            self.assertRegex(out, r"Permission denied: '.*%s'" % name)


    def test_a_link_does_not_open_a_hidden_folder(self):
        os.mkdir(os.path.join(self.records, ".private"))
        self.write(".private/keys.txt", "Tomas: the hidden example\n")
        os.symlink(os.path.join(self.records, ".private", "keys.txt"), os.path.join(self.records, "public.txt"))
        self.assertNotIn("the hidden example", self.search("hidden example")[1])


class NothingToSearch(Decisions):
    def test_an_empty_or_missing_folder_fails(self):
        self.assertEqual(self.search("fee"), (1, "decisions.py: nothing was searched. Files read: 0. Skipped: 0.\n"))
        self.assertEqual(self.run_script("search", self.records, "/no/such/folder", "--for=fee"), (1, "decisions.py: /no/such/folder does not exist.\n"))


class Verify(Decisions):
    def quote(self, words, name, line):
        return '# Check\n\n## Goes against a decision\n\n- The plan differs.\n  > "%s" · Tomas · 2026-03-04 · %s:%d\n' % (
            words, os.path.join(self.records, name), line)

    def check(self, words, name, line):
        self.write(name, RECORDS.get(name, ""))
        return self.verify(self.quote(words, name, line))

    def test_true_quotes_pass(self):
        for words, name, line in [("Keep loan records for ninety days, that's final.", "2026-03-04 weekly call.txt", 2),
                                  ("we keep  them for thirty days from now on.", "notes.md", 9),   # over a line break, other case
                                  ("We can't test it in time.", "chat.txt", 3),   # the file has a curly quote mark
                                  ("The late fee is two euros a week.", "call.srt", 3)]:   # over two subtitles
            self.assertEqual(self.check(words, name, line), (0, "Quotes checked: 1. Each is in its file, on the line cited.\n"))

    def test_a_changed_or_cut_word_fails(self):
        for words in ["Keep loan records for sixty days", "Keep loan records ninety days", "Keep loan record", "Keep loan records … that's final."]:
            code, out = self.check(words, "2026-03-04 weekly call.txt", 2)
            self.assertEqual((code, "nor anywhere else in that file" in out), (1, True), words)
        self.assertEqual(self.check("We can", "chat.txt", 3)[0], 1)   # the file says "We can't"
        self.assertEqual(self.check("refundable", "chat.txt", 5)[0], 1)   # the file says "non-refundable"

    def test_a_wrong_line_fails_and_names_the_right_one(self):
        code, out = self.check("Keep loan records for ninety days", "2026-03-04 weekly call.txt", 1)
        self.assertEqual((code, "call.txt:1, but at line 2" in out), (1, True))

    def test_a_missing_file_fails(self):
        code, out = self.verify(self.quote("anything", "gone.md", 1))
        self.assertEqual((code, "No such file" in out), (1, True))

    def test_a_report_cannot_prove_itself(self):
        report = os.path.join(self.top, "report.md")
        code, out = self.verify('## Backed by a decision\n- Ship.\n  > "Ship Friday." · Mira · 2026-12-01 · %s:3\n' % report)
        self.assertEqual((code, "is the report itself" in out), (1, True))

    def test_only_markup_is_taken_out_of_subtitles(self):
        self.write("fees.srt", "1\n00:00:01,000 --> 00:00:02,000\nFor < 10 items, never refund. For > 10 items, refund.\n")
        self.assertEqual(self.verify(self.quote("For 10 items, refund.", "fees.srt", 3))[0], 1)
        self.assertEqual(self.verify(self.quote("For < 10 items, never refund.", "fees.srt", 3))[0], 0)

    def test_every_kind_of_list_item_needs_a_quote(self):
        for item in ("  - Ship Friday.", "1. Ship Friday.", "+ Ship Friday."):
            self.assertIn("no quote under: Ship Friday.", self.verify("## Backed by a decision\n%s\n\n## Not decided\n- Colour.\n" % item)[1])

    def test_every_problem_is_listed(self):
        self.write("chat.txt", RECORDS["chat.txt"])
        code, out = self.verify(self.quote("Agreed, no scanner.", "chat.txt", 5) + "- Mira agreed.\n\n> \"No source\"\n\n"
                                "## Not decided\n\n- The colour. Tried: colour, paint.\n")
        self.assertEqual(code, 1)
        self.assertIn("2 problem(s)", out)
        self.assertIn('line 9 is not a quote with its source: > "No source"', out)
        self.assertIn("no quote under: Mira agreed.", out)

    def test_a_report_without_quotes_passes_only_when_it_says_nothing_was_decided(self):
        self.assertEqual(self.verify("## Not decided\n\n- The colour. Tried: colour, paint.\n")[0], 0)
        self.assertEqual(self.verify("Tomas said ninety days.\n")[0], 1)
        self.assertEqual(self.check(" ", "chat.txt", 3)[0], 1)


if __name__ == "__main__":
    unittest.main()
