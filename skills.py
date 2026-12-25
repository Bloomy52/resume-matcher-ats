# skills.py
# Copyright (c) 2026 Louie Bloomberg
# SPDX-License-Identifier: AGPL-3.0-only

"""Skill dictionary and text normalisation shared by the posting and resume side.

Both sides go through terms(), so 'CI/CD', 'continuous integration' and 'ci-cd'
all become the same term before anything is compared.
"""

import re

# Common English words that never describe a skill
STOPWORDS = frozenset("""
a about above after again against all also am an and any are aren't as at be because been before being below between both
but by can can't cannot could couldn't did didn't do does doesn't doing don't down during each either few for from further
had hadn't has hasn't have haven't having he he'd he'll he's her here here's hers herself him himself his how how's i i'd
i'll i'm i've if in include includes including into is isn't it its itself let's may me might more most mustn't my myself no
nor not of off on once only or other ought our ours ourselves out over own per same shall shan't she she'd she'll she's
should shouldn't so some such than that that's the their theirs them themselves then there there's these they they'd
they'll they're they've this those through to too under until up upon us very via was wasn't we we'd we'll we're we've were
weren't what what's when when's where where's which while who who's whom whose why why's will with within without won't
would wouldn't yet you you'd you'll you're you've your yours yourself yourselves
""".split())

# Calendar and academic-calendar words: 'Spring 2027 internship' is a date, not a skill
CALENDAR = frozenset("""
summer winter fall autumn january february march april june july august september october november december jan feb mar apr
jun jul aug sep sept oct nov dec semester semesters quarter quarters term terms session sessions academic year years yrs
month months week weeks day days hour hours daily weekly monthly yearly annual annually intern interns internship
internships co-op coop coops cooperative graduate graduates graduating graduation graduated expected class conferral conferred
""".split())

# Words job postings use around skills. They carry no information about the skill itself.
FILLER = frozenset("""
ability able across active actively additional advanced all-round apply applying appropriate area areas aspects assigned assist
background basic benefit best bring building candidate candidates clear clearly closely comfortable common company competent
concept concepts confident contribute current deep deliver demonstrated desire desired developing directly driven duties
eager effective effectively efficient efficiently else end enjoy ensure ensuring entry environment equivalent essential etc
every excellent exceptional excited exciting existing expected experience experienced expert expertise exposure express
familiar familiarity fast field fields first fluent focus following full fun fundamental general genuine give go going good
great grow growing growth hands hands-on have help helping high highly hold ideal ideally identify important including
independent independently industry inside intermediate internal interest interested issue issues job join junior keep key know
knowledge knowledgeable large latest learn learning least level levels like looking love make making manner mandatory many
master mastery maintain maintaining meet mid minimum multiple must necessary need needed needs new nice obtain offer one
ongoing open opportunity organization other others overall part participate particular passion passionate people perform
performing person place play please plus position possess practical practice practices preferable preferably preferred
prepare prerequisite prior pro proactive proficiency proficient provide provides providing proven provided pursuing put
quality quickly range real recent record related relevant require required requirement requirements requires responsibilities
responsibility responsible rest right role roles seasoned seeking senior serve set several similar simple skill skilled
skills small solid someone something specific standard standards staff strong studio substantial success successful
successfully superior support supporting take talented task tasks team teams thing things thorough tier time today together top
track training true two type types understand understanding use used useful user using utilize valid various
way ways well willing willingness word work worker working world write writing young good can-do attitude mindset motivated
self-starter dynamic minded based look out sit loves gets getting want wants ready like likely day-to-day advantage experts
you'll we're youre youll weve thrive capability capabilities capable think thinking approach approaches stay focused detail details overview
cv curriculum vitae resume application applications apply monday tuesday wednesday thursday friday saturday sunday shift shifts prof
easy easily hard sent max min single beneficial certainly brilliant engaged engaging attention inclusive explicitly valued valuing
vacancy vacancies hq whilst fear opinions improve improving shape shaping rely relies premier combination everything perfect
early late flexible salary wage per-hour position's daily-basis ready excite share shared friendly relaxed vibrant modern
""".split())

