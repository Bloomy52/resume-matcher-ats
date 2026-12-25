# analyzer.py
# Copyright (c) 2026 Louie Bloomberg
# SPDX-License-Identifier: AGPL-3.0-only

import gc
import re
import io
import os
import json
import zipfile
from xml.etree import ElementTree

from scoring import Resume, extract_requirements, score_requirements
from skills import CALENDAR, STOPWORDS, has_c_language, has_spring_framework, strip_graduation_dates

# Bump this whenever the same input can produce a different score. Saved with every scan.
ENGINE_VERSION = "2.0"
MAX_TEXT_CHARS = 50000  # about 15 pages; keeps a pasted novel from tying up a Raspberry Pi

# Loading Environment Variables
def _strip_quotes(value):
    # Remove a single matching pair of surrounding quotes (single or double), if present.
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1]
    return value

def read_env():
    # read full .env and set environment variables
    base_dir = os.path.dirname(os.path.abspath(__file__))
    env_path = os.path.join(base_dir, ".env")
    if os.path.exists(env_path):
        with open(env_path, "r") as env_file:
            for line in env_file:
                if "=" in line:
                    key, value = line.strip().split("=", 1)
                    value = _strip_quotes(value)
                    os.environ[key.strip()] = value
    return None

def extract_text_from_pdf(pdf_bytes):
    """Extracts text from PDF bytes using pypdf. Returns empty string on error."""
    try:
        from pypdf import PdfReader  # about 7 MiB, so it is only loaded once someone uploads a PDF
        reader = PdfReader(io.BytesIO(pdf_bytes))
        parts = []
        for page in reader.pages:
            extracted = page.extract_text()
            if extracted:
                parts.append(extracted)
        return "\n".join(parts).strip()
    except Exception as e:
        print(f"Error extracting PDF: {e}")
        return ""
    finally:
        # pypdf's objects point at each other, so free them now instead of letting uploads pile up
        reader = None
        gc.collect()

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MAX_DOCUMENT_XML = 20 * 1024 * 1024  # a small .docx can unzip to something enormous

