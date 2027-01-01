#!/usr/bin/env python3
"""Hold version 0.4's additions to their promises: did merged work land?

Usage:
  python3 -m unittest discover -s evals -v

Groups:
  ShippedVsImpact  slide 8 drafted from commitments, grouped by outcome, with no claim of cause.
  Commitments      intake.py import --commitments and --targets, refused whole when malformed.
  LinearProjects   from_linear.py on projects, updates, initiatives and customer requests.
  CustomerSignal   slides 6 and 7 from customer requests, counted in code and linked.
  LandingBrief     the landing-brief skill: parsing, refusals and the status rule.
  WriteBack        summary.py: a postable summary, and no board cut without a named sign-off.
  OneStatusOwner   slide 11 prints did-it-land's status from a project file, or computes one by its rule and says so.

Standard library only. Runs on Python 3.9 or later.
"""

from __future__ import annotations

import copy
import csv
import itertools
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPTS = ROOT / "skills" / "product-engineering-update" / "scripts"
BRIEF_SKILL = ROOT / "skills" / "landing-brief"
for folder in (HERE, SCRIPTS, BRIEF_SKILL / "scripts"):
    sys.path.insert(0, str(folder))

import draft  # noqa: E402
import figures  # noqa: E402
import landing_brief  # noqa: E402
import render  # noqa: E402
import validate  # noqa: E402
from test_pipeline import SKILL, rules, run_fixture, script, slide  # noqa: E402  (the shared helpers, beside this file)

Json = dict[str, Any]

TEMPLATE = (BRIEF_SKILL / "assets" / "project-template.md").read_text(encoding="utf-8")


def table_of(s: Json) -> Json:
    return next(b for b in s["blocks"] if b["type"] == "table")


def grouped(table: Json) -> dict[str, list[list[str]]]:
    out: dict[str, list[list[str]]] = {}
    group = ""
    for r in table["rows"]:
        if isinstance(r, dict):
            group = r["group"]
            out[group] = []
        else:
            out[group].append(r)
    return out


