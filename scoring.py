# scoring.py
# Copyright (c) 2026 Louie Bloomberg
# SPDX-License-Identifier: AGPL-3.0-only

"""Scores a resume by checking each requirement in the posting, one at a time.

1. posting.parse_posting() removes boilerplate and labels each line.
2. extract_requirements() turns those lines into separate requirements with a weight.
3. Resume finds the best evidence for each one and gives it 0 to 1 credit.
4. The score is the weighted share of credit, stretched onto a 0-100 scale.

Everything is plain set and dictionary work, so the same input always gives the same score.
"""

import os
import re
from difflib import SequenceMatcher

from posting import BULLET, parse_posting, split_long_lines
from skills import (ALL_SKILLS, BUSINESS_SKILLS, CALENDAR, FILLER, SOFT_SKILLS, STOPWORDS, TECH_SKILLS,
                    canonicalise, category, display, stem, words)

SECTION_WEIGHTS = {'title': 0.8, 'required': 1.0, 'duties': 0.7, 'preferred': 0.4, 'intro': 0.4}
MAX_REQUIREMENTS = 25      # long postings repeat themselves; only the weightiest lines decide the score
UNKNOWN_WORD_WEIGHT = 0.6  # a word that is in no list: probably a product name, possibly a typo
MIN_CREDIT = 0.45          # less overlap than this is a coincidence
MET, PARTIAL = 0.75, 0.45
CURVE = 0.85               # a tailored resume rarely echoes every line; see score_requirements()

# Knowing the thing on the right is good evidence for the broader thing on the left
_IMPLIED_BY = {
    'microsoft-office': ('excel', 'powerpoint'), 'cicd': ('jenkins', 'circleci'), 'git': ('github', 'gitlab'),
    'agile': ('scrum', 'kanban'), 'erp': ('sap', 'netsuite', 'oracle'), 'siem': ('splunk', 'sentinel'),
    'crm': ('salesforce', 'hubspot'), 'cloud-computing': ('aws', 'azure', 'gcp'), 'unit-testing': ('pytest', 'jest', 'junit', 'mocha'),
    'testing': ('qa', 'unit-testing', 'selenium', 'cypress', 'pytest', 'jest'), 'adobe-creative-suite': ('photoshop', 'illustrator', 'indesign'),
    'machine-learning': ('scikit-learn', 'tensorflow', 'pytorch', 'deep-learning'), 'database': ('sql', 'mysql', 'postgresql', 'mongodb'),
    'cad': ('autocad', 'solidworks', 'fusion-360', 'civil3d', 'revit'), 'autocad': ('civil3d',), 'teamwork': ('collaboration',),
    'collaboration': ('teamwork',), 'data-analysis': ('statistics', 'pandas', 'tableau', 'powerbi'), 'api': ('rest', 'graphql'),
    'accounting': ('general-ledger', 'gaap'), 'ehr': ('epic',), 'devops': ('cicd', 'docker', 'kubernetes', 'terraform'),
    'networking': ('tcpip', 'dns', 'dhcp', 'vpn', 'firewall'), 'web-development': ('html', 'react', 'javascript'), 'presentation': ('powerpoint',), 'ui-ux': ('figma',),
}
_IMPLIED_CREDIT = 0.8

_IGNORED = frozenset(stem(w) for w in STOPWORDS | FILLER | CALENDAR) - ALL_SKILLS
_weights = None


def _term_weights():
    """Loads term_weights.txt on first use."""
    global _weights
    if _weights is None:
        _weights = {}
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'term_weights.txt')
        with open(path, encoding='utf-8') as f:
            for line in f:
                if not line.startswith('#'):
                    weight, *stems = line.split()
                    _weights.update(dict.fromkeys(stems, float(weight)))
    return _weights


