# Resume Matcher ATS

A lightweight Python Flask app for comparing resumes and cover letters against a job description.

> [!IMPORTANT]
> This project is designed to be highly lightweight and resource-efficient. It is optimized to run on low-memory devices (such as a Raspberry Pi 2B) with a memory footprint target of **under 50MiB**.
When I tested it on my Raspberry Pi 2B, the usage seemed to be around 32MiB with one `gunicorn` worker running.

## Overview

**Resume Matcher ATS** is for students and early-career applicants. Give it your resume, a job posting, and a cover letter if you have one. It shows you what the job asks for, which line of your resume answers it, and what to fix before you apply. It's not a tool for ranking applicants.

Key capabilities include:
*   **Resume Parsing & Info Extraction:** Reads your name, email, and phone number from your resume so you can check they come through.
*   **Requirement Matching Engine:** Breaks the job description into separate requirements, checks each one against the resume, and shows the line that proves it. All in pure Python without heavy NLP libraries.
*   **Structural Resume Audit:** Scans for essential headers, quantified impact metrics, and action verbs.
*   **Cover Letter Evaluation:** Checks whether a letter talks about this job, backs it up with real examples, and was written for this company, then tells you what to fix first.
*   **Saved Scans:** Keeps every job you've checked in an SQLite database, newest first.

---

## Tech Stack & Skills

*   **Runtime:** Python 3.11 or later
*   **Web Framework:** Flask 3.1.3 or later
*   **Text Extraction:** `pypdf` 7.2.0 or later (lightweight PDF parsing) and Python's own `zipfile` and `xml` modules for Word files
*   **WSGI Server:** Gunicorn 26.1.0 or later (for production deployment)
*   **Database:** SQLite3
*   **Frontend:** HTML5, Vanilla CSS3 (Outfit & Inter fonts), Vanilla ES6 JavaScript

---

## Demo Mode
Don't want to set this up? Look no further than the live Demo Mode! You can check it out at the following link: [https://bloomy52.github.io/resume-matcher-ats/](https://bloomy52.github.io/resume-matcher-ats/)