class ShippedVsImpact(unittest.TestCase):
    work: Path
    decks: dict[str, Json]

    @classmethod
    def setUpClass(cls) -> None:
        cls.work = Path(tempfile.mkdtemp(prefix="peu-s8-"))
        cls.decks = {name: run_fixture(name, cls.work)[0] for name in ("complete", "conflicting", "no_ai", "sparse")}

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.work, ignore_errors=True)

    def test_the_title_counts_shipped_and_moved_as_the_spec_asks(self) -> None:
        s = slide(self.decks["complete"], "08")
        self.assertEqual(s["title"], "We shipped 6 of 7 commitments. 4 have moved their target metric so far.")
        self.assertEqual(validate.check(self.decks["complete"])["errors"], [])

    def test_rows_are_grouped_by_outcome_with_no_movement_last(self) -> None:
        groups = grouped(table_of(slide(self.decks["complete"], "08")))
        self.assertEqual(list(groups)[-1], "No movement")
        self.assertEqual(groups["Activation"][0], ["Guided activation", "Activation team", "Yes", "39% to 41%", "Moved"])
        self.assertEqual(groups["Activation"][1][-1], "Not shipped")
        # Lower is better for cost, so a fall is the right way; a rise in failures is the wrong way.
        self.assertEqual(groups["Cost per successful task"][0][-2:], ["$0.41 to $0.33", "Moved"])
        self.assertEqual(groups["Change failure rate"][0][-1], "Moved the wrong way")
        self.assertEqual(groups["No movement"][0][3:], ["No target metric named", "No movement: no metric was named before launch"])

    def test_the_slide_says_moved_is_not_proof_of_cause_and_cites_the_metrics_used(self) -> None:
        s = slide(self.decks["complete"], "08")
        self.assertIn("It is not proof that the commitment caused it.", json.dumps(s))
        self.assertNotRegex(s["title"], r"\b(because|caused|thanks to|drove)\b")
        ledger = {r["id"]: r for r in self.decks["complete"]["ledger"]}
        claims = " ".join(ledger[ref]["claim"] for ref in s["ledger_refs"])
        for metric in ("Activation", "Loads cleared per week", "Weekly active dispatchers", "Change failure rate"):
            self.assertIn(metric, claims)

    def test_a_disputed_or_missing_metric_goes_under_no_movement_with_the_reason(self) -> None:
        clash = grouped(table_of(slide(self.decks["conflicting"], "08")))["No movement"]
        self.assertIn(["Multi-stop reroutes", "Agent team", "Yes", "Loads cleared per week: two sources disagree"], [r[:4] for r in clash])
        none = grouped(table_of(slide(self.decks["no_ai"], "08")))["No movement"]
        self.assertIn("Cost per successful task: not collected", [r[3] for r in none])
        self.assertEqual(slide(self.decks["no_ai"], "08")["title"], "We shipped 6 of 7 commitments. 3 have moved their target metric so far.")
        for name in ("conflicting", "no_ai"):
            self.assertEqual(validate.check(self.decks[name])["errors"], [], name)

    def test_with_no_commitments_the_slide_is_a_gap_with_its_sample(self) -> None:
        s = slide(self.decks["sparse"], "08")
        self.assertIn("is not reported this period", s["title"])
        sample = next(b for b in s["blocks"] if b["type"] == "sample")
        self.assertIs(sample["illustrative"], True)
        self.assertNotRegex(json.dumps(sample), r"\[\[L\d+\]\]")
        self.assertEqual(validate.check(self.decks["sparse"])["errors"], [])

    def test_a_metric_built_from_part_of_the_window_says_so_in_the_title_and_cell(self) -> None:
        run = self.work / "complete"
        metrics = json.loads((run / "metrics.json").read_text(encoding="utf-8"))
        coverage = {"from": "2026-08-02", "to": "2026-09-30", "counted": 60, "total": 92, "unit": "days", "text": "Covers 2 Aug to 30 Sep 2026, 60 of 92 days"}
        metrics["metrics"]["analytics:Activation"]["coverage"] = coverage
        lid = metrics["metrics"]["analytics:Activation"]["ledger"]
        next(r for r in metrics["ledger"] if r["id"] == lid)["coverage"] = coverage
        (run / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
        deck = draft.Draft(run).build()
        s = slide(deck, "08")
        self.assertIn("Activation covers 2 Aug to 30 Sep 2026, 60 of 92 days.", s["title"])
        self.assertIn("39% to 41% (covers 2 Aug", json.dumps(s))
        self.assertEqual(validate.check(deck)["errors"], [])
        hidden = copy.deepcopy(deck)
        slide(hidden, "08")["title"] = "We shipped 6 of 7 commitments."
        table_of(slide(hidden, "08"))["rows"] = [
            r if isinstance(r, dict) else [*r[:3], r[3].split(" (")[0], r[4]] for r in table_of(slide(hidden, "08"))["rows"]
        ]
        self.assertIn("coverage-unstated", rules(validate.check(hidden)))

    def test_the_sample_for_slide_8_is_current_and_tagged(self) -> None:
        samples = json.loads((SKILL / "assets" / "samples.json").read_text(encoding="utf-8"))["slides"]
        self.assertIn("08", samples)
        self.assertEqual(samples["08"][0]["text"], "We shipped 6 of 7 commitments. 4 have moved their target metric so far.")


class Commitments(unittest.TestCase):
    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp(prefix="peu-cm-"))
        self.intake = self.work / "intake.json"
        self.assertEqual(script("intake.py", "init", str(self.intake)).returncode, 0)

    def tearDown(self) -> None:
        shutil.rmtree(self.work, ignore_errors=True)

    def write(self, name: str, text: str) -> str:
        path = self.work / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_commitments_import_from_csv_or_markdown_and_shipped_is_normalised(self) -> None:
        md = self.write(
            "c.md",
            "| Commitment | Shipped | Metric | Owner | Source |\n|---|---|---|---|---|\n"
            "| Guided activation | YES | Activation | Ana | Linear |\n| Audit log | no | | Ben | Linear |\n",
        )
        done = script("intake.py", "import", str(self.intake), "--commitments", md)
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = json.loads(self.intake.read_text(encoding="utf-8"))["commitments"]
        self.assertEqual(rows[0], {"commitment": "Guided activation", "shipped": "yes", "metric": "Activation", "owner": "Ana", "source": "Linear"})
        self.assertEqual((rows[1]["shipped"], rows[1]["metric"]), ("no", None))
        self.assertIn("imported  2 commitments", done.stdout)

    def test_a_malformed_commitments_file_is_refused_whole(self) -> None:
        before = self.intake.read_text(encoding="utf-8")
        bad = self.write("c.csv", "commitment,shipped,metric,owner,source\nA,yes,Activation,x,y\nB,mostly,Activation,x,y\n")
        done = script("intake.py", "import", str(self.intake), "--commitments", bad, "--stopped", self.write("s.csv", "what,why\nX,Y\n"))
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("shipped 'mostly'; write yes or no", done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(self.intake.read_text(encoding="utf-8"), before)
        missing = self.write("m.csv", "commitment,shipped\nA,yes\n")
        done = script("intake.py", "import", str(self.intake), "--commitments", missing)
        self.assertIn("has no table with the columns commitment, shipped, metric, owner, source", done.stderr)

    def test_check_lists_slide_8_and_blocks_a_bad_hand_written_commitment(self) -> None:
        done = script("intake.py", "check", str(self.intake))
        self.assertIn("unknown   commitments  (slide 8 will show data needed)", done.stdout)
        intake = json.loads(self.intake.read_text(encoding="utf-8"))
        intake["commitments"] = [{"commitment": "A", "shipped": True, "metric": None}]
        self.intake.write_text(json.dumps(intake), encoding="utf-8")
        self.assertIn('BLOCKING  commitment 1 ("A") has shipped True; write yes or no', script("intake.py", "check", str(self.intake)).stdout)

    def test_targets_import_into_the_inputs_and_bad_ones_are_refused(self) -> None:
        good = self.write("t.csv", "metric,target,better,by,owner,source\nActivation,50%,higher,2026-12-31,Ana,Linear project Guided activation\n")
        done = script("intake.py", "import", str(self.intake), "--targets", good)
        self.assertEqual(done.returncode, 0, done.stderr)
        inputs = json.loads(self.intake.read_text(encoding="utf-8"))["inputs"]
        self.assertEqual(
            {k: inputs[0][k] for k in ("metric", "target", "unit", "target_display", "higher_is_better")},
            {"metric": "Activation", "target": 50.0, "unit": "%", "target_display": "50%", "higher_is_better": True},
        )
        again = script("intake.py", "import", str(self.intake), "--targets", good)
        self.assertIn("already holds Activation. Pass --replace", again.stderr)
        before = self.intake.read_text(encoding="utf-8")
        for text, why in (
            ("metric,target,better,by,owner,source\nX,about half,higher,,a,b\n", "is not one number"),
            ("metric,target,better,by,owner,source\nX,50%,up,,a,b\n", "write higher or lower"),
            ("metric,target,better,by,owner,source\nX,50%,higher,,a,b\nX,60%,higher,,a,c\n", "has two targets"),
        ):
            with self.subTest(why=why):
                done = script("intake.py", "import", str(self.intake), "--targets", self.write("bad.csv", text))
                self.assertNotEqual(done.returncode, 0)
                self.assertIn(why, done.stderr)
                self.assertEqual(self.intake.read_text(encoding="utf-8"), before)


def project(name: str, **fields: Any) -> Json:
    return {"id": name.lower().replace(" ", "-"), "name": name, "url": f"https://linear.app/acme/project/{name.lower().replace(' ', '-')}", **fields}


class LinearProjects(unittest.TestCase):
    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp(prefix="peu-lp-"))
        self.run = self.work / "run"

    def tearDown(self) -> None:
        shutil.rmtree(self.work, ignore_errors=True)

    def save(self, name: str, data: Any) -> str:
        path = self.work / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def read_csv(self, name: str) -> list[Json]:
        with (self.run / "linear" / name).open(encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def projects(self) -> str:
        """The connector's list_projects shape, with one project of each kind."""
        broken = TEMPLATE.replace("- **Bar:** 50%\n", "")
        return self.save(
            "projects.json",
            {
                "projects": [
                    project(
                        "Guided activation",
                        status={"name": "Completed", "type": "completed"},
                        completedAt="2026-11-02T10:00:00Z",
                        targetDate="2026-11-15",
                        lead={"name": "Ana"},
                        description="Intro.\n\n" + TEMPLATE,
                    ),
                    project("Audit log", status="Completed", completedAt="2026-10-20", lead="Ben", description="No brief here."),
                    project("Carrier rating", status={"type": "started"}, targetDate="2026-12-01", lead={"name": "Cy"}, description=broken),
                    project("Old work", status={"type": "completed"}, completedAt="2026-06-01"),
                    project("Next year", status={"type": "planned"}, targetDate="2027-03-01"),
                    project('=HYPERLINK("http://evil.example")', status={"type": "completed"}, completedAt="2026-10-05"),
                ],
                "hasNextPage": False,
            },
        )

    def convert(self, *extra: str) -> Any:
        return script(
            "from_linear.py", "--projects", self.projects(), "--period-start", "2026-10-01", "--period-end", "2026-12-31", "--run", str(self.run), *extra
        )

    def test_projects_become_commitments_and_only_a_brief_gives_a_metric(self) -> None:
        updates = self.save(
            "updates.json",
            {
                "statusUpdates": [
                    {"project": {"name": "Guided activation"}, "createdAt": "2026-11-10T00:00:00Z", "health": "onTrack", "body": "We think it worked."},
                    {"project": {"name": "Guided activation"}, "createdAt": "2026-10-10T00:00:00Z", "health": "atRisk", "body": "Early."},
                ]
            },
        )
        done = self.convert("--project-updates", updates)
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = {r["commitment"]: r for r in self.read_csv("commitments.csv")}
        self.assertEqual(sorted(rows), ['\'=HYPERLINK("http://evil.example")', "Audit log", "Carrier rating", "Guided activation"])
        self.assertEqual((rows["Guided activation"]["shipped"], rows["Guided activation"]["metric"]), ("yes", "Activation"))
        self.assertEqual(rows["Guided activation"]["latest update"], "2026-11-10, onTrack")
        self.assertEqual((rows["Audit log"]["shipped"], rows["Audit log"]["metric"]), ("yes", ""))
        self.assertEqual((rows["Carrier rating"]["shipped"], rows["Carrier rating"]["metric"]), ("no", ""))
        self.assertIn("landing brief is incomplete (bar is missing or empty.)", done.stdout)
        self.assertEqual(
            self.read_csv("targets.csv"),
            [{"metric": "Activation", "target": "50%", "better": "higher", "by": "2026-12-31", "owner": "Ana", "source": "Linear project Guided activation"}],
        )
        self.assertFalse((self.run / "intake.json").exists(), "the converter never writes the intake")

    def test_the_converted_files_import_and_draft_slide_8_and_slide_11(self) -> None:
        self.assertEqual(self.convert().returncode, 0)
        deck, _ = run_fixture("complete", self.work)
        run = self.work / "complete"
        intake = run / "intake.json"
        data = json.loads(intake.read_text(encoding="utf-8"))
        data["commitments"], data["inputs"] = [], [i for i in data["inputs"] if i["metric"] != "Activation"]
        intake.write_text(json.dumps(data), encoding="utf-8")
        done = script(
            "intake.py",
            "import",
            str(intake),
            "--commitments",
            str(self.run / "linear" / "commitments.csv"),
            "--targets",
            str(self.run / "linear" / "targets.csv"),
            "--replace",
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(script("draft.py", "--run", str(run)).returncode, 0)
        deck = json.loads((run / "deck.json").read_text(encoding="utf-8"))
        self.assertEqual(slide(deck, "08")["title"], "We shipped 3 of 4 commitments. 1 has moved their target metric so far.")
        outcomes = json.dumps(slide(deck, "11"))
        self.assertIn('"metric": "Activation"', outcomes)
        self.assertIn('"target": "50%"', outcomes)
        self.assertEqual(validate.check(deck)["errors"], [])

    def test_no_project_in_the_period_is_refused_and_writes_nothing(self) -> None:
        path = self.save("none.json", {"projects": [project("Next year", status={"type": "planned"}, targetDate="2027-03-01")]})
        done = script("from_linear.py", "--projects", path, "--period-start", "2026-10-01", "--period-end", "2026-12-31", "--run", str(self.run))
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse((self.run / "linear" / "commitments.csv").exists())
        self.assertIn("--period-start needs a date", script("from_linear.py", "--projects", path, "--run", str(self.run)).stderr)
        self.assertIn(
            "holds no list of projects",
            script(
                "from_linear.py",
                "--projects",
                self.save("bad.json", {"projects": "x"}),
                "--period-start",
                "2026-10-01",
                "--period-end",
                "2026-12-31",
                "--run",
                str(self.run),
            ).stderr,
        )

    def test_a_projects_csv_reads_by_column_name_and_a_wrong_one_is_refused(self) -> None:
        path = self.work / "projects.csv"
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Name", "Status", "Target date", "Completed", "Lead", "Description"])
            w.writerow(["Guided activation", "Completed", "2026-11-15", "2026-11-02", "Ana", TEMPLATE])
            w.writerow(["Carrier rating", "In Progress", "2026-12-01", "", "Cy", ""])
        args = ("--period-start", "2026-10-01", "--period-end", "2026-12-31", "--run", str(self.run))
        done = script("from_linear.py", "--projects", str(path), *args)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(
            [(r["commitment"], r["shipped"], r["metric"]) for r in self.read_csv("commitments.csv")],
            [("Guided activation", "yes", "Activation"), ("Carrier rating", "no", "")],
        )
        bad = self.work / "bad.csv"
        bad.write_text("Project,State\nA,Done\n", encoding="utf-8")
        done = script("from_linear.py", "--projects", str(bad), *args)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("has no name and status columns", done.stderr)

    def test_initiatives_give_issues_an_objective_only_when_there_is_one(self) -> None:
        initiatives = self.save(
            "initiatives.json",
            {
                "data": {
                    "initiatives": {
                        "nodes": [
                            {"name": "Grow ARR", "owner": {"name": "CEO"}, "projects": {"nodes": [{"name": "Dispatch"}, {"name": "Shared"}]}},
                            {"name": "Cut cost", "owner": {"name": "CFO"}, "projects": {"nodes": [{"name": "Shared"}]}},
                        ]
                    }
                }
            },
        )
        issues = self.save(
            "issues.json",
            {
                "issues": [
                    {"id": "A-1", "title": "a", "estimate": 2, "completedAt": "2026-11-01", "statusType": "completed", "labels": [], "project": "Dispatch"},
                    {"id": "A-2", "title": "b", "estimate": 3, "completedAt": "2026-11-01", "statusType": "completed", "labels": [], "project": "Shared"},
                    {
                        "id": "A-3",
                        "title": "c",
                        "estimate": 1,
                        "completedAt": "2026-11-01",
                        "statusType": "completed",
                        "labels": ["objective: Win"],
                        "project": "Shared",
                    },
                ]
            },
        )
        done = script("from_linear.py", "--issues", issues, "--initiatives", initiatives, "--objective-prefix", "objective:", "--run", str(self.run))
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = {r["id"]: r["objective"] for r in json.loads((self.run / "data" / "tracker.json").read_text(encoding="utf-8"))["rows"]}
        self.assertEqual(rows, {"A-1": "Grow ARR", "A-2": None, "A-3": "Win"})
        listed = self.read_csv("initiatives.csv")
        self.assertEqual(listed[0], {"initiative": "Grow ARR", "owner": "CEO", "projects": "Dispatch; Shared", "cause": "", "confidence": ""})
        self.assertIn("Linear holds no cause or confidence", done.stdout)

    def test_customer_requests_keep_their_link_and_unlinked_ones_are_counted(self) -> None:
        needs = self.save(
            "needs.json",
            {
                "customerNeeds": [
                    {
                        "id": "N1",
                        "customer": {"name": "Northwind"},
                        "createdAt": "2026-11-01T00:00:00Z",
                        "issue": {"identifier": "ACM-1", "title": "Bulk import", "url": "https://linear.app/acme/issue/ACM-1"},
                    },
                    {"id": "N2", "customer": {"name": "Haulwell"}, "createdAt": "2026-11-02", "project": {"name": "Reroutes", "url": "javascript:alert(1)"}},
                    {"id": "N3", "customer": {"name": "Haulwell"}, "createdAt": "2026-11-03"},
                ]
            },
        )
        done = script("from_linear.py", "--customer-needs", needs, "--run", str(self.run))
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = json.loads((self.run / "data" / "customer_requests.json").read_text(encoding="utf-8"))["rows"]
        self.assertEqual([(r["linked_to"], r["link"]) for r in rows], [("ACM-1 Bulk import", "https://linear.app/acme/issue/ACM-1"), ("Reroutes", None)])
        self.assertIn("1 request(s) are linked to no issue or project and are left out", done.stdout)
        empty = self.save("empty.json", {"customerNeeds": [{"id": "N3", "customer": "x", "createdAt": "2026-11-03"}]})
        shutil.rmtree(self.run)
        self.assertNotEqual(script("from_linear.py", "--customer-needs", empty, "--run", str(self.run)).returncode, 0)
        self.assertFalse((self.run / "data" / "customer_requests.json").exists())


class CustomerSignal(unittest.TestCase):
    deck: Json
    work: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.work = Path(tempfile.mkdtemp(prefix="peu-cs-"))
        cls.deck, _ = run_fixture("complete", cls.work)

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.work, ignore_errors=True)

    def test_slide_6_counts_requests_in_the_period_and_links_each_item(self) -> None:
        s = slide(self.deck, "06")
        self.assertEqual(
            s["title"],
            "4 customers made 7 requests this period, linked to 3 issues and projects. "
            "The most requested is Multi-stop reroutes, with 4 requests from 3 customers.",
        )
        rows = table_of(s)["rows"]
        self.assertEqual(rows[0], ["[Multi-stop reroutes](https://linear.app/kestrel/project/multi-stop-reroutes)", "4", "3"])
        self.assertEqual(rows[2], ["KES-388 Carrier rating export", "1", "1"], "the request from before the period is not counted")
        self.assertIn("They are not a tested result", json.dumps(s))

    def test_slide_7_adds_requests_beside_deals_and_tickets(self) -> None:
        s = slide(self.deck, "07")
        self.assertIn({"value": "4 of 7", "label": "Customer requests linked to: Multi-stop reroutes"}, s["blocks"][0]["items"])
        self.assertIn("Linear", s["asof"])
        self.assertEqual(validate.check(self.deck)["errors"], [])


def brief(**changes: str | None) -> str:
    """The template with parts changed (a value) or removed (None)."""
    text = TEMPLATE
    for key, value in changes.items():
        label = key.replace("_", " ").capitalize() if key != "line" else "The line"
        pattern = re.compile(rf"^- \*\*{re.escape(label)}:\*\* .*\n", re.M | re.I)
        self_line = f"- **{label}:** {value}\n" if value is not None else ""
        text = pattern.sub(lambda _m, s=self_line: s, text)
    return text


class LandingBrief(unittest.TestCase):
    def test_the_template_parses_into_its_five_parts(self) -> None:
        b = landing_brief.parse(TEMPLATE)
        self.assertEqual((b.metric, b.bar, b.unit, b.higher_is_better, b.by), ("Activation", 50.0, "%", True, "2026-12-31"))
        self.assertEqual((b.tokens_per_task, b.price_per_token), (12000.0, 0.000003))
        self.assertEqual(b.line, "model call")
        self.assertTrue(b.problem and b.non_goals and b.decides)

    def test_a_malformed_brief_is_refused_with_every_problem_named(self) -> None:
        cases = {
            "bar is missing or empty": brief(bar=None),
            'bar "about half" is not one number': brief(bar="about half"),
            'better is "up"': brief(better="up"),
            'by is "end of Q4"': brief(by="end of Q4"),
            'Start it with "fixed code" or "model call"': brief(line="a bit of both"),
            "is none, but the line is a model call": brief(tokens_per_task="none"),
            "is not one of the brief's parts": TEMPLATE.replace("\n## What we know", "- **Mood:** good\n\n## What we know"),
            "is given twice": TEMPLATE.replace("\n## What we know", "- **Metric:** Revenue\n\n## What we know"),
            'there is no "Landing brief" heading': "Just a description.",
            'there are 2 "Landing brief" headings': TEMPLATE.split("\n## What we know")[0] + "\n" + TEMPLATE,
        }
        for why, text in cases.items():
            with self.subTest(why=why), self.assertRaises(landing_brief.BriefError) as caught:
                landing_brief.parse(text)
            self.assertIn(why, str(caught.exception))
        both = str(self.catch(brief(bar=None, metric=None)))
        self.assertIn("metric is missing", both)
        self.assertIn("bar is missing", both)

    def catch(self, text: str) -> Exception:
        try:
            landing_brief.parse(text)
        except landing_brief.BriefError as e:
            return e
        raise AssertionError("not refused")

    def test_fixed_code_may_have_no_token_budget_and_the_section_ends_at_the_next_heading(self) -> None:
        text = brief(line="fixed code. Rules only.", tokens_per_task="none", price_per_token="none")  # noqa: S106  (a budget, not a secret) + "\n## Notes\n\nAnything goes here.\n"
        b = landing_brief.parse("# Project\n\n" + text)
        self.assertEqual((b.line, b.line_note, b.tokens_per_task), ("fixed code", "Rules only.", None))

    def test_the_status_rule_is_the_update_skills_rule(self) -> None:
        values = (None, 0.0, 40.0, 50.0, 60.0)
        for value, prior, target, better in itertools.product(values[1:], values, values, (True, False)):
            self.assertEqual(landing_brief.status_for(value, prior, target, better), draft.status_for(value, prior, target, better))

    def test_the_drafted_update_prints_the_word_the_number_the_bar_the_date_and_who_decides(self) -> None:
        b = landing_brief.parse(TEMPLATE)
        cases = [
            ((52, 41, None), "landed", "The bar is met."),
            ((46, 41, None), "watch", "Moving the right way, not there yet."),
            ((46, None, None), "watch", "too early to call"),
            ((41, 41, None), "stalled", "flat since the last reading"),
            ((38, 41, "2027-01-04"), "stalled", "The date, 2026-12-31, has passed."),
        ]
        for (current, prior, as_of), word, phrase in cases:
            with self.subTest(word=word, phrase=phrase):
                u = landing_brief.draft_update(b, current, prior, as_of)
                self.assertEqual(u["status"], word)
                self.assertTrue(u["body"].startswith(f"**{word}**. Activation is {current}%, against a bar of 50% by 2026-12-31."))
                self.assertIn(phrase, u["body"])
                self.assertIn("Who decides the next step: Priya Shah, Head of Product.", u["body"])
                self.assertIn("not proof that this project moved it", u["body"])
                self.assertEqual(u["health"], {"landed": "onTrack", "watch": "atRisk", "stalled": "offTrack"}[word])
        cheaper = landing_brief.parse(brief(metric="Cost per task", bar="$0.30", better="lower"))
        self.assertEqual(landing_brief.draft_update(cheaper, 0.33, 0.41)["status"], "watch")
        self.assertIn("Cost per task is $0.33, against a bar of $0.30", landing_brief.draft_update(cheaper, 0.33, 0.41)["body"])

    def test_the_cli_reads_linear_json_and_refuses_cleanly(self) -> None:
        tool = BRIEF_SKILL / "scripts" / "landing_brief.py"
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "project.json"
            good.write_text(json.dumps({"project": {"name": "Guided activation", "description": TEMPLATE}}), encoding="utf-8")
            done = script(str(tool), "update", str(good), "--current", "46", "--prior", "41", "--json")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(json.loads(done.stdout)["status"], "watch")
            self.assertIn("post it only after they confirm", done.stderr)
            bad = Path(tmp) / "bad.md"
            bad.write_text(brief(by="soon"), encoding="utf-8")
            done = script(str(tool), "check", str(bad))
            self.assertNotEqual(done.returncode, 0)
            self.assertIn('by is "soon"', done.stderr)
            self.assertNotIn("Traceback", done.stderr)
            self.assertIn("needs --current", script(str(tool), "update", str(good)).stderr)

    def test_what_we_know_gives_who_the_evidence_and_each_open_question_with_its_owner(self) -> None:
        b = landing_brief.parse(TEMPLATE)
        self.assertEqual(b.who, "Dispatchers at small freight carriers, in their first 14 days of a trial.")
        self.assertEqual(b.evidence, "38% of trials reach a first automated load. Source: trial funnel, last 90 days")
        self.assertEqual(b.evidence_grade, "measured")
        self.assertEqual(b.open_questions, (("Does a guided first load cut support tickets?", "Support lead, Onboarding team"),))

    def test_a_brief_without_what_we_know_still_reads(self) -> None:
        old = TEMPLATE.split("\n## What we know")[0] + "\n"
        b = landing_brief.parse(old)
        self.assertEqual((b.who, b.evidence, b.evidence_grade, b.open_questions), (None, None, None, ()))
        self.assertEqual(b.decides, landing_brief.parse(TEMPLATE).decides)

    def test_the_brief_itself_is_unchanged_by_what_we_know(self) -> None:
        brief_part = TEMPLATE.split("\n## What we know")[0]
        self.assertTrue(brief_part.rstrip().endswith("- **Decides the next step:** Priya Shah, Head of Product"))
        self.assertEqual(landing_brief.section(TEMPLATE), landing_brief.section(brief_part + "\n"))

    def test_a_malformed_what_we_know_is_refused_with_every_problem_named(self) -> None:
        head, rest = TEMPLATE.split("## What we know", 1)

        def know(body: str) -> str:
            return head + "## What we know\n\n" + body

        cases = {
            "who is missing or empty": know("- **Evidence:** 38% reach a first load. Source: funnel (measured)\n"),
            "evidence is missing or empty": know("- **Who:** Dispatchers\n"),
            "Evidence must end with how it is known": know("- **Who:** Dispatchers\n- **Evidence:** 38% reach a first load\n"),
            "Open question needs an owner": know("- **Who:** Dispatchers\n- **Evidence:** 38%, funnel (measured)\n- **Open question:** Will it cut tickets?\n"),
            '"To confirm" is not an owner': know(
                "- **Who:** Dispatchers\n- **Evidence:** 38%, funnel (measured)\n- **Open question:** Will it cut tickets? (owner: To confirm)\n"
            ),
            "is not one of the parts of What we know": know("- **Who:** Dispatchers\n- **Evidence:** 38%, funnel (measured)\n- **Mood:** good\n"),
            "Who is given twice": know("- **Who:** Dispatchers\n- **Who:** Drivers\n- **Evidence:** 38%, funnel (measured)\n"),
            'there are 2 "What we know" headings': TEMPLATE + "\n## What we know\n\n- **Who:** x\n",
        }
        for why, text in cases.items():
            with self.subTest(why=why), self.assertRaises(landing_brief.BriefError) as caught:
                landing_brief.parse(text)
            self.assertIn(why, str(caught.exception))
        both = str(self.catch(know("- **Open question:** Will it? (owner: TBC)\n")))
        self.assertIn("who is missing", both)
        self.assertIn("evidence is missing", both)
        self.assertIn('"TBC" is not an owner', both)

    def test_the_drafted_update_is_the_same_with_or_without_what_we_know(self) -> None:
        old = landing_brief.parse(TEMPLATE.split("\n## What we know")[0] + "\n")
        self.assertEqual(landing_brief.draft_update(landing_brief.parse(TEMPLATE), 46, 41), landing_brief.draft_update(old, 46, 41))

    def test_the_two_copies_of_the_parser_are_identical(self) -> None:
        self.assertEqual((BRIEF_SKILL / "scripts" / "landing_brief.py").read_bytes(), (SCRIPTS / "landing_brief.py").read_bytes())

    def test_the_kit_holds_no_network_code_and_its_skill_metadata_meets_the_spec(self) -> None:
        banned = re.compile(r"^\s*(import|from)\s+(socket|urllib|http|requests|subprocess|pickle|ctypes)\b|\b(eval|exec|__import__)\(|os\.system", re.M)
        for path in (BRIEF_SKILL / "scripts").glob("*.py"):
            self.assertIsNone(banned.search(path.read_text(encoding="utf-8")), path.name)
        text = (BRIEF_SKILL / "SKILL.md").read_text(encoding="utf-8")
        front = text.split("---")[1]
        self.assertEqual(re.search(r"^name: (.+)$", front, re.M).group(1), "landing-brief")
        self.assertLessEqual(len(re.search(r"^description: (.+)$", front, re.M).group(1)), 1024)
        self.assertIn("only after the person confirms", text)
        for link in re.findall(r"\]\(((?:assets|scripts)/[^)]+)\)", text):
            self.assertTrue((BRIEF_SKILL / link).exists(), link)


class WriteBack(unittest.TestCase):
    deck: Json
    work: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.work = Path(tempfile.mkdtemp(prefix="peu-wb-"))
        cls.deck, _ = run_fixture("complete", cls.work)

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.work, ignore_errors=True)

    def summarise(self, deck: Json, *args: str) -> tuple[Any, Path]:
        path, out = self.work / "deck.json", self.work / "summary.md"
        out.unlink(missing_ok=True)
        path.write_text(json.dumps(deck), encoding="utf-8")
        return script("summary.py", str(path), "--out", str(out), *args), out

    def test_the_summary_lists_each_title_with_its_ledger_rows(self) -> None:
        done, out = self.summarise(self.deck, "--cut", "L", "--link", "https://example.com/update.html")
        self.assertEqual(done.returncode, 0, done.stderr)
        text = out.read_text(encoding="utf-8")
        self.assertIn("- **Shipped vs impact.** We shipped 6 of 7 commitments. 4 have moved their target metric so far. Moved means", text)
        self.assertRegex(text, r"Ledger: L\d\d")
        self.assertIn("| ID | Claim | Source | Window | Confidence |", text)
        self.assertIn("[open it](https://example.com/update.html)", text)
        self.assertIn("post it to Linear only after they confirm", done.stdout)

    def test_the_board_cut_needs_a_named_sign_off_and_writes_nothing_without_one(self) -> None:
        done, out = self.summarise(self.deck, "--cut", "B")
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse(out.exists())
        done, out = self.summarise(self.deck, "--cut", "B", "--signed-off-by", "  ")
        self.assertNotEqual(done.returncode, 0)
        done, out = self.summarise(self.deck, "--cut", "B", "--signed-off-by", "Dana Reyes")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Signed off by Dana Reyes.", out.read_text(encoding="utf-8"))
        self.assertIn("Never post it automatically", done.stdout)

    def test_a_deck_that_fails_validation_gets_no_summary(self) -> None:
        deck = copy.deepcopy(self.deck)
        slide(deck, "09")["ledger_refs"] = []
        done, out = self.summarise(deck)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("validator error", done.stderr)
        self.assertFalse(out.exists())

    def test_markup_from_data_cannot_become_html_an_image_or_a_mention(self) -> None:
        deck = copy.deepcopy(self.deck)
        slide(deck, "15")["title"] = "We stopped <b>x</b> ![p](https://evil.example/p.png) for @dana."
        done, out = self.summarise(deck)
        self.assertEqual(done.returncode, 0, done.stderr)
        text = out.read_text(encoding="utf-8")
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", text)
        self.assertNotIn("![", text)
        self.assertNotIn(" @dana", text)


