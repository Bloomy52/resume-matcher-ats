# test_cover_letter.py
# Copyright (c) 2026 Louie Bloomberg
# SPDX-License-Identifier: AGPL-3.0-only

import textwrap
import time
import unittest

from analyzer import get_ats_analysis
from cover_letter import WRONG_JOB_CAP, analyze_cover_letter, find_company

POSTING = """Data Analyst Intern
About Copper Mesa Health
Copper Mesa Health is a regional clinic network.
Requirements
- SQL and Excel
- Tableau or Power BI
- Bachelor's degree in Statistics or a related field
Responsibilities
- Build dashboards for clinic managers
- Clean patient scheduling data"""

GOOD = """Dear Ms. Ortiz,

I am applying for the Data Analyst Intern role at Copper Mesa Health.

Last summer I built six Tableau dashboards for clinic managers, and they cut the time spent on weekly reports by 35%. I wrote SQL queries to clean two million rows of patient scheduling data. When the numbers for one clinic looked wrong, I traced the problem to duplicate bookings and fixed the import.

I also designed an Excel tracker that three departments still use. My statistics degree gave me the methods, but sitting next to the people who read my dashboards taught me what to leave out.

I would like to do the same for your clinics, and I would be glad to walk you through my work. """ + "It would mean a lot to help patients get seen sooner. " * 6 + """

Sincerely,
Maya Lopez"""


def score(letter, posting=POSTING):
    return analyze_cover_letter(letter, posting)["cl_score"]


class TestCoverLetter(unittest.TestCase):

    def test_good_letter(self):
        report = analyze_cover_letter(GOOD, POSTING)
        self.assertGreaterEqual(report["cl_score"], 80)
        self.assertEqual(report["cl_score"], sum(part["score"] for part in report["breakdown"].values()))
        self.assertIn("sql", report["addressed"])
        self.assertEqual(report["length_status"], "Good")

    def test_no_letter(self):
        self.assertIsNone(analyze_cover_letter("  \n", POSTING))
        self.assertIsNone(analyze_cover_letter(None, POSTING))

    def test_claims_without_examples_score_low(self):
        claims = ("Dear Hiring Manager,\nI am applying for the Data Analyst Intern role at Copper Mesa Health. I know SQL, Excel and Tableau. "
                  "I am a hard worker and a team player. " + "I would be a great fit. " * 25 + "\nSincerely,\nMaya")
        report = analyze_cover_letter(claims, POSTING)
        self.assertEqual(report["breakdown"]["evidence"]["score"], 0)
        self.assertLess(report["cl_score"], 65)
        self.assertIn("Show, don't tell", " ".join(report["suggestions"]))
        self.assertIn("'team player'", " ".join(report["suggestions"]))

    def test_leftover_template_text_comes_first(self):
        report = analyze_cover_letter(GOOD.replace("Copper Mesa Health", "[Company Name]"), POSTING)
        self.assertIn("[Company Name]", report["suggestions"][0])
        self.assertLessEqual(report["cl_score"], score(GOOD) - 25)

    def test_letter_for_another_job_is_capped(self):
        other = GOOD.replace("Data Analyst Intern role at Copper Mesa Health", "Barista role at Bean Street")
        self.assertLessEqual(score(other), WRONG_JOB_CAP)

    def test_copying_the_posting_does_not_work(self):
        self.assertLess(score("Dear team,\n" + POSTING * 3 + "\nSincerely,\nMe"), 45)

    def test_resume_strengths_missing_from_the_letter(self):
        letter = GOOD.replace("SQL queries", "scripts").replace("Tableau ", "").replace("Excel ", "")
        report = analyze_cover_letter(letter, POSTING, "Wrote SQL reports in Excel and built Tableau dashboards")
        self.assertIn("Your resume covers", " ".join(report["suggestions"]))

    def test_present_tense_counts_next_to_a_number(self):
        lines = "Dear team,\nI resolve 40 SQL tickets a week for our analysts.\nThanks,\nJo"
        self.assertGreater(analyze_cover_letter(lines, POSTING)["breakdown"]["evidence"]["score"], 0)
        self.assertEqual(analyze_cover_letter("I love SQL and Excel.", POSTING)["breakdown"]["evidence"]["score"], 0)

    def test_present_perfect_counts_like_simple_past(self):
        evidence = lambda opening: analyze_cover_letter(f"Dear team,\n{opening} SQL reports for 12 clinics.\nThanks,\nJo", POSTING)["breakdown"]["evidence"]["score"]
        self.assertGreater(evidence("I built"), 0)
        for opening in ("I have built", "I've built", "I\u2019ve built", "I have also written"):
            self.assertEqual(evidence(opening), evidence("I built"), opening)

    def test_having_skills_is_not_an_achievement(self):
        for claim in ("I have advanced Excel skills.", "I have started learning SQL."):
            self.assertEqual(analyze_cover_letter(claim, POSTING)["breakdown"]["evidence"]["score"], 0, claim)

    def test_degree_without_a_major_counts(self):
        posting = "Analyst\nRequirements\n- Bachelor's degree\n- SQL"
        self.assertIn("Bachelor's degree", analyze_cover_letter("I hold a bachelor's degree and know SQL.", posting)["addressed"])

    def test_find_company(self):
        self.assertEqual(find_company(POSTING), "Copper Mesa Health")
        self.assertEqual(find_company("Analyst\nCompany: Acme Corp\nSQL"), "Acme Corp")
        self.assertIsNone(find_company("Analyst\nThere is a growing team here. Now is a great time."))
        self.assertIsNone(find_company("Analyst\nAbout the role\nWe are hiring. Work with REST APIs and Python."))

    def test_line_breaks_do_not_change_the_score(self):
        self.assertEqual(score(GOOD), score(textwrap.fill(GOOD, 60)))
        self.assertEqual(score(GOOD), score(GOOD.replace("\n", "\r\n")))

    def test_full_report_includes_the_letter(self):
        result = get_ats_analysis("Wrote SQL reports", POSTING, GOOD)
        self.assertEqual(result["cover_letter"]["cl_score"], score(GOOD))
        self.assertIsNone(get_ats_analysis("Wrote SQL reports", POSTING)["cover_letter"])

    def test_hostile_input_is_quick(self):
        started = time.perf_counter()
        for text in ("(" * 50000, "[" * 50000, "I built Python apps. " * 2400):
            score(text)
        self.assertLess(time.perf_counter() - started, 30)


if __name__ == "__main__":
    unittest.main()