# Office basics are on nearly every resume, so matching them says little about fit
_COMMON_TOOLS = frozenset(('microsoft-office', 'google-workspace', 'powerpoint', 'windows'))
# Real skills, but also words every company uses about itself
_BROAD = frozenset(('management', 'operations', 'strategy', 'sales', 'marketing', 'finance', 'recruiting', 'testing', 'database', 'networking'))
# 'BLS certification' is about BLS; the second word alone should not earn credit
_GENERIC = frozenset(stem(w) for w in """certification license system software tool technology solution process report document
    data program project product service technique method platform procedure activity material information record result""".split())


def _word_weight(word):
    if word in ALL_SKILLS:
        return 0.35 if word in SOFT_SKILLS else 1.0
    if word in _GENERIC:
        return 0.2
    return _term_weights().get(word, UNKNOWN_WORD_WEIGHT)


# ---------------------------------------------------------------------------
# Degrees
# ---------------------------------------------------------------------------

_DEGREES = (
    (4, r"ph\.?\s?d\.?|doctorate|doctoral"),
    # Abbreviations are case-sensitive, and 'MS Excel' is a program, not a degree
    (3, r"master(?:'?s)?(?= degree| of| in\b)|(?-i:MBA|MEng|M\.?S\.?c?\.?(?=,? in\b| degree|,? (?!Office|Excel|Word|SQL|Access|Teams|Project|PowerPoint"
        r"|Outlook|Windows|Dynamics|Azure|Visio|SharePoint|Paint)[A-Z][a-z])|M\.?A\.?(?= in\b))"),
    (2, r"bachelor(?:'?s)?|b\.?\s?s\.?\s?[cen]?\.?(?![a-z&])|b\.?\s?a\.?(?![a-z&])|bba|bsba|bsd|bfa|undergraduate degree|(?:college|university) degree"),
    (1, r"[Aa]ssociate(?:'?s)? (?:[Dd]egree|of)|A\.?A\.?S?\.?(?![A-Za-z&])|A\.?S\.?(?= in| degree| [A-Z])"),
)
_DEGREES = [(level, re.compile(r'(?<![\w.&/])(?:' + p + r')', re.IGNORECASE if level != 1 else 0)) for level, p in _DEGREES]
_BARE_DEGREE = re.compile(r"(?<!\w)(?:a |your )?(?:\w+ )?degree(?= in\b| or\b|$|,)|pursuing a degree", re.IGNORECASE)
_DEGREE_FIELDS = re.compile(
    r"^[^,;]{0,40}?\b(?:in|of)\s+(.+?)(?:,?\s*(?:or|and)\s+(?:an? )?(?:\w+ )?(?:related|similar|equivalent|relevant)\b[^,;.]*|\s+from\b.*|;|$)", re.IGNORECASE)
_DEGREE_LABELS = {1: "Associate degree", 2: "Bachelor's degree", 3: "Master's degree", 4: "PhD"}


# Dictionary skills that are also things people major in
_MAJORS = frozenset(('statistics', 'data-science', 'software-engineering', 'cybersecurity', 'data-analysis', 'networking', 'web-development'))


def _is_subject(part):
    """False for the first thing after a list of majors that is not a major, such as 'Python' or 'strong Excel skills'."""
    if re.match(r'\s*(?:advanced|strong|excellent|solid|proficien|experience|knowledge|knows?|plus|at least|minimum|\d)', part, re.IGNORECASE):
        return False
    return not any(w in TECH_SKILLS and w not in _MAJORS for w in words(canonicalise(part)))


def _find_degree(text):
    """Returns (lowest level that satisfies the text, position) or None."""
    found = [(level, m) for level, p in _DEGREES for m in p.finditer(text)]
    if not found:
        m = _BARE_DEGREE.search(text)
        return (2, m) if m else None
    return min(found, key=lambda x: x[0])


def _content(text):
    """Stems that carry meaning, in order, without repeats."""
    return tuple(dict.fromkeys(s for s in map(stem, words(text)) if s not in _IGNORED and not s.isdigit() and (len(s) > 1 or s in ALL_SKILLS)))


