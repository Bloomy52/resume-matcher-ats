# test_analyzer.py
# Copyright (c) 2026 Louie Bloomberg
# SPDX-License-Identifier: AGPL-3.0-only

import contextlib
import io
import unittest
import zipfile
from analyzer import (
    ENGINE_VERSION,
    clean_and_normalize,
    tokenize,
    get_matching_keywords,
    analyze_resume_structure,
    analyze_cover_letter,
    get_ats_analysis,
    has_spring_framework,
    extract_text_from_docx,
    has_c_language
)

def paragraph(text):
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"

def make_docx(body, prefix=""):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("word/document.xml", prefix + '<w:document xmlns:w="http://schemas.openxmlformats.org/'
                         f'wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
    return buf.getvalue()

class TestAnalyzer(unittest.TestCase):

    def test_clean_and_normalize(self):
        self.assertEqual(clean_and_normalize("C++ developer in .NET"), "cpp developer in dotnet")
        self.assertEqual(clean_and_normalize("C# programming"), "csharp programming")
        self.assertEqual(clean_and_normalize("Node.js developer"), "nodejs developer")
        self.assertEqual(clean_and_normalize(""), "")

    def test_tokenize(self):
        text = "Experienced software developer. Skills include Python, JavaScript, and C++."
        tokens = tokenize(text)
        # Should clean, normalize C++ to cpp, and filter stopwords (like 'and', 'include')
        self.assertIn("python", tokens)
        self.assertIn("javascript", tokens)
        self.assertIn("cpp", tokens)
        self.assertNotIn("and", tokens)
        self.assertNotIn("include", tokens)

    def test_get_matching_keywords(self):
        job_desc = "Looking for a Python developer with React and communication skills."
        resume = "I am a frontend developer specializing in React and JavaScript. Excellent communication."
        
        matched, missing = get_matching_keywords(resume, job_desc)
        
        # Verify matched skills
        matched_words = [item["keyword"] for item in matched]
        self.assertIn("react", matched_words)
        self.assertIn("communication", matched_words)
        
        # Verify missing skills (Python)
        missing_words = [item["keyword"] for item in missing]
        self.assertIn("python", missing_words)
        
        # Verify categorizations
        for item in matched:
            if item["keyword"] == "react":
                self.assertEqual(item["category"], "Technical")
            if item["keyword"] == "communication":
                self.assertEqual(item["category"], "Soft Skills")

    def test_analyze_resume_structure(self):
        resume = """
        John Doe
        Email: john.doe@example.com
        
        Professional Experience:
        - Led a team of 5 developers to build an e-commerce platform.
        - Optimized API responses, reducing load time by 35%.
        
        Education:
        - BS in Computer Science
        
        Skills:
        Python, React, Git, SQL
        """
        
        struct = analyze_resume_structure(resume)
        self.assertIn("experience", struct["found_headers"])
        self.assertIn("education", struct["found_headers"])
        self.assertIn("skills", struct["found_headers"])
        self.assertNotIn("projects", struct["found_headers"]) # Projects header is missing
        
        self.assertIn("projects", struct["missing_headers"])
        self.assertGreater(struct["metrics_count"], 0) # Should find '35%' and '5'
        self.assertIn("led", struct["action_verbs_found"])
        self.assertIn("optimized", struct["action_verbs_found"])

    def test_analyze_cover_letter(self):
        cl = """
        Dear Hiring Manager,
        
        I am writing to enthusiastically apply for the Python developer position. With over three years of hands-on experience designing, developing, and deploying scalable web applications, I am confident that I can bring significant value to your engineering team.
        
        In my previous role, I worked extensively with Python and React to build responsive frontend interfaces integrated with powerful RESTful APIs. I designed complex SQL database schemas, optimized database queries which improved loading speeds by forty percent, and collaborated in an agile environment with weekly sprint planning and code reviews. Furthermore, my experience includes deploying cloud-native microservices on AWS using Docker, establishing continuous integration and delivery pipelines, and maintaining system health metrics.
        
        I possess strong communication and problem-solving skills, and I am passionate about writing clean, maintainable code. I have a proven track record of collaborating across cross-functional teams to deliver high-quality software solutions that meet business requirements.
        
        I am very excited about the opportunity to discuss my qualifications further and demonstrate how my background aligns with your needs. Thank you for your time and consideration.
        
        Sincerely,
        John Doe
        """
        job = "Python developer with React experience, SQL database design, agile environment, AWS cloud pipelines, and strong communication skills."
        
        cl_analysis = analyze_cover_letter(cl, job)
        self.assertIsNotNone(cl_analysis)
        self.assertTrue(cl_analysis["has_greeting"])
        self.assertTrue(cl_analysis["has_signoff"])
        self.assertEqual(cl_analysis["length_status"], "Good")
        self.assertGreater(cl_analysis["cl_score"], 70)
        self.assertEqual(len(cl_analysis["suggestions"]), 0) # No suggestions needed for a good letter

    def test_fuzzy_matching(self):
        job = "Looking for a developer with python, docker, and PostgreSQL experience."
        resume = "Experienced developers specializing in pyhton, dockers, and postgres."
        
        matched, missing = get_matching_keywords(resume, job)
        matched_words = [item["keyword"] for item in matched]
        
        self.assertIn("python", matched_words)
        self.assertIn("docker", matched_words)
        self.assertIn("postgresql", matched_words)

    def test_get_ats_analysis(self):
        job = "Senior Python Developer with AWS cloud skills."
        resume = "Python Developer with AWS experience. Standard Education and Skills."
        
        result = get_ats_analysis(resume, job)
        self.assertIn("match_score", result)
        self.assertIn("interview_likelihood", result)
        self.assertIn("keywords", result)
        self.assertIn("suggestions", result)
        self.assertGreaterEqual(result["match_score"], 50)

    def test_analysis_reports_requirements_and_engine_version(self):
        result = get_ats_analysis("Built Flask apps in Python for 3 years", "Python Developer\nRequirements:\n- Python\n- Kubernetes")
        by_name = {r["requirement"]: r for r in result["requirements"]}
        self.assertEqual(by_name["python"]["status"], "met")
        self.assertIn("Flask apps", by_name["python"]["evidence"])
        self.assertEqual(by_name["kubernetes"]["status"], "missing")
        self.assertEqual(result["engine_version"], ENGINE_VERSION)

    def test_posting_without_requirements_is_an_error(self):
        self.assertIn("error", get_ats_analysis("Python developer", "--- !!! ---"))

    def test_has_spring_framework(self):
        # Framework cases
        self.assertTrue(has_spring_framework("Looking for a Java developer with Spring Boot experience."))
        self.assertTrue(has_spring_framework("Experience with Spring, Hibernate, and Struts."))
        self.assertTrue(has_spring_framework("We are hiring for our Spring 2025 cohort. Candidates must have Spring Framework experience."))
        self.assertTrue(has_spring_framework("Spring Boot Developer for a Spring 2024 project"))
        
        # Seasonal/academic cases
        self.assertFalse(has_spring_framework("Graduated in Spring 2024."))
        self.assertFalse(has_spring_framework("Spring semester 2023: teaching assistant."))
        self.assertFalse(has_spring_framework("Looking for an intern for the Spring term."))
        self.assertFalse(has_spring_framework("Spring/Summer 2024 co-op"))
        self.assertFalse(has_spring_framework("Hiring a Spring Intern"))

    def test_spring_keyword_matching_and_extraction(self):
        # Case 1: Job description mentions Spring 2024 (seasonal). Spring should NOT be extracted as a keyword.
        job_desc = "We are hiring interns for the Spring 2024 term. Basic knowledge of Python is required."
        resume = "Experienced Python developer."
        
        matched, missing = get_matching_keywords(resume, job_desc)
        matched_words = [item["keyword"] for item in matched]
        missing_words = [item["keyword"] for item in missing]
        
        self.assertNotIn("spring", matched_words)
        self.assertNotIn("spring", missing_words)
        self.assertIn("python", matched_words)

        # Case 2: Job description asks for Spring Boot (framework), but resume only has Spring 2024 (seasonal).
        # Spring should be extracted as a missing keyword.
        job_desc_fw = "We need a Backend Developer with Spring Boot and Java."
        resume_seasonal = "Java developer. Graduated in Spring 2024."
        
        matched_fw, missing_fw = get_matching_keywords(resume_seasonal, job_desc_fw)
        matched_words_fw = [item["keyword"] for item in matched_fw]
        missing_words_fw = [item["keyword"] for item in missing_fw]
        
        self.assertIn("java", matched_words_fw)
        self.assertNotIn("spring", matched_words_fw)
        self.assertIn("spring", missing_words_fw)

        # Case 3: Job description asks for Spring Boot (framework), and resume has Spring Boot (framework).
        # Spring should be extracted as a matched keyword.
        resume_fw = "Java developer with Spring Boot experience."
        matched_match, missing_match = get_matching_keywords(resume_fw, job_desc_fw)
        matched_words_match = [item["keyword"] for item in matched_match]
        missing_words_match = [item["keyword"] for item in missing_match]
        
        self.assertIn("java", matched_words_match)
        self.assertIn("spring", matched_words_match)
        self.assertNotIn("spring", missing_words_match)

    def test_seasonal_calendar_words_ignored(self):
        # Job description with many seasonal/calendar words and one skill that is not in the dictionary.
        # The real requirement should be extracted, but not "summer" or "december" or "semester".
        job_desc = "We have an internship for the summer. The summer is a great summer semester. This summer and december you will practice welding."
        resume = "Some candidate resume."
        
        matched, missing = get_matching_keywords(resume, job_desc)
        all_extracted = [item["keyword"] for item in matched] + [item["keyword"] for item in missing]
        
        # 'welding' should be extracted, but 'summer', 'december', 'semester' should be ignored
        self.assertIn("welding", all_extracted)
        self.assertNotIn("summer", all_extracted)
        self.assertNotIn("december", all_extracted)
        self.assertNotIn("semester", all_extracted)

    def test_graduation_dates_ignored(self):
        # Job description with graduation dates and class dates
        job_desc = "Expected Graduation: May 2025. Graduation Date: 12/2026. Class of 2024. Basic knowledge of welding."
        resume = "Some candidate resume."
        
        matched, missing = get_matching_keywords(resume, job_desc)
        all_extracted = [item["keyword"] for item in matched] + [item["keyword"] for item in missing]
        
        # 'welding' should be extracted, but graduation terms, months, and years should be ignored
        self.assertIn("welding", all_extracted)
        self.assertNotIn("graduation", all_extracted)
        self.assertNotIn("expected", all_extracted)
        self.assertNotIn("may", all_extracted)
        self.assertNotIn("2025", all_extracted)
        self.assertNotIn("12/2026", all_extracted)
        self.assertNotIn("2026", all_extracted)
        self.assertNotIn("class", all_extracted)
        self.assertNotIn("2024", all_extracted)

    def test_keywords_match_whole_words_only(self):
        job = "Requires Java, Go, Rust, REST, Git and SQL."
        resume = "JavaScript developer at a digital restaurant group. Good at trust and MySQL."
        matched, missing = get_matching_keywords(resume, job)
        matched_words = [item["keyword"] for item in matched]
        for kw in ("java", "go", "rust", "rest", "git", "sql"):
            self.assertNotIn(kw, matched_words)
            self.assertIn(kw, [item["keyword"] for item in missing])

    def test_keyword_aliases_and_special_tokens(self):
        job = "We use C, C++, .NET, CI/CD, Kubernetes, PostgreSQL, JavaScript and problem solving."
        resume = "Wrote C and C++ services on .NET. Built CI/CD with k8s and Postgres. Strong JS and problem-solving."
        matched, missing = get_matching_keywords(resume, job)
        matched_words = [item["keyword"] for item in matched]
        for kw in ("c", "c++", ".net", "ci/cd", "kubernetes", "postgresql", "javascript", "problem-solving"):
            self.assertIn(kw, matched_words)
        self.assertEqual(missing, [])

    def test_c_language_not_confused_with_other_c(self):
        matched, missing = get_matching_keywords("Python developer", "Plan C and Vitamin C and Python, Git, SQL, AWS, Docker")
        self.assertNotIn("c", [item["keyword"] for item in matched + missing])

    def test_section_headers_must_be_headers(self):
        resume = "Summary\nA developer with experience in skills training and a case study on projects.\nEducation\nBS CS"
        struct = analyze_resume_structure(resume)
        self.assertEqual(struct["found_headers"], ["education"])
        inline = analyze_resume_structure("SKILLS: Python, SQL\nWork Experience\nProjects")
        self.assertEqual(inline["found_headers"], ["experience", "skills", "projects"])

    def test_metrics_and_verbs(self):
        resume = "Cut costs 30%, saved $1.5M, served 12,000 users, grew traffic 3x, handled 10k requests, 5+ clients. Automate builds; developing tools."
        struct = analyze_resume_structure(resume)
        self.assertEqual(struct["metrics_count"], 6)
        self.assertIn("automated", struct["action_verbs_found"])
        self.assertIn("developed", struct["action_verbs_found"])

    def test_cover_letter_greeting_and_signoff_position(self):
        body = "I pay attention to detail and enjoy working with recruiters. " * 20
        cl = analyze_cover_letter(body, "python")
        self.assertFalse(cl["has_greeting"])
        self.assertFalse(cl["has_signoff"])
        cl = analyze_cover_letter("Dear Team,\n" + body + "\nBest regards,\nJo", "python")
        self.assertTrue(cl["has_greeting"])
        self.assertTrue(cl["has_signoff"])

    def test_docx_extraction_includes_tables_in_order(self):
        text = extract_text_from_docx(make_docx(
            paragraph("Jane Doe")
            + "<w:tbl><w:tr><w:tc>" + paragraph("Skills") + "</w:tc><w:tc>" + paragraph("Python, SQL") + "</w:tc>"
            + "<w:tc>" + paragraph("Skills") + "</w:tc></w:tr></w:tbl>"
            + paragraph("Education")))
        self.assertEqual(text.splitlines(), ["Jane Doe", "Skills", "Python, SQL", "Education"])

    def test_docx_extraction_reads_runs_tabs_and_content_controls(self):
        text = extract_text_from_docx(make_docx(
            "<w:p><w:r><w:t>Py</w:t></w:r><w:r><w:t>thon</w:t><w:tab/><w:t>SQL</w:t></w:r></w:p>"
            + "<w:sdt><w:sdtContent>" + paragraph("Template field") + "</w:sdtContent></w:sdt>"))
        self.assertEqual(text.splitlines(), ["Python\tSQL", "Template field"])

    def test_docx_extraction_rejects_bad_files(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(extract_text_from_docx(b"not a zip"), "")
            self.assertEqual(extract_text_from_docx(make_docx("", prefix='<!DOCTYPE x [<!ENTITY a "b">]>')), "")

    def test_c_language_lowercase_only_in_context(self):
        self.assertTrue(has_c_language("Experienced c developer"))
        self.assertTrue(has_c_language("systems work in c/c++"))
        self.assertTrue(has_c_language("knows C++ and c"))
        self.assertFalse(has_c_language("options: a) red b) blue c) green"))
        self.assertFalse(has_c_language("Plan C and vitamin c"))

    def test_continuous_integration_alias(self):
        matched, missing = get_matching_keywords("Maintained CI/CD pipelines", "Experience with continuous integration required.")
        self.assertIn("ci/cd", [item["keyword"] for item in matched])

    def test_short_lines_are_not_headers(self):
        resume = "5 years of experience\nExperience with Python\nStrong skills\nEducation & Training\nProfessional Experience:"
        struct = analyze_resume_structure(resume)
        self.assertEqual(sorted(struct["found_headers"]), ["education", "experience"])
        none = analyze_resume_structure("5 years of experience\nExperience with Python\nStrong skills")
        self.assertEqual(none["found_headers"], [])

    def test_greeting_needs_whole_word(self):
        cl = analyze_cover_letter("I am dearly interested in this role. " * 30, "python")
        self.assertFalse(cl["has_greeting"])

    def test_restful_matches_rest(self):
        matched, missing = get_matching_keywords("Python Java SQL Docker. Developed RESTful APIs.", "Python Java REST SQL Docker")
        self.assertIn("rest", [item["keyword"] for item in matched])
        matched, missing = get_matching_keywords("Python Java SQL Docker.", "Python Java RESTful SQL Docker")
        self.assertIn("rest", [item["keyword"] for item in missing])

if __name__ == "__main__":
    unittest.main()