TECH_SKILLS = frozenset("""
python javascript typescript java cpp csharp ruby php swift kotlin rust go scala perl matlab r c sql nosql html css sass bash
powershell react angular vue nextjs node express django flask fastapi spring rails laravel jquery tailwind bootstrap redux
storybook wordpress shopify mysql postgresql sqlite mongodb redis dynamodb oracle snowflake bigquery database git github gitlab
docker kubernetes terraform ansible aws gcp azure jenkins circleci cicd devops linux unix windows macos raspberry arduino embedded
rest graphql api microservices serverless soap kafka rabbitmq spark hadoop airflow dbt etl tensorflow pytorch keras numpy pandas
scipy scikit-learn matplotlib seaborn opencv machine-learning deep-learning computer-vision data-science data-analysis
data-modeling statistics nlp excel powerbi tableau looker dax spss sas stata powerpoint microsoft-office google-workspace
sharepoint jira confluence trello dotnet unity selenium cypress jest pytest junit mocha playwright unit-testing web-development
software-engineering cloud-computing networking tcpip dns dhcp vpn firewall active-directory siem splunk sentinel wireshark
cybersecurity servicenow autocad civil3d revit solidworks fusion-360 ansys fea cad cam cnc 3d-printing gdt hec-ras gis arcgis figma
photoshop illustrator indesign canva after-effects premiere adobe-creative-suite sketch ui-ux accessibility typography sap
erp netsuite quickbooks workday salesforce hubspot crm mailchimp google-analytics seo sem google-ads pcr elisa lims glp gmp
abtesting cell-culture registered-nurse gel-electrophoresis mass-spectrometry epic ehr iv-therapy hl7 hmis plc labview simulink vhdl verilog
""".split())

SOFT_SKILLS = frozenset("""
communication teamwork leadership problem-solving critical-thinking adaptability time-management creativity collaboration
mentoring organized analytical interpersonal presentation negotiation conflict-resolution self-motivated initiative flexibility
attention-to-detail multitasking work-ethic
""".split())

BUSINESS_SKILLS = frozenset("""
marketing sales finance accounting operations strategy management product-management project-management agile scrum kanban lean
six-sigma customer-service recruiting onboarding human-resources payroll business-analysis marketing-strategy product-launch
market-research qa testing gaap budgeting forecasting auditing financial-modeling variance-analysis general-ledger
accounts-payable accounts-receivable financial-statements supply-chain procurement logistics inventory-management
purchase-orders data-entry copywriting content-marketing social-media email-marketing brand-management case-management
crisis-intervention lesson-planning classroom-management patient-care wound-care
""".split())

ALL_SKILLS = TECH_SKILLS | SOFT_SKILLS | BUSINESS_SKILLS

DISPLAY_NAMES = {
    "cpp": "c++", "csharp": "c#", "dotnet": ".net", "cicd": "ci/cd", "tcpip": "tcp/ip", "ui-ux": "ui/ux",
    "powerbi": "power bi", "gdt": "gd&t", "abtesting": "a/b testing", "organized": "organization",
}