def _take_degree(sentence):
    """Splits a degree requirement off a sentence. Returns (requirement or None, remaining text)."""
    found = _find_degree(sentence)
    if not found or re.search(r"not required", sentence, re.IGNORECASE):
        return None, sentence
    level, match = found
    tail = sentence[match.start():]
    fields, end = (), len(tail)
    listed = _DEGREE_FIELDS.match(tail)
    if listed:
        names, taken = [], listed.start(1)
        for part in re.split(r'(,\s*(?:or|and)?\s*|\s+or\s+|\s+and\s+|/)', listed.group(1)):
            # 'Finance, Accounting, or Economics, advanced Excel skills': stop where the subjects stop
            if not _is_subject(part):
                break
            taken += len(part)
            if re.search(r'\w{3}', part) and len(part.split()) <= 4 and _content(canonicalise(part)):
                names.append(part.strip())
        fields = tuple(dict.fromkeys(names))[:6]
        end = listed.end() if taken >= listed.end(1) else taken
    else:
        end = match.end() - match.start()
        end += len(re.match(r"\s*(?:degree)?", tail[end:]).group(0))
    label = _DEGREE_LABELS[level] + (f" ({' / '.join(fields)})" if fields else '')
    terms = tuple(_content(canonicalise(f)) for f in fields)
    requirement = {'label': label, 'kind': 'degree', 'level': level, 'options': terms, 'category': 'Education'}
    return requirement, sentence[:match.start()] + ' , ' + tail[end:]


# ---------------------------------------------------------------------------
# Posting -> requirements
# ---------------------------------------------------------------------------

_SEPARATOR = re.compile(
    r"(\s*(?:,\s*(?:and/or|and|or)\b|,|;|:|\band/or\b|\bor\b|\band\b|(?<=\w)/(?=\w)|\s/\s|&(?=\s)|\s[-–—]\s"
    r"|\b(?:such as|e\.?g\.?|i\.?e\.?|like|including|with|within|using|via|through|for|to|by|from|on|at|as|in|into|across|between|about|during|per|against|under|that|which|who|while|when|where|is|are|be|will|have|has|if)\b\.?)\s*)", re.IGNORECASE)
_ANY = re.compile(r'\bor\b|^\s*/\s*$', re.IGNORECASE)
_EXAMPLES = re.compile(r'(?:such as|\be\.?g\b|\blike\b|\bi\.?e\b)', re.IGNORECASE)
_PROPER = re.compile(r"(?<![.!?]\s)(?<!^)\b(?:[A-Z][a-z]+[A-Z]\w*|[A-Z]{2,}\w*|[A-Z][a-z]{2,})\b")


def _split_items(sentence):
    """Yields lists of alternatives: ['Java', 'Python'] for 'Java or Python', ['SQL'] for a single item."""
    # Brackets hold either examples of the thing before them or a list of their own
    sentence = re.sub(r'\(\s*', ' , ' if not re.search(r'\([^()]{0,200}(?:\bor\b|e\.?g|such as)', sentence, re.IGNORECASE) else ' or ', sentence)
    parts = _SEPARATOR.split(sentence.replace(')', ' , '))
    items, seps = parts[0::2], [sep.strip() for sep in parts[1::2]]

    # 'A, B or C' is one choice between three; 'A or B, C' is a choice plus a separate item.
    # So a comma joins its neighbours when the next separator that is not a comma does.
    joins, next_joins = [False] * len(seps), None
    for i in range(len(seps) - 1, -1, -1):
        if seps[i] == ',':
            joins[i] = bool(next_joins)
        else:
            joins[i] = bool(_ANY.search(seps[i]) or _EXAMPLES.search(seps[i]))
            next_joins = joins[i] and seps[i] != '/' and not _EXAMPLES.search(seps[i])
    # 'tools such as A, B, C' keeps going to the end of the list
    examples = False
    for i, sep in enumerate(seps):
        if sep != ',':
            examples = bool(_EXAMPLES.search(sep)) or (examples and joins[i])
        elif examples:
            joins[i] = True

    groups, current = [], [items[0]]
    for item, joined in zip(items[1:], joins):
        if joined:
            current.append(item)
        else:
            groups.append(current)
            current = [item]
    return groups + [current]