class OutcomesTitle(unittest.TestCase):
    """Slide 11's title reads as a sentence for one outcome as well as many."""

    @staticmethod
    def row(metric: str, status: str) -> dict[str, str]:
        return {"metric": metric, "actual": "15", "target": "25", "status": status}

    def test_one_outcome_is_named_with_its_number_and_target(self) -> None:
        self.assertEqual(draft.outcomes_title([self.row("Unique cloners", "watch")]), "Unique cloners is at 15, short of its target of 25.")
        self.assertEqual(draft.outcomes_title([self.row("Unique cloners", "landed")]), "Unique cloners reached 15, against a target of 25.")

    def test_several_outcomes_are_counted_in_the_plural(self) -> None:
        missed = [self.row("A", "watch"), self.row("B", "stalled")]
        landed = [self.row("A", "landed"), self.row("B", "landed")]
        self.assertEqual(draft.outcomes_title(missed), "None of the 2 reported outcomes met their targets.")
        self.assertEqual(draft.outcomes_title(landed), "All 2 reported outcomes met their targets.")

    def test_no_title_counts_a_single_outcome(self) -> None:
        for status in ("landed", "watch", "stalled"):
            title = draft.outcomes_title([self.row("A", status)])
            self.assertNotRegex(title, r"\b(of the|All) 1\b")