# Spelling variants -> dictionary keyword. Longer phrases are tried first.
_VARIANTS = {
    "javascript": "js|ecmascript", "typescript": "ts", "kubernetes": "k8s", "postgresql": "postgres|postgre sql|psql",
    "go": "golang", "node": "nodejs|node js", "react": "reactjs|react js", "vue": "vuejs|vue js", "angular": "angularjs|angular js",
    "nextjs": "next js", "express": "expressjs|express js", "mongodb": "mongo|mongo db", "scikit-learn": "scikit|sklearn|scikit learn",
    "rest": "restful|rest apis?|restful apis?|rest api", "api": "apis", "rails": "ruby on rails", "raspberry": "raspberry pi",
    "cicd": "ci cd|continuous integration|continuous delivery|continuous deployment|github actions", "gcp": "google cloud|google cloud platform",
    "aws": "amazon web services", "sql": "t sql|tsql|pl sql", "machine-learning": "machine learning|ml",
    "deep-learning": "deep learning", "computer-vision": "computer vision", "data-science": "data science",
    "data-analysis": "data analysis|data analytics|analy[sz](?:e|es|ed|ing) data", "data-modeling": "data model(?:s|ing|ling)?|dimensional model(?:s|ing)?",
    "nlp": "natural language processing", "powerbi": "power bi", "web-development": "web development",
    "software-engineering": "software engineering", "cloud-computing": "cloud computing", "unit-testing": "unit tests?|unit testing",
    "abtesting": "a b test(?:s|ing)?", "ui-ux": "ui ux|ux ui|ux design|ui design|user experience",
    "accessibility": "wcag|a11y", "microsoft-office": "microsoft office|ms office|office suite|office 365|microsoft 365|o365|m365",
    "google-workspace": "google workspace|g suite|google docs|google sheets", "powerpoint": "power point|ppt",
    "excel": "ms excel|microsoft excel|pivot tables?|pivottables?|vlookups?|spreadsheets?",
    "active-directory": "active directory|entra id", "sentinel": "microsoft sentinel|azure sentinel", "networking": "computer networking|networks",
    "firewall": "firewalls", "cybersecurity": "cyber security|information security|infosec", "autocad": "auto cad",
    "civil3d": "civil 3d|autocad civil 3d", "fusion-360": "fusion 360", "3d-printing": "3d print(?:ing|ed|er|ers)?|additive manufacturing",
    "gdt": "gd&t|gd & t|geometric dimensioning and tolerancing", "fea": "finite element analysis", "hec-ras": "hec ras",
    "after-effects": "after effects", "adobe-creative-suite": "adobe creative (?:suite|cloud)|creative (?:suite|cloud)|adobe suite",
    "google-analytics": "google analytics|ga4", "seo": "search engine optimi[sz]ation", "google-ads": "google ads|google adwords|paid ads|ppc",
    "cell-culture": "cell cultures?|tissue culture", "gel-electrophoresis": "gel electrophoresis",
    "mass-spectrometry": "mass spectrometry|mass spec", "ehr": "emr|electronic (?:health|medical) records?", "iv-therapy": "iv therapy|intravenous therapy",
    "problem-solving": "problem solving|solve problems|solving problems|problem solver", "critical-thinking": "critical thinking|critical thinker",
    "registered-nurse": "rn", "time-management": "time management|manage (?:your )?time", "attention-to-detail": "attention to detail|detail oriented|attentive to detail",
    "self-motivated": "self motivated", "conflict-resolution": "conflict resolution", "work-ethic": "work ethic",
    "communication": "communicat(?:e|es|ed|or|ing|ive)|verbal and written|written and verbal", "teamwork": "team player|team work|work(?:s|ed|ing)? (?:well )?(?:in|on|with|as) an? (?:\\w+ )?team",
    "collaboration": "collaborat(?:e|es|ed|ing|ive)", "leadership": "led|leading|lead teams?|led teams?", "organized": "organi[sz]ation(?:al)? skills|organi[sz]ation and communication|highly organi[sz]ed",
    "presentation": "presentations?|present(?:s|ed|ing)? (?:\\w+ )?(?:findings|results|insights|concepts|numbers)", "mentoring": "mentor(?:s|ed)?",
    "multitasking": "multi task(?:ing)?|multitask", "adaptability": "adaptable|adapt(?:s|ed)? to",
    "product-management": "product management", "project-management": "project management|manag(?:e|ed|ing) projects?",
    "six-sigma": "six sigma", "customer-service": "customer service|client service|customer support|helped customers|served customers",
    "recruiting": "recruitment|recruiter|recruit|talent acquisition", "human-resources": "human resources?|(?<![\\d/])(?<!\\d\\s)hr",
    "business-analysis": "business analysis", "market-research": "market research|market analysis", "qa": "quality assurance",
    "auditing": "audits?|audited", "budgeting": "budgets?|budgeted", "forecasting": "forecasts?|forecasted",
    "financial-modeling": "financial model(?:s|ing|ling)?|(?:three )?statement (?:financial )?models?", "variance-analysis": "variance (?:analysis|reports?|reporting)",
    "general-ledger": "general ledger|gl", "accounts-payable": "accounts payable|a p", "accounts-receivable": "accounts receivable|a r",
    "financial-statements": "financial statements?", "supply-chain": "supply chain", "inventory-management": "inventory (?:management|control|levels)|manag(?:e|ed|ing) inventory|monitored inventory",
    "purchase-orders": "purchase orders?", "data-entry": "data entry", "copywriting": "copy writing", "social-media": "social media",
    "email-marketing": "email (?:marketing|campaigns?)", "case-management": "case manage(?:ment|r)", "crisis-intervention": "crisis intervention|de escalation|deescalation",
    "lesson-planning": "lesson plan(?:s|ning)?|plan(?:ned|ning)? (?:\\w+ ){0,3}lessons", "classroom-management": "classroom management",
    "patient-care": "patient care|care for patients|direct care", "wound-care": "wound care", "statistics": "statistical(?: analysis)?",
    "testing": "test cases?|test plans?|tested|tests", "marketing-strategy": "marketing strategy", "product-launch": "product launch(?:es)?",
    "embedded": "embedded systems", "tcpip": "tcp ip", "scrum": "scrum master|sprints?|sprint planning", "devops": "dev ops", "database": "databases",
}

