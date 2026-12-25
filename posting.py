# posting.py
# Copyright (c) 2026 Louie Bloomberg
# SPDX-License-Identifier: AGPL-3.0-only

"""Turns a pasted job posting into the lines that describe the job.

Benefits, company blurbs and legal text are dropped, and every remaining line is
labelled 'title', 'required', 'duties', 'preferred' or 'intro' so the scorer can weigh it.
"""

import re

from skills import TECH_SKILLS, canonicalise, words

BULLET = re.compile(r'^\s*(?:[-*•●▪◦·–—‣⁃☞⌲→✓✔➢○■]|\(?\d{1,2}[.)])\s+')

# A heading is a short line made of one of these phrases. Order matters: the first match wins.
_HEADINGS = [
    ('preferred', r"preferred(?: \w+){0,2}|(?:nice|good|great)[ -]to[ -]haves?|bonus(?: points| skills| qualifications)?"
                  r"|desired(?: \w+){0,2}|desirable(?: \w+)?|pluses|extra points|(?:it's |it is )?a plus(?: if)?"
                  r"|you will get extra points.*|additional qualifications"),
    ('skip', r"(?:job |employee |our |company |the )?(?:benefits|perks)(?: (?:and|&) \w+)*|what(?:'s| is) in it for you|what you(?:'ll| will)? get"
             r"|(?:what )?we(?:'re| are)? offer(?:ing)?(?: you)?|our offer|we can offer(?: you)?|total rewards|compensation(?: .{0,20})?|salary(?: .{0,30})?|pay(?: range| rate)?"
             r"|(?:a (?:little|bit) )?about (?:us|our \w+|the (?:company|team|organization|department))|who we are|what (?:do )?we do"
             r"|(?:the |our )?(?:company|organi[sz]ation)(?: (?:description|overview|profile|culture))?|company (?:size|type)"
             r"|our (?:story|mission|values|culture|commitment)|why (?:join|work|you'll love).*|culture"
             r"|(?:eeo|equal (?:employment )?opportunity)(?: .{0,30})?|diversity.{0,40}|disclaimers?|legal"
             r"|how to apply|application(?: \w+)?|to apply|get in touch|contact(?: \w+)?|further information|hiring process|interview process"
             r"|physical (?:demands|requirements)(?: .{0,30})?|work(?:ing)? (?:environment|conditions|hours|schedule)|schedule|hours|location(?: options)?"
             r"|(?:job|employment) type|industry|date posted|experience level|visa sponsor|accommodations?|job id|travel"),
    ('required', r"(?:\w+ ){0,2}(?:requirements|qualifications)(?: (?:and|&) \w+)*|required(?: \w+){0,3}|must[ -]haves?|(?:who|what) you(?: are|'re| have| need| bring|'ll (?:need|bring)| will (?:need|bring))(?: .{0,20})?"
                 r"|who are you|about you|you|you have|you bring|(?:your|relevant|candidate|required) (?:profile|background)|(?:the )?ideal candidate|what we(?:'re| are)? (?:look for|looking for|ask for|need)"
                 r"|(?:who )?we(?:'re| are) looking for|who we(?:'re| are) looking for|(?:\w+ )?skills(?:(?: (?:and|&)|,) \w+)*|(?:education|experience)(?: (?:and|&|/|or) \w+)*"
                 r"|technologies|the stack|tech(?:nical)? stack|competenc(?:ies|es)|knowledge,? skills.{0,30}|minimum \w+(?: \w+)?"),
    ('duties', r"(?:\w+ ){0,2}(?:responsibilities|duties|functions|tasks)(?: (?:and|&) \w+)*|what you(?:'ll| will)(?: be)? (?:do|doing|work on)|the (?:role|job|position|opportunity)"
               r"|your (?:role|mission|impact|day)|about the (?:role|job|position)|(?:job|position|role) (?:description|summary|overview|content|purpose)|description|overview|summary|day[ -]to[ -]day|a day in the life|in this role.{0,20}"),
]
_HEADINGS = [(kind, re.compile(r'(?:' + pattern + r')', re.IGNORECASE)) for kind, pattern in _HEADINGS]
# Headings that are safe to split on when a posting was pasted as one long paragraph
_INLINE_HEADING = re.compile(
    r'(?<=[.!?)\w])\s+(?=(?:(?:Minimum |Basic |Preferred |Required |Key )?(?:Requirements|Qualifications|Responsibilities|Skills|Duties)'
    r'|Nice[ -]to[ -]have|Benefits|Perks|About (?:the role|us|you)|What (?:you|we)[^.:]{0,25}|Bonus(?: points)?)\s*:)')

_BOILERPLATE = re.compile(
    r"equal[ -](?:employment )?opportunit|discriminat|regardless of|without regard to|protected (?:veteran|class|status)|veteran status"
    r"|reasonable accommodation|need an accommodation|background check|drug (?:test|screen)|e-verify|authorized to work|visa sponsor|sponsor visas"
    r"|401\s?\(?k|\b(?:dental|pto|paid time off|parental leave|tuition (?:reimbursement|assistance)|health insurance|stock options?|life insurance|gym|vacation days|sick leave)\b"
    r"|(?:competitive|base|generous) (?:salary|salaries|pay|compensation|benefits)|salary range|we offer\b|above and beyond"
    r"|(?:lift|carry|sit|stand)\b.{0,40}(?:pounds|lbs|periods)|driver'?s licen[sc]e|please (?:apply|submit|send|include|contact|visit|attach|see|note)\b|^to apply\b|(?:application|file) must (?:include|contain)"
    r"|(?:recruiting|recruitment|hiring|interview) (?:team|process|agenc)|click|https?://|value diversity|inclusive (?:culture|workplace|environment)|all qualified applicants|cover letter|likes: \d|date posted|^\W*(?:full|part)[ -]time\W*$",
    re.IGNORECASE)