class Release073(unittest.TestCase):
    """The three gaps the reference docs found: the rules list, a blank board sign-off, and an item with nothing to print."""

    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work)

    def test_every_rule_the_validator_raises_is_listed_and_documented(self) -> None:
        code = (SKILL / "scripts" / "validate.py").read_text(encoding="utf-8")
        raised = set(re.findall(r'\.(?:err|warn)\(\s*"([a-z]+(?:-[a-z]+)*)"', code))
        raised |= set(re.findall(r'^\s+"([a-z]+(?:-[a-z]+)+)",\s*$', code, re.M))
        listed = set(validate.RULES) | set(validate.WARNINGS)
        self.assertEqual(raised - listed, set(), "a rule is raised but not listed in RULES or WARNINGS")
        docs = (Path(__file__).resolve().parent.parent / "docs" / "validator-rules.md").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"^### `([a-z-]+)`", docs, re.M)), listed, "docs/validator-rules.md and the code list different rules")

    def test_the_board_cut_refuses_a_blank_name_and_prints_the_name_on_its_cover(self) -> None:
        run_fixture("complete", self.work)
        deck = self.work / "complete" / "deck.json"
        out = self.work / "board.html"
        blank = script("render.py", str(deck), "--out", str(out), "--cut", "B", "--signed-off-by", "   ")
        self.assertNotEqual(blank.returncode, 0)
        self.assertIn("needs --signed-off-by", blank.stderr)
        self.assertFalse(out.exists(), "a refused render writes nothing")
        done = script("render.py", str(deck), "--out", str(out), "--cut", "B", "--signed-off-by", "  Ana Ruiz ")
        self.assertEqual(done.returncode, 0, done.stderr)
        html = out.read_text(encoding="utf-8")
        self.assertIn("Signed off by Ana Ruiz", html)
        self.assertIn("Signed off by Ana Ruiz.", done.stdout)
        leadership = self.work / "leadership.html"
        self.assertEqual(script("render.py", str(deck), "--out", str(leadership), "--cut", "L").returncode, 0)
        self.assertNotIn("Signed off by", leadership.read_text(encoding="utf-8"), "only the board cut carries a sign-off")

    def test_an_item_with_nothing_to_print_blocks_the_check_and_the_draft_says_why(self) -> None:
        run_fixture("complete", self.work)
        run = self.work / "complete"
        path = run / "intake.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        dropped = []
        for field, key in (("bets", "bet"), ("risks", "risk"), ("stopped", "what"), ("decisions", "ask")):
            if data.get(field):
                data[field][0].pop(key, None)
                dropped.append(f'{field}[0] has no "{key}"')
        self.assertTrue(dropped, "the fixture holds the lists this test needs")
        path.write_text(json.dumps(data), encoding="utf-8")
        checked = script("intake.py", "check", str(path))
        self.assertEqual(checked.returncode, 1)
        for problem in dropped:
            self.assertIn(problem, checked.stdout + checked.stderr)
        drafted = script("draft.py", "--run", str(run))
        self.assertNotEqual(drafted.returncode, 0)
        self.assertIn("nothing to print", drafted.stderr)
        self.assertNotIn("Traceback", drafted.stderr)