def _alternatives(pattern):
    return re.split(r'\|(?![^(]*\))', pattern)


for _skill in ALL_SKILLS:
    if '-' in _skill:  # 'gel-electrophoresis' is also found as 'gel electrophoresis'
        _VARIANTS[_skill] = f"{_VARIANTS.get(_skill, '')}|{_skill.replace('-', ' ')}".strip('|')
_ORDERED = sorted({(alt, canon) for canon, alts in _VARIANTS.items() for alt in _alternatives(alts)},
                  key=lambda x: (-len(x[0]), x[0]))
_CANONICAL = [canon for _, canon in _ORDERED]
_VARIANT_PATTERN = re.compile(
    r'(?<![\w&+#])(?:' + '|'.join('(' + alt.replace(' ', r'[\s/-]+') + ')' for alt, _ in _ORDERED) + r')(?![\w+#])', re.IGNORECASE)

# Skills that are also everyday words. They only count when written like a skill.
_AMBIGUOUS = re.compile(r'\b(go|rest|express|swift|rust|react|node|excel|rails|soap|spark|lean|epic|sketch|unity|sentinel|oracle|looker|premiere|sales|r)\b', re.IGNORECASE)
_LOWERCASE_OK = frozenset(('react', 'node', 'excel', 'rails', 'rust', 'swift', 'sales', 'oracle'))
_SKILL_NOUN = re.compile(r'\s*(?:developers?|engineers?|programm\w+|apis?|native|components?|frameworks?|apps?|services?|skills|spreadsheets?|reports?|models?|formulas|boot|sql|studio|ehr|emr|manufacturing|six|principles|associate|team|experience)\b', re.IGNORECASE)


def _keep_ambiguous(match):
    word, text = match.group(1), match.string
    before, after = text[:match.start()].rstrip(' '), text[match.end():].lstrip(' ')
    starts = not before or before[-1] in ',/(|:;\n•-–&'
    ends = not after or after[0] in ',/)|;\n.&' or re.match(r'(?:and|or)\b', after)
    lower = word.lower()
    if lower == 'r' and re.match(r'\s*&\s*D\b', text[match.end():]):
        return ' '
    in_list = starts and ends
    after_connector = bool(re.search(r'\b(?:in|with|using|and|or|know|knows|of|advanced|intermediate|microsoft|ms)$', before, re.IGNORECASE))
    sentence_start = not before or before[-1] in '.!?\n•-–'
    if (in_list or _SKILL_NOUN.match(text[match.end():])
            or (word[0].isupper() and not sentence_start)
            or (lower in _LOWERCASE_OK and lower != 'react' and after_connector)
            or (lower == 'react' and after_connector and not re.match(r'to\b', after))
            or (word.isupper() and len(word) > 1)):
        return lower
    return ' '


def strip_graduation_dates(text):
    """Strips graduation date patterns, class of years, and standard date formats."""
    if not text:
        return ""
    
    # Patterns to match graduation/expected graduation dates and years
    patterns = [
        # Expected graduation / Graduation Date: May 2025 / Spring 2024
        r'\b(?:expected\s+)?graduat(?:e|ing|ion|ed|es)\s*(?:date)?\s*(?:in|of|by|:|-)?\s*(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|spring|summer|fall|winter|autumn)[a-z]*\s*)?(?:(?:19|20)?\d{2})\b',
        # Class of 2024 / 24
        r'\bclass\s+of\s+(?:19|20)?\d{2}\b',
        # Date patterns like 05/2024, 12-2025
        r'\b\d{1,2}[-/]\d{2,4}\b'
    ]
    
    cleaned = text
    for pattern in patterns:
        cleaned = re.sub(pattern, ' ', cleaned, flags=re.IGNORECASE)
    return cleaned