def extract_text_from_docx(docx_bytes):
    """
    Extracts text from DOCX bytes (paragraphs and tables, in document order). Returns empty string on error.
    A .docx is a zip with the text in word/document.xml, so the standard library is enough. python-docx
    left about 1 MiB of uncollected XML objects behind per upload.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(docx_bytes)) as archive:
            if archive.getinfo("word/document.xml").file_size > _MAX_DOCUMENT_XML:
                raise ValueError("document.xml is too large")
            xml = archive.read("word/document.xml")
        if b"<!DOCTYPE" in xml[:1024]:
            raise ValueError("unexpected DOCTYPE")
        lines = []
        _collect_docx_lines(ElementTree.fromstring(xml).find(_W + "body"), lines)
        return "\n".join(lines).strip()
    except Exception as e:
        print(f"Error extracting DOCX: {e}")
        return ""

def _collect_docx_lines(parent, lines):
    """Walks the document in reading order, adding one entry per non-empty paragraph."""
    for node in parent:
        if node.tag == _W + "p":
            text = _docx_paragraph_text(node)
            if text.strip():
                lines.append(text)
        elif node.tag == _W + "tr":
            # Many resume templates keep skills/experience in tables; merged cells repeat, so de-duplicate per row
            cells = []
            for child in node:
                cell_lines = []
                _collect_docx_lines([child] if child.tag == _W + "p" else child, cell_lines)
                cell_text = "\n".join(cell_lines).strip()
                if cell_text and cell_text not in cells:
                    cells.append(cell_text)
            lines.extend(cells)
        elif len(node):
            _collect_docx_lines(node, lines)

def _docx_paragraph_text(node):
    parts = []
    for child in node:
        if child.tag == _W + "t":
            parts.append(child.text or "")
        elif child.tag == _W + "tab":
            parts.append("\t")
        elif child.tag in (_W + "br", _W + "cr"):
            parts.append("\n")
        elif child.tag == _W + "noBreakHyphen":
            parts.append("-")
        elif child.tag == _W + "p":  # a text box sits inside the paragraph it is anchored to
            parts.append("\n" + _docx_paragraph_text(child))
        elif not child.tag.endswith(("}Fallback", "}pPr")):  # Fallback repeats a text box for old Word versions
            parts.append(_docx_paragraph_text(child))
    return "".join(parts)

def clean_and_normalize(text):
    """Cleans text by converting to lowercase, stripping graduation dates, and replacing special language terms."""
    if not text:
        return ""
    # Strip graduation date patterns before normalizing
    text = strip_graduation_dates(text)
    
    # Normalize programming languages/terms with special chars
    text = text.lower()
    text = text.replace("c++", "cpp")
    text = text.replace("c#", "csharp")
    text = text.replace(".net", "dotnet")
    text = re.sub(r'\b([a-z]+)\.js\b', r'\1js', text)  # node.js -> nodejs, react.js -> reactjs
    text = re.sub(r'\bci\s*/\s*cd\b', 'cicd', text)
    return text

def tokenize(text):
    """Splits text into lowercase alphabetic/numeric tokens, filtering out stopwords."""
    cleaned = clean_and_normalize(text)
    if not cleaned:
        return []
    # Match words: letters, numbers, and dashes inside words
    words = re.findall(r'\b[a-z0-9]+(?:\-[a-z0-9]+)*\b', cleaned)
    # Filter out numeric-only tokens, stopwords, and short words
    tokens = [w for w in words if w not in STOPWORDS and w not in CALENDAR and len(w) > 1 and not w.isdigit()]
    
    # Filter out seasonal/academic 'spring'
    if "spring" in tokens and not has_spring_framework(text):
        tokens = [t for t in tokens if t != "spring"]
        
    return tokens

def match_requirements(resume_text, job_desc_text):
    """Scores the resume against every requirement in the posting. Returns (score, requirement results)."""
    return score_requirements(extract_requirements(job_desc_text), Resume(resume_text))

def keyword_lists(requirements):
    """Splits requirement results into the matched and missing lists the dashboard shows."""
    matched, missing = [], []
    for r in requirements:
        if r["category"] != "Education":
            item = {"keyword": r["requirement"], "category": r["category"]}
            (missing if r["status"] == "missing" else matched).append(item)
    sort_key = lambda x: (x["category"], x["keyword"])
    return sorted(matched, key=sort_key), sorted(missing, key=sort_key)

def get_matching_keywords(resume_text, job_desc_text):
    """Returns the skills from the job description as (matched, missing) lists with categories."""
    return keyword_lists(match_requirements(resume_text, job_desc_text)[1])

SECTION_HEADERS = {
    "experience": ["experience", "employment", "work history", "professional background"],
    "education": ["education", "academic background"],
    "skills": ["skills", "technical skills", "core competencies", "technologies", "technical proficiencies"],
    "projects": ["projects", "personal projects", "academic projects", "key projects"]
}

# Past-tense forms; matched with their stem so "develop", "developing" and "developed" all count
ACTION_VERBS = [
    "led", "developed", "designed", "implemented", "managed", "created", "optimized", "increased", "reduced",
    "accomplished", "authored", "accelerated", "built", "spearheaded", "executed", "improved", "launched",
    "formulated", "automated", "delivered", "collaborated", "analyzed", "architected", "deployed", "engineered",
    "streamlined", "mentored", "migrated", "coordinated", "established", "generated", "achieved", "resolved",
    "initiated", "maintained", "orchestrated", "tested", "trained"
]
_IRREGULAR_VERB_FORMS = {"led": r"led", "built": r"built|build|builds|building"}

def _verb_pattern(past):
    if past in _IRREGULAR_VERB_FORMS:
        return _IRREGULAR_VERB_FORMS[past]
    return re.escape(past[:-2]) + r'(?:ed|e|es|d|s|ing)'

_VERB_PATTERNS = [(v, re.compile(r'\b(?:' + _verb_pattern(v) + r')\b')) for v in ACTION_VERBS]
_METRIC_PATTERN = re.compile(
    r'\$\s?\d[\d,]*(?:\.\d+)?\s?[kmb]?\b'        # $5k, $1.5M, $10,000
    r'|\b\d+(?:\.\d+)?\s?%'                        # 35%
    r'|\b\d+(?:\.\d+)?\s?x\b'                      # 3x
    r'|\b\d+(?:\.\d+)?\s?[km]\+?(?![a-z])'         # 10k, 2M+
    r'|\b\d{1,3}(?:,\d{3})+\+?'                    # 12,000
    r'|\b\d+\+',                                    # 5+
    re.IGNORECASE
)

_HEADER_QUALIFIERS = r'(?:(?:professional|work|relevant|technical|selected|key|additional|academic|personal|core|related|industry)\s+)?'

def _is_header_line(line, synonyms):
    """A header is a line that is just a section name (optionally 'Education & Training'), or a 'Skills: ...' lead-in."""
    phrase = " ".join(re.sub(r'[^a-z&/ ]', ' ', line).split())
    for syn in synonyms:
        name = _HEADER_QUALIFIERS + re.escape(syn)
        if re.fullmatch(name + r'(?:\s*[&/]\s*[a-z]+(?: [a-z]+)?)?', phrase):
            return True
        if re.match(name + r'\s*[:\-\u2013|]', line.strip()):
            return True
    return False

def analyze_resume_structure(resume_text):
    """Analyzes resume layout, sections, formatting, and word density."""
    resume_lower = resume_text.lower()
    
    # Check word count
    words = resume_text.split()
    word_count = len(words)
    
    # Section headers must sit on their own line; the word 'experience' inside a sentence is not a header
    lines = [ln.strip() for ln in resume_lower.splitlines() if ln.strip()]
    found_headers = []
    missing_headers = []
    for section, synonyms in SECTION_HEADERS.items():
        if any(_is_header_line(ln, synonyms) for ln in lines):
            found_headers.append(section)
        else:
            missing_headers.append(section)
            
    # Quantified impact: percentages, currency, multipliers, k/M suffixes, large numbers, 5+
    num_metrics = len(_METRIC_PATTERN.findall(resume_text))
    
    # Strong resume action verbs
    found_verbs = [verb for verb, pat in _VERB_PATTERNS if pat.search(resume_lower)]
            
    return {
        "word_count": word_count,
        "found_headers": found_headers,
        "missing_headers": missing_headers,
        "metrics_count": num_metrics,
        "action_verbs_found": found_verbs[:8] # return top 8 found
    }

def analyze_cover_letter(cover_letter_text, job_desc_text):
    """Analyzes cover letter length, layout, and keyword optimization."""
    if not cover_letter_text or not cover_letter_text.strip():
        return None
        
    cl_lower = cover_letter_text.lower().strip()
    
    word_count = len(cover_letter_text.split())
    
    # Heuristics:
    # 1. Look for recruiter greeting in the opening lines
    opening = cl_lower[:200]
    has_greeting = bool(re.search(r'\b(?:dear|hello|greetings|hiring manager|hiring team|recruiting team|to whom it may concern)\b', opening))
    
    # 2. Check sign-off in the closing lines (a name may follow it)
    closing = cl_lower[-150:]
    has_signoff = bool(re.search(r'\b(?:sincerely|regards|respectfully|thank you|thanks|yours truly|cordially)\b', closing))
    
    # 3. Check for job description keyword alignment
    job_tokens = set(tokenize(job_desc_text))
    cl_tokens = set(tokenize(cover_letter_text))
    overlap = len(job_tokens.intersection(cl_tokens))
    
    # 4. Length scoring
    if 150 <= word_count <= 450:
        length_status = "Good"
    elif word_count < 150:
        length_status = "Too Short"
    else:
        length_status = "Too Long"
        
    # Cover letter rating out of 100
    cl_score = 40 # Base score for submitting
    if has_greeting: cl_score += 15
    if has_signoff: cl_score += 15
    if length_status == "Good": cl_score += 15
    cl_score += min(15, overlap * 2.0) # Overlap bonus up to 15 points
    
    suggestions = []
    if not has_greeting:
        suggestions.append("Add a formal greeting at the beginning (e.g., 'Dear Hiring Manager' or 'Dear [Company] Recruiting Team').")
    if not has_signoff:
        suggestions.append("Add a formal sign-off at the end (e.g., 'Sincerely' or 'Best regards') followed by your name.")
    if length_status == "Too Short":
        suggestions.append(f"Your cover letter is very brief ({word_count} words). Aim for at least 200-300 words to explain your motivation.")
    elif length_status == "Too Long":
        suggestions.append(f"Your cover letter is lengthy ({word_count} words). Keep it concise (under 400 words) to respect the recruiter's time.")
    if overlap < 5:
        suggestions.append("Incorporate more key technical terms and skills from the job description to demonstrate alignment.")
        
    return {
        "word_count": word_count,
        "cl_score": int(cl_score),
        "has_greeting": has_greeting,
        "has_signoff": has_signoff,
        "keyword_overlap": overlap,
        "length_status": length_status,
        "suggestions": suggestions
    }

def _analyze_with_gemini(resume_text, job_desc_text, cover_letter_text, api_key):
    import urllib.request  # only needed when Gemini is enabled

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key={api_key}"
    
    prompt = (
        "You are an expert Applicant Tracking System (ATS) auditor. Analyze the following candidate's resume "
        "against the provided job description. If a cover letter is provided, analyze it as well.\n\n"
        "### Job Description:\n"
        f"{job_desc_text}\n\n"
        "### Resume:\n"
        f"{resume_text}\n\n"
    )
    if cover_letter_text:
        prompt += (
            "### Cover Letter:\n"
            f"{cover_letter_text}\n\n"
        )
    else:
        prompt += "No cover letter was provided.\n\n"
        
    prompt += (
        "Perform a thorough match analysis:\n"
        "1. Calculate a realistic Match Score (0 to 100) based on how well the candidate's skills and experience align with the job description. Do not be overly generous—scoring should reflect actual alignment.\n"
        "2. Identify technical, soft, and business keywords that are matched, and those that are missing but requested.\n"
        "3. Evaluate the resume structure, word count, metrics (numbers indicating impact), and action verbs.\n"
        "4. If a cover letter is provided, analyze its layout, greeting, signoff, length, and keyword overlap, and score it out of 100.\n"
        "5. Provide actionable suggestions for improving the resume (and cover letter, if provided).\n\n"
        "Provide your output exactly in the requested JSON schema structure."
    )
    
    schema = {
        "type": "OBJECT",
        "properties": {
            "match_score": {"type": "INTEGER"},
            "interview_likelihood": {"type": "STRING"},
            "likelihood_percentage": {"type": "INTEGER"},
            "word_count": {"type": "INTEGER"},
            "metrics_found": {"type": "INTEGER"},
            "action_verbs": {
                "type": "ARRAY",
                "items": {"type": "STRING"}
            },
            "sections_found": {
                "type": "ARRAY",
                "items": {"type": "STRING"}
            },
            "sections_missing": {
                "type": "ARRAY",
                "items": {"type": "STRING"}
            },
            "keywords": {
                "type": "OBJECT",
                "properties": {
                    "matched": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "keyword": {"type": "STRING"},
                                "category": {"type": "STRING"}
                            },
                            "required": ["keyword", "category"]
                        }
                    },
                    "missing": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "keyword": {"type": "STRING"},
                                "category": {"type": "STRING"}
                            },
                            "required": ["keyword", "category"]
                        }
                    },
                    "match_ratio": {"type": "STRING"}
                },
                "required": ["matched", "missing", "match_ratio"]
            },
            "suggestions": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "type": {"type": "STRING"},
                        "priority": {"type": "STRING"},
                        "message": {"type": "STRING"}
                    },
                    "required": ["type", "priority", "message"]
                }
            },
            "cover_letter": {
                "type": "OBJECT",
                "properties": {
                    "word_count": {"type": "INTEGER"},
                    "cl_score": {"type": "INTEGER"},
                    "has_greeting": {"type": "BOOLEAN"},
                    "has_signoff": {"type": "BOOLEAN"},
                    "keyword_overlap": {"type": "INTEGER"},
                    "length_status": {"type": "STRING"},
                    "suggestions": {
                        "type": "ARRAY",
                        "items": {"type": "STRING"}
                    }
                },
                "required": ["word_count", "cl_score", "has_greeting", "has_signoff", "keyword_overlap", "length_status", "suggestions"]
            }
        },
        "required": [
            "match_score",
            "interview_likelihood",
            "likelihood_percentage",
            "word_count",
            "metrics_found",
            "action_verbs",
            "sections_found",
            "sections_missing",
            "keywords",
            "suggestions"
        ]
    }
    
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": prompt
                    }
                ]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": schema
        }
    }
    
    req_body = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    req = urllib.request.Request(url, data=req_body, headers=headers, method="POST")
    
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            res_data = response.read().decode("utf-8")
            res_json = json.loads(res_data)
            content_text = res_json['candidates'][0]['content']['parts'][0]['text']
            parsed_analysis = json.loads(content_text)
            parsed_analysis["parser_used"] = "gemini"
            return parsed_analysis
    except Exception as e:
        print(f"Error calling Gemini API: {e}")
        return None

def get_ats_analysis(resume_text, job_desc_text, cover_letter_text=None, parser_mode='local'):
    """
    Runs the complete ATS analysis pipeline.
    Combines requirement matching, structural checks, and cover letter checks
    to build a detailed report.
    """
    if not resume_text or not resume_text.strip():
        return {"error": "Resume text is empty"}
    if not job_desc_text or not job_desc_text.strip():
        return {"error": "Job description is empty"}
        
    if parser_mode == 'gemini':
        api_key = os.environ.get('GEMINI_API_KEY')
        if api_key:
            gemini_result = _analyze_with_gemini(resume_text, job_desc_text, cover_letter_text, api_key)
            if gemini_result:
                return gemini_result
            else:
                print("Gemini analysis failed. Falling back to local engine.")
        else:
            print("Gemini API key missing. Falling back to local engine.")
        
    resume_text = resume_text[:MAX_TEXT_CHARS]
    job_desc_text = job_desc_text[:MAX_TEXT_CHARS]

    # 1. Match the resume against each requirement in the posting
    match_score, requirements = match_requirements(resume_text, job_desc_text)
    if not requirements:
        return {"error": "Couldn't find any requirements in that job description. Paste the full posting and try again."}
    matched_kws, missing_kws = keyword_lists(requirements)
    total_kws = len(matched_kws) + len(missing_kws)
    
    # 2. Analyze resume layout structure
    struct_metrics = analyze_resume_structure(resume_text)
    
    # 3. Analyze cover letter if provided
    cl_metrics = analyze_cover_letter(cover_letter_text, job_desc_text)
    
    # 4. Calculate Interview Likelihood
    # A mix of match score, structure completeness, and metrics presence.
    likelihood_val = match_score
    if struct_metrics["metrics_count"] >= 3:
        likelihood_val += 5 # bonus for metrics
    if not struct_metrics["missing_headers"]:
        likelihood_val += 5 # bonus for complete sections
    if cl_metrics and cl_metrics["cl_score"] >= 80:
        likelihood_val += 5 # bonus for good cover letter
        
    likelihood_val = min(100, likelihood_val)
    
    if likelihood_val >= 80:
        interview_likelihood = "High Match"
        likelihood_percentage = int(likelihood_val)
    elif likelihood_val >= 55:
        interview_likelihood = "Moderate Match"
        likelihood_percentage = int(likelihood_val)
    else:
        interview_likelihood = "Low Match"
        likelihood_percentage = int(likelihood_val)
        
    # 5. Generate suggestions for improvement
    suggestions = []
    
    # Section Header suggestions
    if struct_metrics["missing_headers"]:
        missing_list = ", ".join([h.capitalize() for h in struct_metrics["missing_headers"]])
        suggestions.append({
            "type": "structure",
            "priority": "High",
            "message": f"Missing critical section headers: **{missing_list}**. Recruiters and ATS scanners look for these labels to parse your document."
        })
        
    # Keyword suggestions: the gaps that cost the most points come first
    gaps = sorted((r for r in requirements if r["status"] == "missing" and r["category"] != "Education"),
                  key=lambda r: -r["weight"])
    if gaps:
        top_missing = [r["requirement"] for r in gaps[:5]]
        missing_str = ", ".join([f"'{k}'" for k in top_missing])
        suggestions.append({
            "type": "keywords",
            "priority": "High",
            "message": f"These requirements carry the most weight and don't show up in your resume: **{missing_str}**. If you have done any of them, say so in a Projects or Experience bullet. If you haven't, leave them out."
        })
        
    # Quantifying impact
    if struct_metrics["metrics_count"] < 3:
        suggestions.append({
            "type": "formatting",
            "priority": "Medium",
            "message": f"Only found {struct_metrics['metrics_count']} metrics/numbers in your experience. Recruiters love seeing quantified results (e.g., 'reduced load time by 30%', 'managed $5k budget'). Add more numbers to prove your impact."
        })
        
    # Word count check
    w_count = struct_metrics["word_count"]
    if w_count < 300:
        suggestions.append({
            "type": "formatting",
            "priority": "Medium",
            "message": f"Your resume is very short ({w_count} words). Expanding on project details, technologies used, and responsibilities can increase keyword matches."
        })
    elif w_count > 1000:
        suggestions.append({
            "type": "formatting",
            "priority": "Low",
            "message": f"Your resume is quite long ({w_count} words). Aim for a concise, high-impact one-page resume (roughly 400-800 words) so recruiters can scan it in 6 seconds."
        })
        
    # Action verbs check
    if len(struct_metrics["action_verbs_found"]) < 3:
        suggestions.append({
            "type": "content",
            "priority": "Low",
            "message": "Start your experience bullet points with strong action verbs (e.g., *designed*, *spearheaded*, *automated*, *optimized*) instead of passive language like 'responsible for'."
        })
        
    res = {
        "match_score": match_score,
        "interview_likelihood": interview_likelihood,
        "likelihood_percentage": likelihood_percentage,
        "word_count": w_count,
        "metrics_found": struct_metrics["metrics_count"],
        "action_verbs": struct_metrics["action_verbs_found"],
        "sections_found": [s.capitalize() for s in struct_metrics["found_headers"]],
        "sections_missing": [s.capitalize() for s in struct_metrics["missing_headers"]],
        "keywords": {
            "matched": matched_kws,
            "missing": missing_kws,
            "match_ratio": f"{len(matched_kws)} / {total_kws}" if total_kws > 0 else "0 / 0"
        },
        "requirements": requirements,
        "cover_letter": cl_metrics,
        "suggestions": suggestions,
        "parser_used": "local",
        "engine_version": ENGINE_VERSION
    }

    if parser_mode == 'gemini':
        res["suggestions"].insert(0, {
            "type": "system",
            "priority": "High",
            "message": "Notice: Gemini API key is missing or the call failed. Fell back to Local NLP matching."
        })

    return res