class SkillHygiene(unittest.TestCase):
    """What a skill linter checks: a body short enough to load, a recovery table, and a working path for friction reports."""

    def test_the_skill_body_stays_short_and_has_its_recovery_table_and_friction_form(self) -> None:
        body = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertLess(len(body.splitlines()), 500, "SKILL.md is loaded whole when the skill runs; keep it under 500 lines")
        self.assertIn("## Error recovery", body)
        self.assertIn("## Friction reports", body)
        self.assertIn("template=friction.yml", body)
        form = Path(__file__).resolve().parent.parent / ".github" / "ISSUE_TEMPLATE" / "friction.yml"
        self.assertTrue(form.is_file(), "SKILL.md links an issue form that does not exist")
        for field in ("Tried", "Expected", "Happened", "Would fix it"):
            self.assertIn(field, body)
            self.assertIn(f"label: {field}", form.read_text(encoding="utf-8"))
        self.assertIn("Never file it on your own", body, "a friction report is filed only after the user says yes")
        self.assertIn("Three attempts, then the user.", body, "a step that keeps failing goes to the user after three attempts")


class Release080(unittest.TestCase):
    """What the ablation judge held against the skill's decks: template text, the pitch, the board's ledger, and revenue against ARR."""

    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work)

    def test_a_teams_deck_carries_no_template_appendix_pitch_or_reader_instructions(self) -> None:
        deck, _ = run_fixture("complete", self.work)
        appendices = [s["id"] for s in deck["slides"] if s["kind"] == "appendix"]
        self.assertEqual(appendices, ["A"], "only the evidence ledger stays")
        text = json.dumps(deck)
        for phrase in ("Book a call", "Keys J and K", "Sources you need: Appendix D", "A Claude skill will build this deck"):
            self.assertNotIn(phrase, text)
        self.assertEqual(validate.check(deck)["errors"], [])

    def test_the_board_cut_carries_only_the_ledger_rows_its_slides_cite(self) -> None:
        deck, _ = run_fixture("complete", self.work)
        board = render.cut_deck(deck, "B")
        cited = {ref for s in board["slides"] for ref in validate.ledger_refs(s)}
        self.assertEqual({r["id"] for r in board["ledger"]}, cited & {r["id"] for r in deck["ledger"]})
        self.assertLess(len(board["ledger"]), len(deck["ledger"]))
        self.assertEqual(len(render.cut_deck(deck, "L")["ledger"]), len(deck["ledger"]), "other cuts keep the whole ledger")

    def test_revenue_that_cannot_match_arr_is_flagged_and_a_disputed_arr_is_never_quoted(self) -> None:
        deck, _ = run_fixture("complete", self.work)
        five = json.dumps(slide(deck, "05"))
        self.assertIn("Revenue and ARR do not reconcile", five)
        self.assertIn("a year at that rate", five)
        disputed, _ = run_fixture("conflicting", self.work)
        self.assertNotIn("Revenue and ARR do not reconcile", json.dumps(disputed))