def _item_terms(item, proper):
    """Splits one item into dictionary skills and, if there is none, a phrase of up to four words."""
    content = _content(item)
    known = [t for t in content if t in ALL_SKILLS]
    if known:
        return [(t,) for t in known]
    strong = sorted(content, key=lambda t: -_word_weight(t))[:4]
    phrase = tuple(t for t in content if t in strong)
    if not phrase:
        return []
    best = max(map(_word_weight, phrase))
    if best < (0.3 if len(phrase) > 1 else 0.45) and not (proper and len(phrase) == 1 and best >= 0.2):
        return []
    return [phrase]


def _salience(terms, proper):
    if terms[0] in SOFT_SKILLS:
        return 0.3
    if terms[0] in _COMMON_TOOLS or terms[0] in _BROAD:
        return 0.7
    if terms[0] in TECH_SKILLS:
        return 1.2
    if terms[0] in BUSINESS_SKILLS:
        return 1.0
    informative = sum(map(_word_weight, terms)) / len(terms)
    if proper:
        return 0.35 + 0.65 * informative  # 'TikTok', 'ACLS': names of tools and credentials
    unknown = len(terms) == 1 and terms[0] not in _term_weights()
    return (0.05 + 0.65 * informative) * (0.5 if unknown else 1.0)


def _label_for(item, terms):
    if terms[0] in ALL_SKILLS:
        return display(terms[0])
    keep = [w for w in re.findall(r"[\w&+#'.-]+", item)]
    wanted = set(terms)
    hits = [i for i, w in enumerate(keep) if wanted & set(_content(w))]
    return display(' '.join(keep[hits[0]:hits[-1] + 1])).strip(' .-') if hits else display(' '.join(terms))


def extract_requirements(posting):
    """Returns the weightiest requirements in the posting, in the order they appear."""
    found = {}

    def add(section, requirement, salience):
        if requirement['kind'] == 'degree':
            key = ('degree', requirement['level'])  # a required bachelor's and a preferred master's are two requirements
        else:
            key = (requirement['kind'],) + tuple(sorted(requirement['options']))
        weight = round(SECTION_WEIGHTS[section] * salience, 3)
        if key in found:
            if not found[key]['options'] and requirement['options']:  # 'Bachelor's degree' first, its majors later
                found[key].update(label=requirement['label'], options=requirement['options'])
            if weight > found[key]['weight']:
                found[key].update(weight=weight, section=section)
            return
        found[key] = {**requirement, 'section': section, 'weight': weight, 'order': len(found)}

    for section, sentence in parse_posting(posting):
        if section != 'title':
            degree, sentence = _take_degree(sentence)
            if degree:
                add(section, degree, 1.0)
        text = canonicalise(sentence)
        if section == 'title':
            text = re.split(r'\s[-–—|]\s|[(,]', text)[0]
        proper_words = {stem(w.lower()) for w in _PROPER.findall(text)} if section != 'title' and not text.isupper() else set()
        groups = [[text]] if section == 'title' else _split_items(text)
        for group in groups:
            options = []
            for item in group:
                proper = bool(proper_words & set(_content(item)))
                options += [(terms, item, proper) for terms in _item_terms(item, proper)]
            if not options:
                continue
            if len(group) == 1 or len(options) == 1:
                choices = [[o] for o in options]
            else:
                choices = [options]
            for choice in choices:
                salience = max(_salience(terms, proper) for terms, _, proper in choice)
                labels = list(dict.fromkeys(_label_for(item, terms) for terms, item, _ in choice))
                add(section, {
                    'label': ' or '.join(labels[:4]) + (' …' if len(labels) > 4 else ''),
                    'kind': 'skill', 'options': tuple(dict.fromkeys(terms for terms, _, _ in choice)),
                    'category': category(choice[0][0][0]),
                }, salience)

    # A skill already asked for on its own does not need to count again inside an 'or' group, and vice versa
    top = sorted(found.values(), key=lambda r: (-r['weight'], r['order']))[:MAX_REQUIREMENTS]
    return sorted(top, key=lambda r: r['order'])


