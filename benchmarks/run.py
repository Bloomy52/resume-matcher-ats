# benchmarks/run.py
# Copyright (c) 2026 Louie Bloomberg
# SPDX-License-Identifier: AGPL-3.0-only

"""Scores the benchmark resumes and checks that the numbers are sane and stable.

    python benchmarks/run.py                 # accuracy + consistency tables
    python benchmarks/run.py --check         # exit 1 if a quality gate fails
    python benchmarks/run.py --write         # refresh expected_scores.json
    python benchmarks/run.py --skillspan DIR # also score real postings

Cases live in benchmarks/cases/<split>-<field>/. "tune" cases were used while
building the engine, "holdout" cases were written first and kept out of tuning.
"""

import argparse
import contextlib
import io
import json
import os
import random
import re
import sys
import textwrap
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import analyzer  # noqa: E402

EXPECTED = HERE / 'expected_scores.json'

BOILERPLATE = (
    "\n\nWhat we offer: medical, dental and vision insurance, 401(k) with company match, paid parental leave, "
    "tuition reimbursement and generous PTO.\n"
    "We are an equal opportunity employer. All qualified applicants will receive consideration for employment "
    "without regard to race, color, religion, sex, sexual orientation, gender identity, national origin, "
    "disability or veteran status.\n"
    "If you need an accommodation during the application process, please contact our recruiting team.\n"
)
HOBBIES = "\nINTERESTS\nHiking, chess, baking sourdough and restoring vintage bicycles\n"


def score(resume, posting):
    with contextlib.redirect_stdout(io.StringIO()):
        return analyzer.get_ats_analysis(resume, posting)['match_score']


def load_cases():
    cases = {}
    for folder in sorted((HERE / 'cases').iterdir()):
        read = lambda name: (folder / f'{name}.txt').read_text(encoding='utf-8')
        cases[folder.name] = (read('posting'), read('resume_strong'), read('resume_partial'))
    return cases


def load_skillspan(path):
    """Real postings from github.com/kris927b/SkillSpan (MIT), paired with synthetic resumes."""
    postings = {}
    with open(Path(path) / 'data' / 'json' / 'test.json', encoding='utf-8') as f:
        for line in f:
            row = json.loads(line)
            postings.setdefault(f"{row['source']}-{row['idx']}", []).append(' '.join(row['tokens']))
    cases = {}
    for folder in sorted((HERE / 'skillspan').iterdir()):
        read = lambda name: (folder / f'{name}.txt').read_text(encoding='utf-8')
        cases[folder.name] = ('\n'.join(postings[folder.name]), read('resume_strong'), read('resume_partial'))
    return cases


def mean(values):
    values = list(values)
    return round(sum(values) / len(values), 1) if values else 0.0


def accuracy(title, cases):
    """Every resume against every posting: strong > partial > wrong field is the whole point."""
    rows = {}
    for name, (posting, strong, partial) in cases.items():
        wrong = [score(other[1], posting) for key, other in cases.items() if key != name]
        rows[name] = {'strong': score(strong, posting), 'partial': score(partial, posting),
                      'wrong_avg': mean(wrong), 'wrong_max': max(wrong)}
    print(f"\n{title}\n{'case':22}{'strong':>8}{'partial':>9}{'wrong avg':>11}{'wrong max':>11}")
    for name, r in rows.items():
        print(f"{name:22}{r['strong']:>8}{r['partial']:>9}{r['wrong_avg']:>11}{r['wrong_max']:>11}")
    print(f"{'average':22}" + ''.join(
        f"{mean(r[k] for r in rows.values()):>{w}}" for k, w in
        (('strong', 8), ('partial', 9), ('wrong_avg', 11), ('wrong_max', 11))))
    ordered = sum(r['strong'] > r['partial'] and r['strong'] > r['wrong_max'] for r in rows.values())
    print(f"strong resume ranked first: {ordered}/{len(rows)}")
    return rows


def letter_score(letter, posting):
    return analyzer.analyze_cover_letter(letter, posting)['cl_score']