def has_spring_framework(text):
    """
    Returns True if the text contains the word 'spring' in a context that is NOT
    seasonal or academic (e.g., not 'Spring 2024', 'Spring semester', 'Spring internship').
    """
    if not text:
        return False
    # Find all occurrences of word 'spring'
    matches = list(re.finditer(r'\bspring\b', text, re.IGNORECASE))
    if not matches:
        return False
        
    seasonal_patterns = [
        # Season + Year: spring 2024, spring '24, spring 24, spring of 2024, spring of 24
        r'\bspring\s*(?:of\s*)?(?:19|20)?\d{2}\b',
        # Season + academic term: spring semester, spring term, spring quarter, spring break, spring cohort, spring intake
        r'\bspring\s*(?:semester|term|quarter|session|break|vacation|cohort|intake|admission|placement|co-op|coop)\b',
        # Academic term + Season: semester spring, term spring, quarter spring, class of spring
        r'\b(?:semester|term|quarter|session|break|vacation|cohort|intake|admission|placement|class|co-op|coop)\s+(?:of\s+)?spring\b',
        # Academic/Season ranges: fall/spring, spring/summer, spring-summer, etc.
        r'\b(?:semester|term|quarter|session|break|vacation|cohort|intake|admission|placement|class|co-op|coop)\s+[-/]\s*spring\b',
        r'\bspring\s*[-/]\s*(?:summer|fall|winter|autumn)\b',
        r'\b(?:summer|fall|winter|autumn)\s*[-/]\s*spring\b',
        # Graduation context: graduation in spring, graduate in spring, graduating in spring
        r'\bgraduat(?:e|ing|ion|es)\s+(?:in\s+)?(?:the\s+)?spring\b',
        r'\bspring\s+graduat(?:e|ing|ion|es)\b',
        # Internship/Hiring cycle context: spring intern, spring internship, spring co-op
        r'\bspring\s+(?:intern|internship|co-op|coop|placement|recruit|recruiting|hiring|cycle|opportunity|opportunities)\b',
        r'\b(?:intern|internship|co-op|coop|placement|recruit|recruiting|hiring|cycle|opportunity|opportunities)\s+(?:for\s+)?(?:the\s+)?spring\b',
        # Start/Begin context: start in spring, begin in spring, starting spring 2024
        r'\b(?:begin|begins|beginning|start|starts|starting)\s+(?:in\s+)?(?:the\s+)?spring\b',
        r'\b(?:begin|begins|beginning|start|starts|starting)\s+spring\s+(?:19|20)?\d{2}\b'
    ]
    
    # Check if at least one occurrence is NOT seasonal/academic.
    for m in matches:
        start, end = m.start(), m.end()
        # Extract a window around this match (60 chars before and after)
        window_start = max(0, start - 60)
        window_end = min(len(text), end + 60)
        window = text[window_start:window_end].lower()
        
        # Center of the window relative to window_start
        center_idx = start - window_start
        
        is_seasonal = False
        for pattern in seasonal_patterns:
            for pm in re.finditer(pattern, window):
                # If the pattern match covers our target 'spring' (index center_idx to center_idx + 6)
                if pm.start() <= center_idx and pm.end() >= (center_idx + 6):
                    is_seasonal = True
                    break
            if is_seasonal:
                break
                
        if not is_seasonal:
            # We found an occurrence of 'spring' that is NOT seasonal/academic
            return True
            
    return False


_C_CONTEXT = r'(?:programming|language|developers?|engineers?|code|coding)\b'

def has_c_language(text):
    """
    True if the standalone language 'C' appears (tokenize drops 1-letter words).
    Uppercase 'C' counts unless it is a label like 'Plan C'. Lowercase 'c' is ambiguous
    ('c)' list markers) so it only counts in context: 'c developer', 'c/c++', 'c and c++'.
    """
    for m in re.finditer(r'(?<![\w+#./-])C(?![\w+#-]|\.\w)', text):
        before = text[max(0, m.start() - 12):m.start()].lower()
        if not re.search(r'(?:vitamin|plan|class|grade|option|type|hepatitis)\s*$', before):
            return True
    lowered = text.lower()
    return bool(re.search(r'(?<![\w+#./-])c\s+' + _C_CONTEXT, lowered)
                or re.search(r'(?<![\w+#./-])c\s*(?:/|,|and|&)\s*c\+\+', lowered)
                or re.search(r'c\+\+\s*(?:/|,|and|&)\s*c(?![\w+#-])', lowered))