# ---------------------------------------------------------------------------
# Resume side
# ---------------------------------------------------------------------------

class Resume:
    """Looks up evidence in a resume (or any other text about the candidate)."""

    def __init__(self, text):
        self.lines = []
        self.stems = set()
        for raw in split_long_lines(text.replace('’', "'")):
            if raw:
                found = set()
                for w in words(canonicalise(raw)):
                    found.add(stem(w))
                    if w in ALL_SKILLS and '-' in w:  # 'patient-care' also answers a question about 'patient'
                        found.update(stem(p) for p in w.split('-'))
                self.lines.append((raw, found))
                self.stems |= found
        # Variants can straddle a line break ('machine\nlearning'), so look at the joined text too
        for (line, _), (following, _) in zip(self.lines, self.lines[1:]):
            self.stems.update(stem(w) for w in words(canonicalise(f'{line[-60:]} {following[:60]}')))
        self.degree = max((level for level, p in _DEGREES for line, _ in self.lines if p.search(line)), default=0)

    def _has(self, term):
        if term in self.stems:
            return 1.0
        if any(other in self.stems for other in _IMPLIED_BY.get(term, ())):
            return _IMPLIED_CREDIT
        # Typo tolerance for long skill names only, and never when the resume word is a real word
        if term in ALL_SKILLS and len(term) >= 6 and term.isalpha():
            known = _term_weights()
            for word in self.stems:
                if (word[0] == term[0] and abs(len(word) - len(term)) <= 1 and word not in known and word not in ALL_SKILLS
                        and SequenceMatcher(None, word, term).ratio() >= 0.8):
                    return 1.0
        return 0.0

    def coverage(self, terms):
        """Share of a phrase the resume covers, counting informative words more."""
        total = sum(map(_word_weight, terms))
        return sum(_word_weight(t) * self._has(t) for t in terms) / total if total else 0.0

    def credit(self, requirement):
        if requirement['kind'] == 'degree':
            if not self.degree:
                return 0.0
            level = 1.0 if self.degree >= requirement['level'] else 0.4
            field = max(map(self.coverage, requirement['options']), default=1.0)
            return round(level * (0.5 + 0.5 * field), 3)
        best = max(map(self.coverage, requirement['options']))
        return round(best, 3) if best >= MIN_CREDIT else 0.0

    def evidence(self, requirement):
        """The resume line that supports a requirement best; bullets beat a bare skills list."""
        if requirement['kind'] == 'degree':
            return next((line for level, p in _DEGREES for line, _ in self.lines if p.search(line)), '')
        best, best_score = '', 0.0
        for line, stems in self.lines:
            for terms in requirement['options']:
                accepted = [set(_IMPLIED_BY.get(t, ())) | {t} for t in terms]
                hit = sum(_word_weight(t) for t, ok in zip(terms, accepted) if ok & stems)
                hit *= 1.0 if len(line.split()) > 5 and line.count(',') < 4 else 0.9
                if hit > best_score:
                    best, best_score = line, hit
        return BULLET.sub('', best)[:200]


def score_requirements(requirements, resume):
    """Returns (score 0-100, requirements with credit, status and evidence filled in)."""
    total = sum(r['weight'] for r in requirements)
    if not total:
        return 0, []
    results = []
    for r in requirements:
        credit = resume.credit(r)
        results.append({
            'requirement': r['label'], 'category': r['category'], 'section': r['section'], 'weight': r['weight'], 'credit': credit,
            'status': 'met' if credit >= MET else 'partial' if credit >= PARTIAL or (credit and r['kind'] == 'degree') else 'missing',
            'evidence': resume.evidence(r) if credit else '',
        })
    covered = sum(r['weight'] * r['credit'] for r in results) / total
    # Even a well-tailored resume leaves some lines unanswered, so raw coverage reads harsher than it is.
    # The curve lifts the middle without changing the order of any two resumes or the 0 and 100 ends.
    return round(100 * covered ** CURVE), results