def cover_letters(cases):
    """A letter written for the job should beat a vague one, and both should beat one that fits any job."""
    read = lambda path: path.read_text(encoding='utf-8')
    generic, template = (read(HERE / 'letters' / f'{name}.txt') for name in ('generic', 'template'))
    letters = {f.parent.name: (read(f), read(f.with_name('letter_weak.txt'))) for f in sorted(HERE.glob('cases/*/letter_strong.txt'))}
    print(f"\nCover letters\n{'case':22}{'strong':>8}{'weak':>6}{'generic':>9}{'template':>10}{'other job':>11}{'drift':>7}")
    rows = {}
    for name, (strong, weak) in letters.items():
        posting = cases[name][0]
        r = rows[name] = {'letter_strong': letter_score(strong, posting), 'letter_weak': letter_score(weak, posting),
                          'generic': letter_score(generic, posting), 'template': letter_score(template, posting),
                          'other_max': max(letter_score(other[0], posting) for key, other in letters.items() if key != name)}
        r['drift'] = 0
        for letter, expected in ((strong, r['letter_strong']), (weak, r['letter_weak'])):
            same = [letter_score(letter, posting + BOILERPLATE)] + [letter_score(changed, posting) for changed in (
                _wrap(letter, 60), analyzer.extract_text_from_docx(make_docx(letter)), analyzer.extract_text_from_pdf(make_pdf(letter)))]
            r['drift'] = max([r['drift']] + [abs(s - expected) for s in same])
        print(f"{name:22}{r['letter_strong']:>8}{r['letter_weak']:>6}{r['generic']:>9}{r['template']:>10}{r['other_max']:>11}{r['drift']:>7}")
    print(f"{'average':22}" + ''.join(f"{mean(r[k] for r in rows.values()):>{w}}" for k, w in (
        ('letter_strong', 8), ('letter_weak', 6), ('generic', 9), ('template', 10), ('other_max', 11), ('drift', 7))))
    return rows


def _wrap(text, width):
    return '\n'.join(textwrap.fill(line, width) if line.strip() else line for line in text.splitlines())


def _shuffle_bullets(text):
    """Reorders each run of bullet lines; the job is the same whatever order it is listed in."""
    out, run, rng = [], [], random.Random(7)
    for line in text.splitlines() + ['']:
        if re.match(r'\s*[-*•–]\s', line):
            run.append(line)
            continue
        rng.shuffle(run)
        out += run + [line]
        run = []
    return '\n'.join(out)


def _reverse_sections(text):
    blocks = re.split(r'\n(?=[A-Z][A-Za-z ]+\n)', text.strip())
    return '\n'.join(blocks[:1] + blocks[:0:-1])


def make_docx(text):
    """Writes a minimal .docx by hand so the benchmark needs no extra packages."""
    body = ''.join(f'<w:p><w:r><w:t xml:space="preserve">{escape(line)}</w:t></w:r></w:p>' for line in text.splitlines())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                         'wordprocessingml.document.main+xml"/></Types>')
        archive.writestr('_rels/.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                         'officeDocument" Target="word/document.xml"/></Relationships>')
        archive.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                         f'<w:body>{body}</w:body></w:document>')
    return buf.getvalue()


def make_pdf(text):
    """Writes a minimal one-page PDF by hand."""
    text = text.replace('•', '-').replace('–', '-')
    lines = _wrap(text, 95).splitlines()
    esc = lambda s: re.sub(r'([\\()])', r'\\\1', s)
    body = '\n'.join(['BT', '/F1 10 Tf', '12 TL', '50 760 Td', *(f'({esc(ln)}) Tj T*' for ln in lines), 'ET'])
    objs = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R '
            '/Resources << /Font << /F1 5 0 R >> >> >>',
            f'<< /Length {len(body)} >>\nstream\n{body}\nendstream',
            '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    pdf, offsets = '%PDF-1.4\n', []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(pdf))
        pdf += f'{i} 0 obj\n{obj}\nendobj\n'
    xref = len(pdf)
    pdf += f'xref\n0 {len(objs) + 1}\n0000000000 65535 f \n' + ''.join(f'{o:010d} 00000 n \n' for o in offsets)
    pdf += f'trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'
    return pdf.encode('latin-1')