The demo runs entirely in your browser. The Python analyzer is executed with [Pyodide](https://pyodide.org) (WebAssembly) inside a Web Worker, so there is no server to wake up and your resume is never uploaded anywhere. The first visit downloads the Pyodide engine (roughly 10-15 MB, cached afterwards) from the jsDelivr CDN, which takes a few seconds.

But... There are some limitations that you should be aware of:
1. **No Cover Letters.** You can only upload resumes in the Demo Mode.
2. **The Demo Mode is non-persistent.** That means your results don't get saved after you see them. Once you reload the page or ask for a new scan, your scan is gone.
3. **The Demo Mode only accepts DOCX and PDFs.** For simplicity, the TXT files are not accepted as a valid upload.
4. **No Gemini API.** Gemini isn't available in the demo mode. You can only use the Local NLP engine.

If you don't want to deal with those limitations, follow the instructions below to host the app locally on your Raspberry Pi (or computer, idgaf what device you choose).

To build the demo locally, run `python pages/build.py` and serve the generated `_site/` folder with any static file server (for example `python -m http.server -d _site`). To smoke test the build under Pyodide, run `npm ci && npm test` inside `pages/`.

---

## Configuration
The app is configured entirely through environment variables. You can set these variables in a `.env` file using the format below.

| Variable         | Required | Default | Description |
|------------------|----------|---------|-------------|
| `GEMINI_API_KEY` | No       | unset   | Enables the Google Gemini AI parser option in the UI. Without it, the app uses the local NLP engine only, and the Gemini toggle is disabled client-side. |
| `FLASK_DEBUG`    | No       | `false` | Enables Flask debug mode. Leave unset in production. |

```dotenv
GEMINI_API_KEY=your-gemini-api-key
FLASK_DEBUG=false
```

## Quick Start

To run the project locally, follow these steps:

### 1. Clone the GitHub Repository
```bash
git clone https://www.github.com/Bloomy52/resume-matcher-ats.git
cd resume-matcher-ats
```

### 2. Set Up Environment
Create and activate a virtual environment, then install the dependencies:
```bash
# Initialize virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install lightweight dependencies
pip install --no-cache-dir -r requirements.txt
```

### 3. Run Tests
Verify the analyzer logic and custom calculations:
```bash
python -m unittest test_analyzer test_scoring test_cover_letter
```

To check that the scores still make sense, run the benchmark too. See [benchmarks/README.md](benchmarks/README.md).
```bash
python benchmarks/run.py --check
```

### 4. Start the Web Server

#### Development Mode (Built-in Server)
Launch the Flask development server (runs by default on host `0.0.0.0` and port `5000` to be accessible on local networks):
```bash
python app.py
```
> [!WARNING]
> **macOS Users:**
> By default, Flask defaults to Port `5000` which is already in use by macOS's AirPlay Reciever. To avoid any issues resulting from this, you will need to set the port in `app.py` to a different value, such as `5001`:

#### Production Mode (WSGI Server - Recommended)
To run the application in a production environment, use a WSGI server like **Gunicorn**. This handles multiple concurrent connections, manages worker processes, and is highly resource-efficient (perfect for a Raspberry Pi):
```bash
gunicorn --workers 2 --bind 0.0.0.0:5000 app:app
```
Start it from the project folder so it picks up `gunicorn.conf.py`, which loads the app once and shares it with the worker instead of loading it twice.

For extremely low-memory systems (like a Raspberry Pi 2B target of `<50MiB`), you can run with 1 worker to minimize the memory footprint:
```bash
gunicorn --workers 1 --bind 0.0.0.0:5000 app:app
```

Once started, open your browser and navigate to `http://localhost:5000` to access the Recruiter Dashboard.


Alternatively, you can set up the WSGI server using `systemd`. You can find the instructions for setting up the systemd service in the `systemd_setup.md` document.

#### `uv`
Don't want to use the "old-fashioned" way of installing the app? Well, you're in luck! You can use `uv` to install the dependencies!

```bash
uv sync
uv run app.py
```

If you are running this on a low-memory device, such as the Raspberry Pi 2B, I do not recommend using `uv` or `pyproject.toml` to install and use this app. Just do it the "old-fashioned" way. If you insist on using `uv` on a low-memory device, you can use the following command:
```bash
uv venv
source .venv/bin/activate
uv pip install --no-cache-dir -r requirements.txt
```

### Docker
If you somehow decided to use Docker instead of the above methods, we have conveniently provided you with a [Dockerfile](./Dockerfile). The install commands are below:
```bash
docker build -t resume-matcher-ats .
docker run --rm -it resume-matcher-ats
```
If you have a `.env` file, replace `docker run --rm -it resume-matcher-ats` with `docker run --rm -it --env-file .env resume-matcher-ats`.


---

## How Matching Works

This project uses a custom NLP algorithm to analyze your resumes and cover letters against the job description. A high-level overview is detailed below.

1. **Throw out the filler.** Benefits, "about us" blurbs and legal text don't describe the job, so they don't count.
2. **Split the rest into requirements.** "Java, Python or TypeScript" is one requirement, and having any of the three is enough.
3. **Decide what matters.** Required skills count the most, then day-to-day duties, then nice-to-haves. Rare words like "phlebotomy" count for more than common ones like "team".
4. **Look for each one in the resume.** Different spellings (`k8s` and Kubernetes), word forms (designed and designing) and small typos all match. You can see every requirement and the resume line that answered it.
5. **Add it up.** The score is the share of requirements you covered, stretched a little because even a great resume never echoes every line.

As a rough guide, 80 and up is a strong match, 55 to 79 is worth tailoring, and below that something big is missing. The same resume and posting always get the same score.

**Application Readiness** is the match score plus small bonuses for quantified wins (numbers, percentages), clean section headers, and a solid cover letter if you upload one. It tells you how ready your application is, not your odds of getting an interview.

### Cover letters

A cover letter gets its own score out of 100:

| Points | What it looks for |
|--------|-------------------|
| 40     | It talks about what the job needs, using the same requirements as the resume score |
| 30     | It backs that up with things you did, ideally with a number |
| 15     | It names the job, and the company if the posting says who it is |
| 15     | It has a greeting, a sign-off, and 150 to 450 words |

Leaving `[Company Name]` in there costs 25 points. A letter that never names this job or company can't score above 60. Pasting in the job description doesn't work either.

Scans you saved before version 0.5.0 used the old engine, so don't compare their scores with new ones. New scans show the engine version next to the parser name.

### Data sources

`term_weights.txt` holds the word weights. It was built with `tools/build_term_weights.py` from two sources:

- This service uses the ESCO classification of the European Commission. Only word counts are used, so it is a modified version.
- [SkillSpan](https://github.com/kris927b/SkillSpan), Copyright (c) 2023 Mike Zhang, MIT License.

---

## Project Structure

```text
.
├── .gitignore              # gitignore file for the repository. Includes Python Template and SQLite database
├── analyzer.py             # Text extraction, structure checks, and the full report
├── posting.py              # Splits a job description into sections and drops the filler
├── cover_letter.py         # Scores cover letters against the same requirements
├── scoring.py              # Turns a posting into requirements and scores the resume against them
├── skills.py               # Skill dictionary, spelling variants, and word stemming
├── term_weights.txt        # How much each word says about a job (generated)
├── gunicorn.conf.py        # Memory settings Gunicorn loads automatically
├── app.py                  # Flask backend controller, SQLite database manager, and server routes
├── ats_database.db         # Local SQLite database (automatically initialized) - not included in git repository
├── THIRD-PARTY-NOTICES.txt # Third-party notices for the project
├── LICENSE                 # AGPL-3.0-only license file
├── README.md               # Overview for the repository
├── requirements.txt        # Python package requirements
├── systemd_setup.md        # Instructions for how to set up a systemd service for the WSGI server
├── demo_core.py            # Framework-free demo logic shared by the Flask and in-browser demos
├── test_analyzer.py        # Unit tests for the analyzer
├── test_scoring.py         # Unit tests for posting parsing and requirement scoring
├── test_cover_letter.py    # Unit tests for cover letter scoring
├── benchmarks/             # Example jobs and resumes that check accuracy, consistency, and memory
├── tools/                  # Script that rebuilds term_weights.txt
├── pyproject.toml          # Python packaging configuration
├── uv.lock                 # Lock file for uv server
├── pages/
│   ├── build.py            # Builds the static GitHub Pages demo into _site/
│   ├── bridge.py           # Python entry point called from the Pyodide worker
│   ├── engine.js           # Main-thread client that replaces the Flask API
│   ├── worker.js           # Web Worker that runs Pyodide and the analyzer
│   └── smoke.test.mjs      # Runs a real PDF and DOCX through the built site under Pyodide
├── static/
│   ├── app.js              # Client-side UI renderer, API interactions, and chart renderers
│   ├── demo.js             # Demo version of app.js
│   └── style.css           # Sleek, responsive stylesheet with Dark Mode support
└── templates/
    ├── demo_index.html     # Demo version of index.html
    ├── index.html          # Primary dashboard HTML page structure
    └── license.html        # AGPL-3.0 license text page
```

---

## API Endpoints

| Method | Path                    | Description |
|--------|-------------------------|-------------|
| GET    | `/`                     | Renders the main dashboard |
| GET    | `/api/config`           | Returns `{"gemini_enabled": bool}` |
| POST   | `/api/analyze`          | Accepts a resume file (and optional cover letter) plus a job description; returns the full match analysis |
| GET    | `/api/candidates`       | Lists your saved scans, newest first |
| GET    | `/api/candidates/<id>`  | Returns the full analysis for one scan |
| DELETE | `/api/candidates/<id>`  | Deletes a scan |
| GET    | `/license`              | Renders the full AGPL-3.0 license text |

The paths and field names still say `candidate`, and readiness is still `likelihood_percentage`, so older saved scans and scripts keep working.

---

## Known Limitations

- **Upload size is capped at 5MB.** 5MB is larger than a resume and a cover letter combined. Why would you have a 5MB resume anyways?
- **Concurrent writes are not supported.** We aren't using PostgreSQL here, so concurrent writes are not supported. Deal with it.
- **It reads words, not meaning.** If the posting says "stakeholder engagement" and your resume says "kept clients happy", it won't connect the two. Messy postings with long company stories also score lower than tidy ones.
- **Cover letter scores are about substance, not style.** It can tell that you gave an example. It can't tell whether the example is any good, so have a person read it too.
- **English only.** The skill list and word weights are in English.
- **PDF/DOCX Parsing.** Due to this being super lightweight, the text extraction algorithms don't do well with graphics, columns, tables, pictures, and fancy formatting. Keep it to boring paragraphs and bullet points. 

Contributions addressing any of the above are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

---

## Contributing
Contributions are welcome! Please ensure any new features adhere to the low-memory guidelines. Avoid adding large package dependencies and write unit tests inside `test_analyzer.py` or `test_scoring.py` for any new logic. If you change how things are scored, read [benchmarks/README.md](benchmarks/README.md) first.
By submitting a contribution, you agree that your contribution is licensed under AGPL-3.0-only.

See [CONTRIBUTING.md](CONTRIBUTING.md) for more details on contributing to the project.

### AI Disclosure

AI tools, including ChatGPT, Claude Sonnet, and Gemini 3.1 Pro, were used to assist with development, debugging, and documentation. I reviewed all AI Contributions and tested them before committing them to this repository. There is an optional AI analysis function via Gemini 3.8 Flash. 

## License
Copyright (c) 2026 Louie Bloomberg.

This project is licensed under the GNU Affero General Public License v3.0 only (AGPL-3.0-only). Find the full license text here [LICENSE](LICENSE).