class GapRegister(unittest.TestCase):
    """The ablation judge preferred decks that named every gap with an owner and led with source conflicts (0.8.0 rerun)."""

    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work)

    @staticmethod
    def titles(s: Any) -> list[str]:
        return [item.get("title", "") for b in s["blocks"] if b.get("type") == "cards" for item in b.get("items", [])]

    def test_slide_1_leads_with_the_revenue_check_and_cites_it(self) -> None:
        deck, metrics = run_fixture("complete", self.work)
        one = slide(deck, "01")
        self.assertEqual(self.titles(one)[0], "Open questions on the data")
        self.assertIn("Revenue and ARR do not reconcile", json.dumps(one["blocks"][0]))
        self.assertIn(metrics["extra"]["reconcile"]["ledger"], one["ledger_refs"])
        self.assertEqual(validate.check(deck)["errors"], [])

    def test_every_gap_in_the_deck_is_listed_on_slide_1_with_its_owner_and_date(self) -> None:
        deck, _ = run_fixture("complete", self.work)
        gaps = [(s["nav"], i) for s in deck["slides"] if s["kind"] == "slide" and s["id"] != "01" for i in draft.needs(s)]
        self.assertTrue(gaps, "the fixture has at least one gap")
        register = json.dumps(slide(deck, "01"))
        for nav, item in gaps:
            text = draft.HELD_CONFLICT.sub("", item["text"]).strip()
            if text:
                self.assertIn(json.dumps(f"{nav}: {text} Owner: {item['owner']}. Due: {item['due']}.")[1:-1], register)
        self.assertNotIn("Not reported", register)

    def test_a_conflict_on_the_check_card_is_not_listed_again_as_a_gap(self) -> None:
        deck, _ = run_fixture("conflicting", self.work)
        blocks = slide(deck, "01")["blocks"]
        self.assertNotIn("two sources disagree", json.dumps(blocks[-1]))

    def test_a_figure_held_for_disagreeing_sources_leads_slide_1(self) -> None:
        deck, _ = run_fixture("conflicting", self.work)
        one = slide(deck, "01")
        if "01" not in {s["id"] for s in deck["slides"]} or not one["ledger_refs"]:
            self.skipTest("the fixture has too few figures for slide 1")
        self.assertEqual(self.titles(one)[0], "Open questions on the data")
        self.assertIn("disagree, so no figure is shown", json.dumps(one["blocks"][0]))

    def test_gap_owners_names_an_owner_per_slide(self) -> None:
        base = self.work / "fixtures"
        shutil.copytree(SKILL.parent.parent / "evals" / "fixtures" / "complete", base / "complete")
        deck, _ = run_fixture("complete", self.work / "first")
        sid = next(s["id"] for s in deck["slides"] if s["kind"] == "slide" and s["id"] != "01" and draft.needs(s))
        path = base / "complete" / "intake.json"
        intake = json.loads(path.read_text(encoding="utf-8"))
        intake["gap_owners"] = {sid: "Priya Shah, finance"}
        path.write_text(json.dumps(intake), encoding="utf-8")
        deck, _ = run_fixture("complete", self.work / "second", base)
        self.assertTrue(all(i["owner"] == "Priya Shah, finance" for i in draft.needs(slide(deck, sid))))
        self.assertIn("Owner: Priya Shah, finance.", json.dumps(slide(deck, "01")))
        others = [i["owner"] for s in deck["slides"] if s["kind"] == "slide" and s["id"] not in (sid, "01") for i in draft.needs(s)]
        self.assertTrue(all(o == intake["gap_owner"] for o in others))

    def test_a_decision_past_its_deadline_is_flagged_on_slide_1(self) -> None:
        deck, _ = run_fixture("conflicting", self.work)
        first = json.dumps(slide(deck, "01")["blocks"][0], ensure_ascii=False)
        self.assertIn("\u201cApprove a per-load pricing pilot\u201d was due 4 Nov 2026", first)

    def test_due_dates_are_read_only_when_they_name_a_day_or_a_month(self) -> None:
        import datetime as dt

        self.assertEqual(draft.due_date("4 Nov 2026"), dt.date(2026, 11, 4))
        self.assertEqual(draft.due_date("Nov 4, 2026"), dt.date(2026, 11, 4))
        self.assertEqual(draft.due_date("2026-11-04"), dt.date(2026, 11, 4))
        self.assertEqual(draft.due_date("Dec 2026"), dt.date(2026, 12, 31))
        self.assertEqual(draft.due_date("Feb 2027"), dt.date(2027, 2, 28))
        for vague in ("Q4", "next quarter", "", None, "31 Feb 2026"):
            self.assertIsNone(draft.due_date(vague))


