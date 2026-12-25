# test_scoring.py
# Copyright (c) 2026 Louie Bloomberg
# SPDX-License-Identifier: AGPL-3.0-only

import time
import unittest

from posting import parse_posting
from scoring import Resume, extract_requirements, score_requirements
from skills import canonicalise, stem, words

POSTING = """Data Analyst Intern
About us: We are a fast-growing company that goes above and beyond for the rest of our clients.
Requirements
- Bachelor's degree in Statistics, Economics, or a related field
- Tableau or Power BI
- SQL
Nice to have
- Airflow
Benefits
- Dental, vision and a 401(k)
We are an equal opportunity employer."""


def labels(posting):
    return [r["label"] for r in extract_requirements(posting)]


def score(resume, posting=POSTING):
    return score_requirements(extract_requirements(posting), Resume(resume))[0]


class TestPosting(unittest.TestCase):

    def test_boilerplate_is_dropped_and_sections_are_labelled(self):
        self.assertEqual([s for s, _ in parse_posting(POSTING)], ["title", "required", "required", "required", "preferred"])

    def test_inline_headings_in_one_paragraph(self):
        lines = parse_posting("Web Developer. Requirements: React and CSS. Nice to have: Jest. Benefits: free lunch, gym.")
        self.assertIn(("required", "React and CSS"), lines)
        self.assertIn(("preferred", "Jest"), lines)
        self.assertNotIn("lunch", str(lines))

    def test_sentences_about_the_company(self):
        lines = str(parse_posting("Developer\nWe need Python and Flask.\nWe ship React apps.\nWe love our community.\nOur mission is joy."))
        self.assertIn("Flask", lines)
        self.assertIn("React", lines)
        self.assertNotIn("community", lines)
        self.assertNotIn("joy", lines)

    def test_benefits_work_is_not_the_benefits_section(self):
        lines = parse_posting("HR Assistant\nDuties\n- Benefits administration\n- Payroll")
        self.assertIn(("duties", "Benefits administration"), lines)


class TestRequirements(unittest.TestCase):

    def test_posting_becomes_separate_requirements(self):
        self.assertEqual(labels(POSTING), ["Data Analyst", "Bachelor's degree (Statistics / Economics)",
                                           "tableau or power bi", "sql", "airflow"])

    def test_or_lists_and_example_lists(self):
        self.assertEqual(labels("Requirements\n- Java, Python or TypeScript\n- Git"), ["java or python or typescript", "git"])
        self.assertEqual(len(labels("Requirements\n- An ERP system (SAP, Oracle, or NetSuite)\n- SQL")), 2)

    def test_everyday_words_are_not_skills(self):
        found = " ".join(words(canonicalise("Go above and beyond with the rest of the team. Express yourself and react to change.")))
        for word in ("go", "rest", "express", "react"):
            self.assertNotIn(f" {word} ", f" {found} ")

    def test_ambiguous_skills_are_found_when_written_as_skills(self):
        found = set(words(canonicalise("Skills: Go, React, Excel, R, Swift")))
        self.assertLessEqual({"go", "react", "excel", "r", "swift"}, found)

    def test_word_forms_share_a_stem(self):
        self.assertEqual(len({stem(w) for w in ("designing", "designed", "designs", "designer")}), 1)
        for family in (("administer", "administers", "administered", "administering"), ("monitor", "monitored", "monitoring"),
                       ("engineer", "engineers", "engineered", "engineering"), ("prepare", "prepared", "preparing"),
                       ("medication", "medications"), ("coordinate", "coordinated", "coordinating", "coordinator")):
            self.assertEqual(len({stem(w) for w in family}), 1, family)
        self.assertEqual(stem("dockers"), "docker")
        for word, skill in (("restore", "rest"), ("reaction", "react"), ("goes", "go"), ("swiftly", "swift")):
            self.assertNotEqual(stem(word), skill)


class TestScore(unittest.TestCase):

    def test_order_and_range(self):
        strong = score("BS Statistics\nBuilt Tableau dashboards from SQL queries as a data analyst\nAirflow")
        partial = score("BA History\nWrote SQL queries")
        self.assertGreater(strong, 90)
        self.assertGreater(strong, partial + 30)
        self.assertEqual(score("Pastry chef and cake decorator"), 0)

    def test_one_of_several_options_is_enough(self):
        self.assertEqual(score("Power BI", "Requirements\n- Tableau or Power BI"), 100)

    def test_adding_a_missing_skill_never_lowers_the_score(self):
        resume, previous = "BA History", 0
        for line in ("Wrote SQL queries", "Power BI", "Airflow", "Coached youth soccer", "Data analyst"):
            resume += "\n" + line
            current = score(resume)
            self.assertGreaterEqual(current, previous)
            previous = current

    def test_boilerplate_does_not_change_the_score(self):
        resume = "BS Economics\nSQL and Tableau"
        extra = "\nWhat we offer: medical, 401(k), PTO.\nAll qualified applicants will receive consideration without regard to race or religion."
        self.assertEqual(score(resume), score(resume, POSTING + extra))

    def test_evidence_prefers_a_bullet_over_a_skills_list(self):
        resume = Resume("Skills: SQL, Excel, Word, Outlook, Access\nWrote SQL reports used by three departments")
        _, results = score_requirements(extract_requirements("Requirements\n- SQL"), resume)
        self.assertEqual(results[0]["evidence"], "Wrote SQL reports used by three departments")

    def test_degree_level_and_field(self):
        posting = "Requirements\n- Bachelor's degree in Accounting"
        self.assertEqual(score("BS Accounting", posting), 100)
        self.assertGreater(score("BS Accounting", posting), score("BA History", posting))
        self.assertGreater(score("BA History", posting), score("No degree listed", posting))

    def test_skills_after_a_degree_are_kept(self):
        self.assertEqual(labels("Requirements\n- Bachelor's degree in Computer Science, Python and SQL required"),
                         ["Bachelor's degree (Computer Science)", "python", "sql"])

    def test_masters_abbreviations(self):
        for line in ("MS Computer Science", "MSc Biology", "Master's in Biology", "Master\u2019s in Biology", "M.S. Biology", "MA in Economics", "MBA"):
            self.assertEqual(Resume(line).degree, 3, line)
        for line in ("MS Office and MS Excel", "Ms. Ortiz", "Scrum Master", "Boston, MA", "MS SQL Server"):
            self.assertEqual(Resume(line).degree, 0, line)

    def test_two_degree_levels_are_two_requirements(self):
        found = extract_requirements("Requirements\n- Bachelor's degree in Biology\nPreferred\n- Master's degree in Biology")
        self.assertEqual([(r["level"], r["section"]) for r in found], [(2, "required"), (3, "preferred")])

    def test_hostile_input_is_quick(self):
        started = time.perf_counter()
        for text in ("(" * 50000, "java or " * 6000, "a," * 25000, "bachelor of " * 4000):
            score("Python", text)
            score(text)
        self.assertLess(time.perf_counter() - started, 30)


if __name__ == "__main__":
    unittest.main()
