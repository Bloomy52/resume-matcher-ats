# cover_letter.py
# Copyright (c) 2026 Louie Bloomberg
# SPDX-License-Identifier: AGPL-3.0-only

"""Scores a cover letter on the four things career centers and recruiters ask for.

    relevance (40)  it talks about what this job needs
    evidence  (30)  it backs that up with things the writer actually did
    tailoring (15)  it names this role and company, with no template left behind
    format    (15)  greeting, sign-off and length

Requirements come from scoring.extract_requirements(), so the letter and the resume are judged
against the same list. A polished letter that could go to any employer cannot score well.
"""

import re

from posting import parse_posting, split_long_lines
from scoring import PARTIAL, Resume, extract_requirements
from skills import ALL_SKILLS, CALENDAR, FILLER, SOFT_SKILLS, STOPWORDS, canonicalise, stem, words

POINTS = {'relevance': 40, 'evidence': 30, 'tailoring': 15, 'format': 15}
SHORT, LONG = 150, 450        # words
KEY_REQUIREMENTS = 8          # a letter goes deep on a few things, it does not list all of them
FULL_PROOF_SENTENCES = 5
WRONG_JOB_CAP = 60            # best score for a letter that never names this role or company
PLACEHOLDER_PENALTY = 25
COPIED_SHARE = 0.35           # share of eight-word runs taken from the posting

_GREETING = re.compile(r"\b(?:dear|hello|hi|greetings|good (?:morning|afternoon)|hiring manager|hiring team|recruiting team|to whom it may concern)\b", re.IGNORECASE)
_SIGNOFF = re.compile(r"\b(?:sincerely|regards|respectfully|thank you|thanks|yours truly|cordially|best|warmly)\b", re.IGNORECASE)
_IMPERSONAL = re.compile(r"\bto whom(?:soever)? it may concern\b|\bdear sir\b|\bdear madam\b|\bsir or madam\b", re.IGNORECASE)
_PLACEHOLDER = re.compile(
    r"\[[^\[\]\n]{2,60}\]|\{[^{}\n]{2,60}\}|<(?:company|name|position|role|title|insert)[^<>\n]{0,40}>|_{4,}"
    r"|\b(?:XYZ|ABC) (?:Company|Corp(?:oration)?|Inc)\b|\binsert (?:company|name|position|role) (?:name|here)\b|\blorem ipsum\b", re.IGNORECASE)
_CLICHES = re.compile(
    r"\b(?:hard[ -]?work(?:er|ing)|fast learner|quick learner|team player|think(?:s|ing)? outside (?:of )?the box|go(?:es|ing)? the extra mile"
    r"|give 1[01]0%|results[ -]driven|detail[ -]oriented|self[ -]starter|perfect (?:candidate|fit)|ideal candidate|great (?:fit|addition)|dream job"
    r"|passionate about|fast[ -]paced environments?|highly motivated|dynamic (?:and|individual)|proven track record|excellent reputation"
    r"|hit the ground running|synergy|wealth of experience|make a difference|ever since i was)\b", re.IGNORECASE)

# Something the writer did, not something they are or hope to be
_DID = re.compile(
    r"\b(?:(?:i|we)(?:'ve|'d)?|which|and|that)\s+(?:(?:have|has|had|been|also|then|personally|recently|successfully|just|later|once|even|both|regularly)\s+)*"
    r"(?!(?:need|proceed|feed|succeed|exceed|speed|indeed|interested|excited|motivated|dedicated|skilled|experienced|organized|"
    r"attached|enclosed|advanced|started|detailed|varied|related|limited|unmatched|believed|wanted|loved|enjoyed|hoped|liked|looked|needed|admired|applied|decided|used)\b)"
    r"(?:[a-z]{2,}ed|built|done|written|driven|spoken|grown|taken|given|shown|begun|led|wrote|ran|made|taught|grew|cut|won|sold|drew|kept|held|brought|found|set|put|began|took|gave|met|spent|"
    r"spoke|shot|split|dealt|oversaw|rebuilt|rewrote|earned|went|saw|noticed)\b", re.IGNORECASE)
# 'I resolve 25 tickets a day' counts too, but only next to a number
_DOES = re.compile(
    r"\bi\s+(?:(?:also|currently|regularly|now|often|usually)\s+)*(?!(?:am|have|had|was|can|could|will|would|may|might|do|did|know|love|like|want|believe|think"
    r"|hope|feel|look|pride|enjoy|need|admire|see|saw|understand|bring|plan|wish|thrive|possess|offer|graduate|finish|give|just)\b)[a-z]{3,}\b", re.IGNORECASE)
_RESULT = re.compile(
    r"\$\s?\d|\b\d[\d,.]*\s?(?:%|percent)|\b\d[\d,]*\+?(?:\.\d+)?\s?(?:k|m|x|million|thousand)?\+?\s+(?!(?:years?|semesters?)\b)[a-z]"
    r"|\bfrom \S+ (?:\w+ )?to\b.{0,20}\d|\b(?:more than|over|nearly|about|by) (?:\d|half|a third|a quarter)"
    r"|\b(?:two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|forty|fifty|hundred|dozens?)\s+[a-z]", re.IGNORECASE)