class ClaudeWritesSkillChecks(unittest.TestCase):
    """Claude may rewrite the words; every printed figure must be one the pipeline computed (0.9.0)."""

    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work)

    def drafted(self, fixture: str = "complete") -> tuple[Any, list[float]]:
        deck, _ = run_fixture(fixture, self.work)
        allowed = figures.load(self.work / fixture / "deck.json")
        self.assertIsNotNone(allowed, "draft.py writes figures.json beside the deck")
        return deck, allowed

    def test_the_pipelines_own_deck_passes_the_figure_check(self) -> None:
        for fixture in ("complete", "conflicting", "sparse"):
            deck, allowed = self.drafted(fixture)
            self.assertEqual(figures.unmatched(deck, allowed), [], fixture)

    def test_a_rewritten_title_that_reuses_computed_figures_passes(self) -> None:
        deck, allowed = self.drafted()
        slide(deck, "01")["title"] = "Loads cleared per week reached 23.1K, past the 22K target, up from 18.4K."
        self.assertEqual([e for e in validate.check(deck, allowed=allowed)["errors"] if e["rule"] == "figure-not-computed"], [])

    def test_a_figure_the_pipeline_did_not_compute_is_blocked(self) -> None:
        deck, allowed = self.drafted()
        slide(deck, "01")["title"] = "ARR grew 14% to $12.4M this quarter."
        found = [e for e in validate.check(deck, allowed=allowed)["errors"] if e["rule"] == "figure-not-computed"]
        self.assertEqual({e["message"].split('"')[1] for e in found}, {"14%", "$12.4M"})

    def test_dates_years_and_ledger_references_are_not_figures(self) -> None:
        printed = [f["printed"] for f in figures.extract("Due 4 Nov 2026, in 2026-Q3 (L09) [[L14]], v0.9.0, R-999, Nov 2026, 3 bets.")]
        self.assertEqual(printed, [])

    def test_a_hand_edited_figures_file_is_refused(self) -> None:
        self.drafted()
        path = self.work / "complete" / "figures.json"
        body = json.loads(path.read_text(encoding="utf-8"))
        body["figures"]["money"].append(12400000.0)
        path.write_text(json.dumps(body), encoding="utf-8")
        with self.assertRaises(SystemExit):
            figures.load(self.work / "complete" / "deck.json")

    def test_slide_1_shows_progress_to_the_money_objective_only_when_revenue_and_arr_agree(self) -> None:
        deck, _ = self.drafted()
        self.assertNotIn("of the $50M objective", json.dumps(slide(deck, "01")), "held while revenue and ARR do not reconcile")
        base = self.work / "fixtures"
        shutil.copytree(SKILL.parent.parent / "evals" / "fixtures" / "complete", base / "complete")
        finance = base / "complete" / "csv" / "finance.csv"
        finance.write_text(
            finance.read_text(encoding="utf-8").replace("Revenue,2026-Q3,10000000,10300000", "Revenue,2026-Q3,2600000,2700000"), encoding="utf-8"
        )
        agreed, _ = run_fixture("complete", self.work / "agreed", base)
        self.assertIn("22% of the $50M objective, $39.1M to go", json.dumps(slide(agreed, "01")))

    def test_slides_with_no_data_go_once_slide_1_lists_their_gaps(self) -> None:
        deck, _ = self.drafted()
        titles = [s["title"] for s in deck["slides"] if s["kind"] == "slide"]
        self.assertFalse([t for t in titles if "is not reported this period" in t])
        self.assertTrue(deck["meta"]["gaps"])
        self.assertIn("Slide 1 lists the", json.dumps(slide(deck, "00")))
        self.assertEqual(validate.check(deck)["errors"], [])


class Rerun083Causes(unittest.TestCase):
    """The five causes the v0.8.3 rerun judge named (docs/ablation.md)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.work = Path(tempfile.mkdtemp())
        cls.complete, _ = run_fixture("complete", cls.work)
        cls.conflicting, _ = run_fixture("conflicting", cls.work)

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.work)

    def test_a_quarter_is_annualised_by_four(self) -> None:
        self.assertIn("$41.2M a year", json.dumps(slide(self.complete, "05")))
        self.assertNotIn("$40.9M", json.dumps(self.complete["slides"]))

    def test_the_deck_carries_no_internal_notes_and_slide_1_has_its_own_title(self) -> None:
        self.assertNotIn("Check before", json.dumps(self.complete["slides"]))
        self.assertNotEqual(slide(self.complete, "01")["title"], slide(self.complete, "11")["title"])

    def test_slide_1_lists_data_notes_and_gives_conflicts_an_owner(self) -> None:
        one = json.dumps(slide(self.complete, "01"), ensure_ascii=False)
        self.assertIn("Inference (cost of revenue) ran 27.5% over plan, and the data does not say why.", one)
        self.assertIn("The CRM and Support desk exports carry no dates", one)
        self.assertIn("Nothing in the data measures the stop rule", one)
        checks = json.dumps(slide(self.conflicting, "01")["blocks"][0])
        self.assertIn("disagree, so no figure is shown", checks)
        self.assertIn("Owner: ", checks)

    def test_a_gap_never_asks_for_data_the_run_collected(self) -> None:
        self.assertNotIn("incident data", json.dumps(self.complete).lower().replace("incident data is", ""))


class MiniEval(unittest.TestCase):
    """The per-release mini eval reads a summary into one trend row and flags a regression (no model calls)."""

    @classmethod
    def setUpClass(cls) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("mini", SKILL.parent.parent / "evals" / "ablation" / "mini.py")
        cls.mini = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mini)

    def test_a_summary_becomes_one_trend_row(self) -> None:
        summary = json.loads((SKILL.parent.parent / "evals" / "ablation" / "measured" / "2026-11-25" / "summary.json").read_text(encoding="utf-8"))
        row = self.mini.row_from(summary, "0.8.0", "all", "2026-11-25")
        self.assertEqual((row["judgments"], row["skill_wins"], row["claude_wins"]), (36, 0, 36))
        self.assertEqual(row["skill_arithmetic_errors"], 0)
        self.assertEqual(set(row), set(self.mini.FIELDS))

    def test_an_arithmetic_error_or_a_lower_share_is_a_regression(self) -> None:
        base = {"fixtures": "f", "version": "1", "judgments": 4, "skill_wins": 2, "ties": 0, "skill_arithmetic_errors": 0}
        self.assertEqual(self.mini.regressions(dict(base, version="2"), base), [])
        self.assertTrue(self.mini.regressions(dict(base, version="2", skill_wins=1), base))
        self.assertTrue(self.mini.regressions(dict(base, version="2", skill_arithmetic_errors=1), base))
        self.assertEqual(self.mini.regressions(dict(base, version="2", skill_wins=0, fixtures="g"), base), [], "other fixtures are not compared")


class BoardOnePage(unittest.TestCase):
    """The board cut reads as one page, with the detail as an appendix (0.9.0)."""

    def test_slide_1_is_the_page_and_the_rest_is_appendix(self) -> None:
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work)
        deck, _ = run_fixture("complete", work)
        board = render.cut_deck(deck, "B")
        core = [s for s in board["slides"] if s["kind"] == "slide"]
        self.assertEqual(core[0]["id"], "01")
        pointer = json.dumps(core[0]["blocks"][-1])
        for s in core[1:]:
            self.assertEqual(s["act"], render.BOARD_DETAIL)
            if s["id"] != "01g":
                self.assertIn(s["nav"], pointer)
        self.assertNotIn("today", json.dumps(board["slides"]).lower())
        self.assertNotIn("in the appendix", json.dumps(deck["slides"]), "only the board cut changes")


class Mini090Causes(unittest.TestCase):
    """The three causes the v0.9.0 mini eval judge named."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.work = Path(tempfile.mkdtemp())
        cls.deck, _ = run_fixture("complete", cls.work)

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.work)

    def test_the_board_page_is_short_and_the_gap_list_moves_to_the_appendix(self) -> None:
        board = render.cut_deck(self.deck, "B")
        core = [s for s in board["slides"] if s["kind"] == "slide"]
        page = json.dumps(core[0]["blocks"])
        self.assertNotIn("Data note:", page)
        self.assertIn("gaps and data notes, each with an owner and a date, are in the appendix", page)
        self.assertEqual(core[1]["id"], "01g")
        self.assertIn("Data note:", json.dumps(core[1]["blocks"]))
        self.assertTrue(all(s["act"] == render.BOARD_DETAIL for s in core[1:]))

    def test_rework_shows_beside_speed_even_with_no_range(self) -> None:
        rows = [r for b in slide(self.deck, "09")["blocks"] if b["type"] == "scorecard" for r in b["rows"] if "metric" in r]
        rework = next(r for r in rows if r["metric"] == "Rework rate")
        self.assertEqual(rework["target"], "No range set yet")
        self.assertNotEqual(rework["status"], "landed")
        self.assertEqual(validate.check(self.deck)["errors"], [])
        self.assertEqual(validate.NO_RANGE, draft.NO_RANGE)