def canonicalise(text):
    """Rewrites every known skill variant to its dictionary keyword; everything else keeps its case."""
    if not text:
        return ''
    has_c, has_spring = has_c_language(text), has_spring_framework(text)
    text = strip_graduation_dates(text.replace('’', "'"))
    text = re.sub(r'(?i)c\+\+', 'cpp', text)
    text = re.sub(r'(?i)\bc#', 'csharp', text)
    text = re.sub(r'(?i)(?<!\w)(?:asp)?\.\s?net\b', 'dotnet', text)
    text = re.sub(r'(?i)\b([a-z]+)\.js\b', r'\1 js', text)
    text = _AMBIGUOUS.sub(_keep_ambiguous, text)
    text = re.sub(r"(?<![\w+#])[Cc](?![\w+#'])", 'c' if has_c else ' ', text)
    if not has_spring:
        text = re.sub(r'(?i)\bspring\b', ' ', text)
    return _VARIANT_PATTERN.sub(lambda m: _CANONICAL[m.lastindex - 1], text)


_IRREGULAR = {
    'built': 'build', 'taught': 'teach', 'wrote': 'write', 'written': 'write', 'ran': 'run', 'sold': 'sell', 'grew': 'grow',
    'analysis': 'analyz', 'analyses': 'analyz', 'analytics': 'analyz', 'analyst': 'analyz', 'analysts': 'analyz', 'analytical': 'analyz',
    'accountant': 'account', 'accountants': 'account', 'accountancy': 'account', 'math': 'mathematics', 'maths': 'mathematics',
    'economic': 'economics', 'logistic': 'logistics', 'children': 'child', 'youths': 'youth', 'vessels': 'vessel', 'optimisation': 'optimiz',
    'licensed': 'licens', 'license': 'licens', 'licensure': 'licens', 'certificate': 'certif', 'certificates': 'certif',
    'certification': 'certif', 'certifications': 'certif', 'certified': 'certif', 'teacher': 'teach', 'teachers': 'teach',
    'shipment': 'ship', 'shipments': 'ship', 'maintenance': 'maintenance', 'photo': 'photograph', 'photos': 'photograph',
}
_SUFFIXES = (('isations', 'iz'), ('izations', 'iz'), ('isation', 'iz'), ('ization', 'iz'), ('ising', 'iz'), ('ised', 'iz'), ('ise', 'iz'),
             ('ations', ''), ('ation', ''), ('ments', ''), ('ment', ''), ('ities', 'iti'), ('ity', 'iti'), ('ies', 'y'), ('ied', 'y'),
             ('ings', ''), ('ing', ''), ('ions', ''), ('ion', ''), ('ers', ''), ('ors', ''), ('er', ''), ('or', ''), ('ies', 'y'),
             ('ed', ''), ('es', ''), ('ly', ''), ('s', ''), ('e', ''))


def stem(word):
    """Small suffix stripper: 'designing', 'designed', 'designer' and 'designs' share one stem."""
    if word in ALL_SKILLS:
        return word
    if word[:-1] in ALL_SKILLS and word[-1] == 's':
        return word[:-1]
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    # Repeat, because endings stack up: 'administered' -> 'administer' -> 'administ', the same as 'administer'
    for _ in range(3):
        if len(word) <= 3 or word.endswith('ss'):
            break
        for suffix, replacement in _SUFFIXES:
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                shorter = word[:-len(suffix)] + replacement
                if shorter in ALL_SKILLS:  # 'restore' is not REST and 'reaction' is not React
                    return word
                word = shorter
                break
        else:
            break
        if len(word) > 4 and word[-1] == word[-2] and word[-1] not in 'sl':
            word = word[:-1]
    return word


def words(canonical_text):
    """Lowercase words of canonicalised text; hyphenated words stay whole only if they are known skills."""
    for word in re.findall(r"[a-z0-9]+(?:[-&'][a-z0-9]+)*", canonical_text.lower()):
        word = word.removesuffix("'s")
        if '-' in word and word not in ALL_SKILLS:
            yield from word.split('-')
        else:
            yield word


def category(skill):
    if skill in SOFT_SKILLS:
        return 'Soft Skills'
    if skill in TECH_SKILLS:
        return 'Technical'
    return 'Business / Management' if skill in BUSINESS_SKILLS else 'Other'


def display(text):
    """Readable form of a canonicalised phrase, e.g. 'cicd' -> 'ci/cd'."""
    return ' '.join(DISPLAY_NAMES.get(w, w.replace('-', ' ') if w in ALL_SKILLS and w not in _KEEP_HYPHEN else w) for w in text.split())


_KEEP_HYPHEN = frozenset(('problem-solving', 'self-motivated', 'scikit-learn', 'hec-ras', 'after-effects'))