_COMPANY_PATTERNS = [re.compile(p) for p in (
    r"(?m)^\s*Company(?: name)?\s*:\s*([A-Z][\w&.' -]{1,40}?)\s*$",
    r"\b[Aa]bout ((?:[A-Z][\w&.'-]+ ?){1,4})(?=\s*(?::|\n|$))",
    r"(?m)(?:^|[.!?:]\s+)((?:[A-Z][\w&.'-]+ ){1,4})(?:is|was|has been) (?:an? |the |one of |looking|seeking|hiring|searching|recruiting)",
    r"\b(?:[Jj]oin|[Aa]t|[Ww]ork for) ((?:[A-Z][\w&'-]+ ?){1,4})(?=,| we\b| you\b| as\b| is\b|[.!\n])",
)]
_NOT_A_COMPANY = frozenset("""we our us this the you your role job position company team candidate it its they who what about description
    requirements qualifications responsibilities benefits overview summary department location office home remote microsoft google excel
    now today here universities""".split()) | STOPWORDS
_ROLE_NOISE = STOPWORDS | FILLER | CALENDAR


def _sentences(text):
    """Joins wrapped lines (PDFs break every line) and splits into sentences."""
    joined = ' '.join(line for line in split_long_lines(text) if line)
    joined = re.sub(r'\b(Mr|Mrs|Ms|Dr|St|Inc|Corp|Co|U\.S|Ph\.D|B\.S|a\.m|p\.m)\.', r'\1', joined)
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+(?=["\'(]?[A-Z0-9])', joined) if s.strip()]


def find_company(posting):
    """Best guess at the employer's name, or None. Only used when the posting states it plainly."""
    text = posting.replace('’', "'")[:20000]
    for pattern in _COMPANY_PATTERNS:
        for match in pattern.finditer(text):
            name = match.group(1).strip(" .,'-")
            if name and name.split()[0].lower() not in _NOT_A_COMPANY and not any(w in ALL_SKILLS for w in words(canonicalise(name))):
                return name
    return None


def _mentions_company(letter, company):
    plain = lambda s: ' '.join(re.sub(r'[^a-z0-9\s]', '', s.lower()).split())
    name = re.sub(r'\b(?:inc|llc|corp|corporation|company|co|ltd|group)\b', '', plain(company)).strip()
    return bool(name) and re.search(rf'\b{re.escape(name)}\b', plain(letter)) is not None


def _role_terms(posting):
    title = next((line for section, line in parse_posting(posting) if section == 'title'), '')
    title = re.split(r'\s[-–—|]\s|[(,]', title)[0]
    return [w for w in words(title.lower()) if w not in _ROLE_NOISE or w in ('assistant', 'engineer')]


def _copied_share(letter, posting):
    runs = lambda text: [tuple(w[i:i + 8]) for w in [re.findall(r'[a-z0-9]+', text.lower())] for i in range(len(w) - 7)]
    ours = runs(letter)
    theirs = set(runs(posting))
    return sum(r in theirs for r in ours) / len(ours) if ours else 0.0


def _is_soft(requirement):
    return requirement['kind'] != 'degree' and all(term in SOFT_SKILLS for option in requirement['options'] for term in option)


def analyze_cover_letter(letter, posting, resume_text=None):
    """Returns the cover letter report, or None when there is no letter."""
    if not letter or not letter.strip():
        return None

    letter = letter.replace('’', "'")
    word_count = len(letter.split())
    sentences = _sentences(letter)
    requirements = [r for r in extract_requirements(posting) if not _is_soft(r)]
    reader = Resume('\n'.join(sentences))  # sentences, not lines, so wrapping cannot change the score
    credits = [(r, reader.credit(r)) for r in requirements]
    addressed = [r for r, credit in credits if credit >= PARTIAL]
    placeholders = list(dict.fromkeys(m.group(0) for m in _PLACEHOLDER.finditer(letter)))
    cliches = list(dict.fromkeys(m.group(0).lower() for m in _CLICHES.finditer(letter)))
    copied = _copied_share(letter, posting) >= COPIED_SHARE

    # Relevance: covering the weight of about eight typical requirements earns everything
    weights = sorted((r['weight'] for r in requirements), reverse=True)
    target = sum(weights) / len(weights) * min(KEY_REQUIREMENTS, len(weights)) if weights else 0
    covered = sum(r['weight'] * credit for r, credit in credits)
    relevance = min(1.0, covered / target) if target else 0.0

    # Evidence: sentences that say what the writer did and tie it to the job or to a result
    proof = 0.0
    results = 0
    for sentence in sentences:
        has_result = bool(_RESULT.search(sentence))
        if not (_DID.search(sentence) or (has_result and _DOES.search(sentence))):
            continue
        facts = Resume(sentence)
        about_job = any(facts.credit(r) >= PARTIAL for r in requirements)
        results += has_result
        proof += 1.0 if about_job and has_result else 0.7 if about_job else 0.4 if has_result else 0.0
    # Achievements only count as far as they concern this job, so another field's letter cannot collect them
    evidence = min(1.0, proof / FULL_PROOF_SENTENCES) * min(1.0, 0.1 + relevance)
    if not proof:
        relevance *= 0.75  # naming skills without a single example is a list, not a letter
    if copied:
        relevance *= 0.3
        evidence *= 0.3

    # Tailoring: the role, and the company when the posting says who it is
    role = _role_terms(posting)
    letter_stems = {stem(w) for w in words(letter.lower())}
    names_role = bool(role) and sum(stem(w) in letter_stems for w in role) / len(role) >= 0.6
    company = find_company(posting)
    names_company = bool(company) and _mentions_company(letter, company)
    if company:
        tailoring = 0.5 * names_role + 0.5 * names_company
    else:
        tailoring = 1.0 if names_role else 0.0
    if not role and not company:
        tailoring = relevance

    has_greeting = bool(_GREETING.search(letter.strip()[:200]))
    has_signoff = bool(_SIGNOFF.search(letter.strip()[-150:]))
    length_status = 'Too Short' if word_count < SHORT else 'Too Long' if word_count > LONG else 'Good'
    length = 1.0 if length_status == 'Good' else max(0.0, 1 - (SHORT - word_count) / 100) if word_count < SHORT else max(0.0, 1 - (word_count - LONG) / 300)
    layout = 0.25 * has_greeting + 0.25 * has_signoff + 0.5 * length

    shares = {'relevance': relevance, 'evidence': evidence, 'tailoring': tailoring, 'format': layout}
    breakdown = {name: {'score': round(POINTS[name] * share), 'max': POINTS[name]} for name, share in shares.items()}
    score = sum(part['score'] for part in breakdown.values()) - (PLACEHOLDER_PENALTY if placeholders else 0)
    if (role or company) and not names_role and not names_company:
        score = min(score, WRONG_JOB_CAP)

    return {
        'word_count': word_count,
        'cl_score': max(0, min(100, score)),
        'has_greeting': has_greeting,
        'has_signoff': has_signoff,
        'keyword_overlap': len(addressed),
        'length_status': length_status,
        'breakdown': breakdown,
        'addressed': [r['label'] for r in sorted(addressed, key=lambda r: -r['weight'])],
        'suggestions': _suggestions(letter, word_count, length_status, has_greeting, has_signoff, requirements, credits, shares,
                                    results, placeholders, cliches, copied, company, names_company, names_role, resume_text),
    }


def _quote(items, limit=3):
    return ', '.join(f"'{item}'" for item in items[:limit])


def _suggestions(letter, word_count, length_status, has_greeting, has_signoff, requirements, credits, shares,
                 results, placeholders, cliches, copied, company, names_company, names_role, resume_text):
    """What to fix, biggest problem first."""
    tips = []
    if placeholders:
        tips.append(f"Fill in the template text you left behind: {_quote(placeholders)}.")
    if copied:
        tips.append("Large parts of this letter are copied from the job description. Describe your own work instead.")

    missing = sorted((r for r, credit in credits if credit < PARTIAL and r['kind'] != 'degree'), key=lambda r: -r['weight'])
    if shares['relevance'] < 0.8 and missing:
        on_resume = []
        if resume_text and resume_text.strip():
            resume = Resume(resume_text)
            on_resume = [r['label'] for r in missing if resume.credit(r) >= PARTIAL]
        if on_resume:
            tips.append(f"Your resume covers {_quote(on_resume)} but this letter doesn't mention it. Pick one or two and tell the story behind them.")
        else:
            tips.append(f"The posting cares about {_quote([r['label'] for r in missing])}. If you have done any of these, say where and how.")
    if shares['evidence'] < 0.45:
        tips.append("Show, don't tell. Pick something you did that this job needs, then say what you did and what changed because of it.")
    elif not results:
        tips.append("Add a number to one of your examples, such as how many people you helped or how much time you saved.")

    if company and not names_company:
        tips.append(f"Mention {company} by name and say why you want to work there in particular.")
    if not names_role and shares['tailoring'] < 1:
        tips.append("Name the job you are applying for in the first paragraph.")
    if len(cliches) >= 2:
        tips.append(f"Phrases like {_quote(cliches)} show up in most letters. Swap them for an example only you could give.")

    if not has_greeting:
        tips.append("Add a greeting at the beginning, such as 'Dear Hiring Manager' or, better, the person's name.")
    elif _IMPERSONAL.search(letter):
        tips.append("Swap the old-fashioned greeting for the hiring manager's name, or 'Dear Hiring Manager' if you can't find it.")
    if not has_signoff:
        tips.append("Add a sign-off at the end, such as 'Sincerely', followed by your name.")
    if length_status == 'Too Short':
        tips.append(f"Your letter is brief ({word_count} words). Aim for 200 to 400, and spend the extra words on one good example.")
    elif length_status == 'Too Long':
        tips.append(f"Your letter is long ({word_count} words). Keep it under 400 and cut whatever your resume already says.")
    return tips