# Name -> (change to the resume, change to the posting). None of these change how well someone fits.
VARIANTS = {
    'posting + benefits/EEO text': (None, lambda p: p.rstrip() + BOILERPLATE),
    'posting bullets reordered': (None, _shuffle_bullets),
    'posting bullets restyled': (None, lambda p: re.sub(r'(?m)^\s*[-*•–]\s+', '● ', p)),
    'posting CRLF + extra spaces': (None, lambda p: p.replace('\n', ' \r\n')),
    'resume saved as DOCX': (lambda r: analyzer.extract_text_from_docx(make_docx(r)), None),
    'resume saved as PDF': (lambda r: analyzer.extract_text_from_pdf(make_pdf(r)), None),
    'resume hard-wrapped at 50': (lambda r: _wrap(r, 50), None),
    'resume sections reordered': (_reverse_sections, None),
    'resume + unrelated hobbies': (lambda r: r.rstrip() + HOBBIES, None),
    'resume text pasted twice': (lambda r: r + '\n' + r, None),
}


def consistency(cases):
    print(f"\nConsistency (points the score moves when it should not)\n{'change':32}{'average':>9}{'worst':>7}")
    worst = {}
    for name, (on_resume, on_posting) in VARIANTS.items():
        drift = []
        for posting, strong, partial in cases.values():
            for resume in (strong, partial):
                changed = score(on_resume(resume) if on_resume else resume,
                                on_posting(posting) if on_posting else posting)
                drift.append(abs(changed - score(resume, posting)))
        worst[name] = max(drift)
        print(f"{name:32}{mean(drift):>9}{max(drift):>7}")
    return worst


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--skillspan', metavar='DIR', default=os.environ.get('SKILLSPAN_DIR'))
    args = parser.parse_args()

    cases = load_cases()
    print(f"engine: {getattr(analyzer, 'ENGINE_VERSION', 'cosine (pre-2.0)')}")
    tune = accuracy('Tuning cases', {k: v for k, v in cases.items() if k.startswith('tune-')})
    holdout = accuracy('Held-out cases', {k: v for k, v in cases.items() if k.startswith('holdout-')})
    if args.skillspan:
        accuracy('Real postings (SkillSpan)', load_skillspan(args.skillspan))
    drift = consistency(cases)
    letters = cover_letters(cases)

    results = {name: {'strong': r['strong'], 'partial': r['partial']} for name, r in {**tune, **holdout}.items()}
    for name, r in letters.items():
        results[name].update(letter_strong=r['letter_strong'], letter_weak=r['letter_weak'])
    if args.write:
        EXPECTED.write_text(json.dumps(results, indent=2, sort_keys=True) + '\n', encoding='utf-8')
        print(f"\nwrote {EXPECTED.relative_to(HERE.parent)}")
    if args.check:
        sys.exit(check(results, {**tune, **holdout}, drift, letters))


def check(results, rows, drift, letters):
    problems = []
    if EXPECTED.exists():
        expected = json.loads(EXPECTED.read_text(encoding='utf-8'))
        problems += [f"{k}: expected {expected.get(k)}, got {results.get(k)}"
                     for k in sorted(expected.keys() | results.keys()) if expected.get(k) != results.get(k)]
    for name, r in rows.items():
        if r['strong'] < 65:
            problems.append(f"{name}: strong resume only scored {r['strong']}")
        if r['strong'] - r['partial'] < 20:
            problems.append(f"{name}: strong and partial are {r['strong'] - r['partial']} points apart")
        if r['wrong_max'] > 35:
            problems.append(f"{name}: a wrong-field resume scored {r['wrong_max']}")
    for name, r in letters.items():
        if r['letter_strong'] < 80 or r['letter_strong'] - r['letter_weak'] < 30:
            problems.append(f"{name}: strong letter scored {r['letter_strong']}, weak one {r['letter_weak']}")
        if max(r['generic'], r['template']) > 25 or r['other_max'] > 60 or r['drift']:
            problems.append(f"{name}: a letter that is not for this job scored too high, or a score drifted")
    problems += [f"'{k}' moved a score by {v} points" for k, v in drift.items() if v > 3]
    print('\nFAILED\n  ' + '\n  '.join(problems) if problems else '\nAll quality gates passed.')
    return 1 if problems else 0


if __name__ == '__main__':
    main()