_COMPANY = re.compile(
    r"^(?:we(?:'re|'ve| are| have| love| believe| value| know| want| work| encourage| strive| commit)?|our (?:company|mission|values?|culture|team|customers|people|clients|core|staff|employees|vision|center)|founded|headquartered"
    r"|join (?:us|our|a)|come (?:join|and)|at [A-Z<][\w>&. ]{0,40}(?:,| we)|as a (?:rapidly|fast)|with (?:more than|over) \d|[A-Z<][\w>&.' ]{1,50} (?:is|was) (?:an? |the |one of |founded|going|headquartered))\b",
    re.IGNORECASE)
_SEEKING = re.compile(r"\b(?:looking for|seeking|hiring|expect you|we need|we want|need someone|requires?|required|must|we (?:use|value|expect|prefer|seek))\b", re.IGNORECASE)
_PREFERRED = re.compile(r"\b(?:preferred|preferably|nice[ -]to[ -]have|a (?:big |good |strong |huge )?(?:plus|bonus)|desired|desirable|ideally|advantage(?:ous)?|not required|good addition)\b", re.IGNORECASE)
_REQUIRED = re.compile(r"\b(?:required|must(?: have| know| hold| be)?|mandatory|essential|minimum of|you should have|prerequisites?)\b", re.IGNORECASE)
_NOT_A_TITLE = re.compile(r"[.!?]$|^(?:we|are|do|would|join|our|about)\b", re.IGNORECASE)

_ABBREVIATIONS = re.compile(r'\b(e\.\s?g|i\.\s?e|etc|sr|jr|vs|approx|incl|B\.?\s?S|B\.?\s?A|M\.?\s?S|Ph\.?\s?D)\.', re.IGNORECASE)


MAX_LINE = 600


def split_long_lines(text):
    """Yields tidy lines, cutting anything longer than MAX_LINE so no pattern sees unbounded input."""
    for raw in text.replace('\r', '\n').split('\n'):
        line = ' '.join(raw.split())
        while len(line) > MAX_LINE:
            cut = line.rfind(' ', 0, MAX_LINE)
            cut = cut if cut > 0 else MAX_LINE
            yield line[:cut]
            line = line[cut:].lstrip()
        yield line


def _heading(text):
    text = text.strip(' :.-–—#*_?').replace('’', "'")
    if not text or len(text.split()) > 7:
        return None
    for kind, pattern in _HEADINGS:
        if pattern.fullmatch(text):
            return kind
    return None


def _sentences(line):
    line = _ABBREVIATIONS.sub(lambda m: m.group(1).replace('.', ''), line)
    return [s.strip() for s in re.split(r'(?<=[\w)%+#])\s?[.!?](?:\s+|$)', line) if s.strip()]


def _describes_the_job(sentence):
    """'We ship React apps' is about the job, 'We love our community' is not."""
    return bool(_SEEKING.search(sentence)) or any(w in TECH_SKILLS for w in words(canonicalise(sentence)))


def _label(section, sentence):
    if _PREFERRED.search(sentence):
        return 'preferred'
    if section in ('intro', 'duties') and _REQUIRED.search(sentence):
        return 'required'
    return section


def _parse(text, keep_skipped):
    lines, section, title_seen = [], 'intro', False
    tidy = '\n'.join(' '.join(line.split()) for line in text.replace('’', "'").replace('\r', '\n').split('\n'))
    for raw in split_long_lines(_INLINE_HEADING.sub('\n', tidy)):
        bulleted = bool(BULLET.match(raw))
        line = re.sub(r'<[A-Z_]+>', ' ', BULLET.sub('', raw))  # anonymised datasets use <ORGANIZATION>
        line = ' '.join(line.split()).strip('*_# ')
        if not re.search(r'[A-Za-z]', line):
            continue

        kind = None if bulleted and not line.endswith(':') else _heading(line)
        if kind:
            section = kind
            continue
        lead, colon, rest = line.partition(':')
        if colon and rest.strip():
            kind = _heading(lead)
            if kind:
                section, line = kind, rest.strip()
        if not title_seen:
            title_seen = True
            if not kind and not bulleted and len(line.split()) <= 12 and not _NOT_A_TITLE.search(line):
                lines.append(('title', line))
                continue
        if section == 'skip' and not keep_skipped:
            continue
        for sentence in _sentences(line):
            if _BOILERPLATE.search(sentence) or (_COMPANY.search(sentence) and not _describes_the_job(sentence)):
                continue
            lines.append((_label('duties' if section == 'skip' else section, sentence), sentence))
    if not any(section in ('duties', 'required') for section, _ in lines):
        # No headings at all: the opening paragraphs are the job description
        lines = [('duties' if section == 'intro' else section, sentence) for section, sentence in lines]
    return lines


def parse_posting(text):
    """Returns [(section, sentence), ...] with boilerplate removed."""
    lines = _parse(text or '', keep_skipped=False)
    if sum(1 for section, _ in lines if section != 'title') < 2:
        # Unusual layout: better to score a little noise than to score nothing
        lines = _parse(text or '', keep_skipped=True) or [('duties', ' '.join((text or '').split()))]
    return lines