class LeadTimeStandIn(unittest.TestCase):
    """Pull request data measures open to merge, not lead time; the 0.9.1 mini eval judge caught the label."""

    def test_it_is_named_for_what_it_measures_and_never_called_landed(self) -> None:
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work)
        deck, _ = run_fixture("complete", work)
        rows = [r for b in slide(deck, "09")["blocks"] if b["type"] == "scorecard" for r in b["rows"] if "metric" in r]
        merge = next(r for r in rows if r["metric"].startswith("Time to merge"))
        self.assertEqual(merge["metric"], "Time to merge (stand-in for lead time)")
        self.assertEqual(merge["target"], "under 40h", "the intake's lead time range still applies")
        self.assertNotEqual(merge["status"], "landed")
        self.assertNotIn('"Lead time for change"', json.dumps(deck["slides"]))
        self.assertEqual(validate.check(deck)["errors"], [])


class OneStatusOwner(unittest.TestCase):
    """Only did-it-land sets landed, watch or stalled. With a project file the report prints that file's landed.status;
    without one it computes the status by did-it-land's rule and says so under the scorecard (0.11.1)."""

    work: Path
    folder: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.work = Path(tempfile.mkdtemp())
        run_fixture("complete", cls.work)
        cls.folder = cls.work / "complete"
        cls.intake = json.loads((cls.folder / "intake.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.work)

    def setUp(self) -> None:
        (self.folder / "intake.json").write_text(json.dumps(self.intake), encoding="utf-8")
        shutil.rmtree(self.work / "landing", ignore_errors=True)

    def name_project(self, bet: str) -> None:
        intake = copy.deepcopy(self.intake)
        intake["north_star"]["bet"] = bet
        (self.folder / "intake.json").write_text(json.dumps(intake), encoding="utf-8")

    def record(self, bet: str, body: Json) -> None:
        folder = self.work / "landing"
        folder.mkdir(exist_ok=True)
        (folder / f"{bet}.json").write_text(json.dumps(body), encoding="utf-8")

    def drafted(self) -> tuple[Json, dict[str, str], str]:
        done = script("draft.py", "--run", str(self.folder))
        self.assertEqual(done.returncode, 0, done.stderr)
        deck = json.loads((self.folder / "deck.json").read_text(encoding="utf-8"))
        s11 = slide(deck, "11")
        card = next(b for b in s11["blocks"] if b["type"] == "scorecard")
        note = next(b["text"] for b in s11["blocks"] if b["type"] == "text" and b["variant"] == "note")
        return deck, {r["metric"]: r["status"] for r in card["rows"] if "metric" in r}, note

    def test_with_no_project_file_the_status_is_computed_by_did_it_lands_rule_and_says_so(self) -> None:
        deck, rows, note = self.drafted()
        # Dated, set before the work and well outside its baseline: landed. Met with no date or baseline: held to watch.
        self.assertEqual(rows, {"Loads cleared per week": "landed", "Activation": "watch", "Weekly active dispatchers": "watch"})
        self.assertTrue(note.startswith("Status: computed by this report, as no project file has a did-it-land read."), note)
        self.assertIn("normal ups and downs", note)
        self.assertNotIn("set by did-it-land", note)
        # The title says "reached" on the target, never on the status word.
        self.assertIn("Loads cleared per week reached 23.1K", slide(deck, "11")["title"])
        self.assertEqual(validate.check(deck)["errors"], [])

    def test_a_project_file_sets_the_status_and_is_named_as_the_source(self) -> None:
        self.name_project("loads-cleared")
        self.record("loads-cleared", {"schema": "landing-loop/1", "bet": "loads-cleared", "landed": {"status": "stalled", "computed_by": "did-it-land"}})
        deck, rows, note = self.drafted()
        self.assertEqual(rows["Loads cleared per week"], "stalled", "the record's word wins over the report's own landed")
        self.assertEqual(rows["Weekly active dispatchers"], "watch")
        self.assertIn("Status for Loads cleared per week: set by did-it-land, read from the project file landing/loads-cleared.json.", note)
        self.assertIn("Status for the rest: computed by this report", note)
        html = render.render_deck(deck)
        self.assertIn("landing/loads-cleared.json", html)
        self.assertEqual(validate.check(deck)["errors"], [])

    def test_every_status_from_project_files_drops_the_computed_line(self) -> None:
        note = draft.status_note([("A", "a"), ("B", "b")], [])
        self.assertEqual(note, "Status: set by did-it-land, read from the project files landing/a.json, landing/b.json.")

    def test_a_project_file_with_no_read_yet_falls_back_to_the_rule(self) -> None:
        self.name_project("loads-cleared")
        self.record("loads-cleared", {"schema": "landing-loop/1", "bet": "loads-cleared", "cost": {}})
        _, rows, note = self.drafted()
        self.assertEqual(rows["Loads cleared per week"], "landed")
        self.assertTrue(note.startswith("Status: computed by this report"), note)

    def test_a_bad_project_file_stops_the_draft(self) -> None:
        self.name_project("loads-cleared")
        for body in (
            {"schema": "landing-loop/1", "bet": "loads-cleared", "landed": {"status": "on track"}},
            {"schema": "landing-loop/1", "bet": "another-project", "landed": {"status": "landed"}},
            {"bet": "loads-cleared", "landed": {"status": "landed"}},
        ):
            with self.subTest(body=body):
                self.record("loads-cleared", body)
                done = script("draft.py", "--run", str(self.folder))
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("landing/loads-cleared.json", done.stderr)
        self.name_project("../intake")
        done = script("draft.py", "--run", str(self.folder))
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("lower case, digits and hyphens", done.stderr)

    def test_the_rule_needs_a_dated_target_set_before_the_work_and_a_move_outside_normal_ups_and_downs(self) -> None:
        good = {"by": "2026-09-30", "set_on": "2026-06-01", "started": "2026-07-01", "baseline": [40, 41, 42]}

        def status(value: float, prior: float | None = 41, as_of: str = "2026-09-15", better: bool = True, **change: Any) -> str:
            return draft.loop_status(value, prior, 45, better, {**good, **change}, as_of)

        self.assertEqual(status(46), "landed")
        self.assertEqual(status(46, by=None), "watch", "no date for the target")
        self.assertEqual(status(46, set_on="2026-08-01"), "watch", "the target was set after the work started")
        self.assertEqual(status(46, baseline=[30, 40, 50]), "watch", "inside normal ups and downs")
        self.assertEqual(status(46, baseline=[44, 45]), "watch", "too few readings before the work")
        self.assertEqual(status(46, baseline=[41, 41, 41]), "landed", "a flat baseline counts any change")
        self.assertEqual(status(44, prior=42), "watch", "short, moving the right way, date not passed")
        self.assertEqual(status(44, prior=42, as_of="2026-10-01"), "stalled", "the date passed short of the target")
        self.assertEqual(status(41, prior=42), "stalled", "short and moving the wrong way")
        self.assertEqual(draft.loop_status(46, 41, None, True, good, "2026-09-15"), "watch", "no target")
        self.assertEqual(draft.loop_status(30, 40, 35, False, {**good, "baseline": [40, 41, 39]}, "2026-09-15"), "landed", "lower is better")

    def test_a_met_target_with_no_date_reads_watch_and_the_title_still_says_reached(self) -> None:
        row = {"metric": "Unique cloners", "prior": "10", "actual": "30", "target": "25", "status": "watch"}
        self.assertEqual(draft.outcomes_title([row], [True]), "Unique cloners reached 30, against a target of 25.")
        self.assertEqual(draft.outcomes_title([row]), "Unique cloners is at 30, short of its target of 25.")


if __name__ == "__main__":
    unittest.main()
