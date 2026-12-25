// static/demo.js
// Copyright (c) 2026 Louie Bloomberg
// SPDX-License-Identifier: AGPL-3.0-only


// State Management
let state = {
    candidates: [],
    activeCandidateId: null,
    activeTab: 'keywords',
    keywordCategoryFilter: 'all',
    currentAnalysis: null
};

// SVG Icons for reuse
const ICONS = {
    check: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>`,
    cross: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>`
};

// Job Description Templates
const TEMPLATES = {
    frontend: {
        title: "Frontend Development Intern",
        desc: "We are seeking a Frontend Development Intern to join our engineering team. You will assist in building responsive user interfaces for our core SaaS platform.\n\nRequired Skills:\n- Strong knowledge of HTML, CSS, JavaScript, and typescript.\n- Experience with React, Tailwind, and bootstrap.\n- Familiarity with Git, GitHub, and agile software development workflows.\n- Good communication, teamwork, and problem-solving skills."
    },
    python: {
        title: "Junior Python Developer",
        desc: "We are looking for a Junior Python Developer to help build and maintain our backend APIs and data processing systems.\n\nRequired Skills:\n- Proficiency in Python, Flask, fastapi, or Django.\n- Experience working with SQL databases like PostgreSQL, mysql, or SQLite.\n- Understanding of RESTful API design, microservices, and Docker containers.\n- Experience deploying cloud services on AWS, GCP, or Azure.\n- Unit testing, scrum methodologies, and Jira for task management."
    },
    qa: {
        title: "QA Engineer Analyst",
        desc: "We are hiring a QA Analyst to ensure the quality and reliability of our web application releases.\n\nRequired Skills:\n- Experience writing detailed test cases and test plans.\n- Hands-on experience with manual testing and test management tools.\n- Familiarity with automation tools like Selenium or Cypress is a plus.\n- Experience with bug tracking tools like Jira or Trello.\n- Strong analytical, critical-thinking, and communication skills."
    }
};

// DOM Elements
const elements = {
    btnToggleSidebar: document.getElementById('btn-toggle-sidebar'),
    btnCloseSidebar: document.getElementById('btn-close-sidebar'),
    sidebarBackdrop: document.getElementById('sidebar-backdrop'),
    appContainer: document.querySelector('.app-container'),

    btnNewScan: document.getElementById('btn-new-scan'),
    pageTitle: document.getElementById('page-title'),

    panelScan: document.getElementById('panel-scan'),
    panelResults: document.getElementById('panel-results'),

    formScan: document.getElementById('form-ats-scan'),
    inputJobTitle: document.getElementById('input-job-title'),
    inputCandidateName: document.getElementById('input-candidate-name'),
    inputJobDesc: document.getElementById('input-job-desc'),
    btnSubmitScan: document.getElementById('btn-submit-scan'),
    scanBtnSpinner: document.getElementById('scan-btn-spinner'),

    dropZoneResume: document.getElementById('drop-zone-resume'),
    inputResume: document.getElementById('input-resume'),
    fileInfoResume: document.getElementById('file-info-resume'),

    btnTemplateFrontend: document.getElementById('btn-template-frontend'),
    btnTemplatePython: document.getElementById('btn-template-python'),
    btnTemplateQA: document.getElementById('btn-template-qa'),

    // Results DOM
    resCandidateName: document.getElementById('res-candidate-name'),
    resCandidateAvatar: document.getElementById('res-candidate-avatar'),
    resInterviewBadge: document.getElementById('res-interview-badge'),
    resCandidateTitle: document.getElementById('res-candidate-title'),
    resCandidateEmail: document.getElementById('res-candidate-email'),
    resCandidatePhone: document.getElementById('res-candidate-phone'),

    resScoreRing: document.getElementById('res-score-ring'),
    resScoreNumber: document.getElementById('res-score-number'),
    resScoreCaption: document.getElementById('res-score-caption'),

    resLikelihoodPct: document.getElementById('res-likelihood-pct'),
    resLikelihoodBar: document.getElementById('res-likelihood-bar'),
    resLikelihoodDesc: document.getElementById('res-likelihood-desc'),

    resMetaWords: document.getElementById('res-meta-words'),
    resMetaNumbers: document.getElementById('res-meta-numbers'),
    resMetaVerbs: document.getElementById('res-meta-verbs'),
    resMetaVerbsList: document.getElementById('res-meta-verbs-list'),

    // Tabs Navigation
    tabBtnKeywords: document.getElementById('tab-btn-keywords'),
    tabBtnSuggestions: document.getElementById('tab-btn-suggestions'),

    tabPanelKeywords: document.getElementById('tab-panel-keywords'),
    tabPanelSuggestions: document.getElementById('tab-panel-suggestions'),

    // Keywords Results
    resRequirementsBox: document.getElementById('res-requirements-box'),
    resRequirementsList: document.getElementById('res-requirements-list'),
    resKwRatio: document.getElementById('res-kw-ratio'),
    resKwsMatched: document.getElementById('res-kws-matched'),
    resKwsMissing: document.getElementById('res-kws-missing'),
    filterKwButtons: document.querySelectorAll('.filter-kw-btn'),

    // Suggestions Results
    resSuggestionsList: document.getElementById('res-suggestions-list'),
    resChecklistStack: document.getElementById('res-checklist-stack'),

    // Parser Toggles
    parserOptionLocal: document.getElementById('parser-option-local'),
    resCandidateParser: document.getElementById('res-candidate-parser')
};

// Backend: talks to the Flask demo server by default. The static
// GitHub Pages build sets window.DEMO_BACKEND to run the analysis in-browser.
const demoBackend = window.DEMO_BACKEND || {
    async analyze(formData) {
        const response = await fetch(window.API_ROUTES.analyze, {
            method: 'POST',
            body: formData
        });

        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.error || "An unknown error occurred during scanning");
        }
        return data;
    },
    async reset() {
        await fetch(window.API_ROUTES.reset, { method: 'POST' });
    }
};

// Event Listeners on Load
document.addEventListener('DOMContentLoaded', () => {
    initApp();
});

function initApp() {

    // 2. Tab Navigation Hooks
    setupTabs();

    // 3. Setup Drag and Drop File Listeners
    setupDragAndDrop(elements.dropZoneResume, elements.inputResume, elements.fileInfoResume);

    // 4. Forms Submit
    elements.formScan.addEventListener('submit', handleScanSubmit);

    // 5. Template Buttons
    elements.btnTemplateFrontend.addEventListener('click', () => fillTemplate('frontend'));
    elements.btnTemplatePython.addEventListener('click', () => fillTemplate('python'));
    elements.btnTemplateQA.addEventListener('click', () => fillTemplate('qa'));

    // 6. Navigation Control
    elements.btnNewScan.addEventListener('click', () => {
        resetToScanForm();
        closeMobileSidebar();
    });

    if (elements.btnToggleSidebar) {
        elements.btnToggleSidebar.addEventListener('click', openMobileSidebar);
    }
    if (elements.btnCloseSidebar) {
        elements.btnCloseSidebar.addEventListener('click', closeMobileSidebar);
    }
    if (elements.sidebarBackdrop) {
        elements.sidebarBackdrop.addEventListener('click', closeMobileSidebar);
    }

    // 7. Keyword Filter Buttons
    elements.filterKwButtons.forEach(btn => {
        btn.addEventListener('click', (e) => {
            elements.filterKwButtons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            state.keywordCategoryFilter = btn.dataset.category;
            renderKeywords();
        });
    });


    // 9. About & License Modal Hooks
    const btnAboutLicense = document.getElementById('btn-about-license');
    const modalAbout = document.getElementById('modal-about');
    const btnCloseAbout = document.getElementById('btn-close-about');

    if (btnAboutLicense && modalAbout && btnCloseAbout) {
        btnAboutLicense.addEventListener('click', () => {
            modalAbout.classList.add('active');
            modalAbout.setAttribute('aria-hidden', 'false');
        });

        const closeModal = () => {
            modalAbout.classList.remove('active');
            modalAbout.setAttribute('aria-hidden', 'true');
        };

        btnCloseAbout.addEventListener('click', closeModal);

        // Close modal on clicking backdrop
        modalAbout.addEventListener('click', (e) => {
            if (e.target === modalAbout) {
                closeModal();
            }
        });

        // Close modal on Escape key
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && modalAbout.classList.contains('active')) {
                closeModal();
            }
        });
    }


    // 10. About This Demo Modal Hooks
    const btnAboutDemo = document.getElementById('btn-about-demo');
    const modalAboutDemo = document.getElementById('modal-about-demo');
    const btnCloseAboutDemo = document.getElementById('btn-close-about-demo');

    if (btnAboutDemo && modalAboutDemo && btnCloseAboutDemo) {
        btnAboutDemo.addEventListener('click', () => {
            modalAboutDemo.classList.add('active');
            modalAboutDemo.setAttribute('aria-hidden', 'false');
        });

        const closeDemoModal = () => {
            modalAboutDemo.classList.remove('active');
            modalAboutDemo.setAttribute('aria-hidden', 'true');
        };

        btnCloseAboutDemo.addEventListener('click', closeDemoModal);

        modalAboutDemo.addEventListener('click', (e) => {
            if (e.target === modalAboutDemo) {
                closeDemoModal();
            }
        });

        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && modalAboutDemo.classList.contains('active')) {
                closeDemoModal();
            }
        });
    }
}

function showScanPanel() {
    state.activeCandidateId = null;
    elements.pageTitle.textContent = "Check Your Resume";
    elements.panelResults.classList.remove('active');
    elements.panelScan.classList.add('active');
}

function showResultsPanel() {
    elements.pageTitle.textContent = "Your Results";
    elements.panelScan.classList.remove('active');
    elements.panelResults.classList.add('active');
}

// Form Handlers & Drag-and-Drop
function setupDragAndDrop(dropZone, fileInput, fileInfoLabel) {
    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('dragover');
    });

    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('dragover');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
        if (e.dataTransfer.files.length) {
            fileInput.files = e.dataTransfer.files;
            updateDropZoneLabel(fileInput, dropZone, fileInfoLabel);
        }
    });

    fileInput.addEventListener('change', () => {
        updateDropZoneLabel(fileInput, dropZone, fileInfoLabel);
    });
}

function updateDropZoneLabel(fileInput, dropZone, fileInfoLabel) {
    if (fileInput.files && fileInput.files.length > 0) {
        const name = fileInput.files[0].name;
        const sizeKb = (fileInput.files[0].size / 1024).toFixed(1);
        fileInfoLabel.textContent = `${name} (${sizeKb} KB)`;
        dropZone.classList.add('has-file');
    } else {
        fileInfoLabel.textContent = "No file selected";
        dropZone.classList.remove('has-file');
    }
}

function fillTemplate(key) {
    const data = TEMPLATES[key];
    if (!data) return;

    elements.inputJobTitle.value = data.title;
    elements.inputJobDesc.value = data.desc;
}

// Reset Demo
async function resetToScanForm() {
    try {
        await demoBackend.reset();
    } catch (error) {
        console.error("Error resetting demo session:", error);
    } finally {
        state.activeCandidateId = null;
        state.currentAnalysis = null;
        elements.formScan.reset();
        elements.dropZoneResume.classList.remove('has-file');
        elements.fileInfoResume.textContent = "No file selected";
        showScanPanel();
    }
}


// Upload Submission
async function handleScanSubmit(e) {
    e.preventDefault();

    // Disable submit and show loader
    elements.btnSubmitScan.disabled = true;
    elements.scanBtnSpinner.classList.remove('hidden');

    const formData = new FormData(elements.formScan);

    try {
        const data = await demoBackend.analyze(formData);

        // Reset Form Files
        elements.inputResume.value = '';
        elements.dropZoneResume.classList.remove('has-file');
        elements.fileInfoResume.textContent = "No file selected";

        // Update state and load results
        state.activeCandidateId = data.candidate_id;
        state.currentAnalysis = {
            id: data.candidate_id,
            name: data.candidate_name,
            email: data.candidate_email,
            phone: data.candidate_phone,
            job_title: data.job_title,
            analysis: data.analysis
        };

        // Reload Candidates in sidebar

        showResultsPanel();
        renderAnalysisResults();

    } catch (error) {
        alert(error.message);
        console.error(error);
    } finally {
        elements.btnSubmitScan.disabled = false;
        elements.scanBtnSpinner.classList.add('hidden');
    }
}

// Tabs Controller
function setupTabs() {
    const tabs = [
        { btn: elements.tabBtnKeywords, panel: elements.tabPanelKeywords, name: 'keywords' },
        { btn: elements.tabBtnSuggestions, panel: elements.tabPanelSuggestions, name: 'suggestions' },
    ];

    tabs.forEach(tab => {
        tab.btn.addEventListener('click', () => {
            tabs.forEach(t => {
                t.btn.classList.remove('active');
                t.btn.setAttribute('aria-selected', 'false');
                t.panel.classList.remove('active');
            });

            tab.btn.classList.add('active');
            tab.btn.setAttribute('aria-selected', 'true');
            tab.panel.classList.add('active');
            state.activeTab = tab.name;
        });
    });
}

// Results Renderer
function renderAnalysisResults() {
    const c = state.currentAnalysis;
    if (!c || !c.analysis) return;

    const analysis = c.analysis;

    // Reset defaults
    state.activeTab = 'keywords';
    state.keywordCategoryFilter = 'all';

    // Set Tab State
    elements.tabBtnKeywords.click();
    elements.filterKwButtons.forEach(btn => {
        if (btn.dataset.category === 'all') btn.classList.add('active');
        else btn.classList.remove('active');
    });

    // 1. Job and contact details. The job comes first, since every scan is the same person
    elements.resCandidateName.textContent = c.job_title;
    elements.resCandidateAvatar.textContent = getInitials(c.name);
    elements.resCandidateTitle.textContent = c.name;
    elements.resCandidateEmail.textContent = c.email || 'N/A';
    elements.resCandidatePhone.textContent = c.phone || 'N/A';

    // Parser Used Badge
    if (elements.resCandidateParser) {
        const parser = analysis.parser_used || 'local';
        if (parser === 'gemini') {
            elements.resCandidateParser.textContent = 'Google Gemini AI';
            elements.resCandidateParser.className = 'parser-used-badge badge-gemini';
        } else {
            elements.resCandidateParser.textContent = analysis.engine_version ? `Local NLP ${analysis.engine_version}` : 'Local NLP';
            elements.resCandidateParser.className = 'parser-used-badge badge-local';
        }
    }

    // Likelihood Badge
    elements.resInterviewBadge.className = 'interview-likelihood-badge';
    let badgeClass = 'badge-low-match';
    if (analysis.match_score >= 80) badgeClass = 'badge-high-match';
    else if (analysis.match_score >= 55) badgeClass = 'badge-moderate-match';

    elements.resInterviewBadge.classList.add(badgeClass);
    elements.resInterviewBadge.textContent = analysis.interview_likelihood;

    // 2. Score Ring SVG Gauge
    elements.resScoreNumber.textContent = analysis.match_score;
    // Circle circumference is 2 * PI * r = 2 * 3.14159 * 50 = 314
    const offset = 314 - (analysis.match_score / 100) * 314;
    elements.resScoreRing.style.strokeDashoffset = offset;

    // Ring Color Colorized
    elements.resScoreRing.style.stroke = 'var(--color-primary)';
    if (analysis.match_score >= 80) {
        elements.resScoreRing.style.stroke = 'var(--color-success)';
        elements.resScoreCaption.textContent = "Strong match. Polish and apply.";
    } else if (analysis.match_score >= 55) {
        elements.resScoreRing.style.stroke = 'var(--color-warning)';
        elements.resScoreCaption.textContent = "Worth tailoring before you apply.";
    } else {
        elements.resScoreRing.style.stroke = 'var(--color-danger)';
        elements.resScoreCaption.textContent = "Something big is missing.";
    }

    // 3. Application Readiness bar
    elements.resLikelihoodPct.textContent = analysis.likelihood_percentage;
    elements.resLikelihoodBar.style.width = `${analysis.likelihood_percentage}%`;

    // 4. Composition Metadata
    elements.resMetaWords.textContent = analysis.word_count;
    elements.resMetaNumbers.textContent = analysis.metrics_found;
    elements.resMetaVerbs.textContent = analysis.action_verbs ? analysis.action_verbs.length : 0;

    elements.resMetaVerbsList.innerHTML = '';
    if (analysis.action_verbs && analysis.action_verbs.length > 0) {
        analysis.action_verbs.forEach(v => {
            const span = document.createElement('span');
            span.className = 'verb-chip';
            span.textContent = v;
            elements.resMetaVerbsList.appendChild(span);
        });
    } else {
        elements.resMetaVerbsList.innerHTML = `<span class="verb-chip">None identified</span>`;
    }

    // 5. Tabs Content Renders
    renderKeywords();
    renderRequirements();
    renderSuggestions();
}

// Render Keywords List
function renderKeywords() {
    const analysis = state.currentAnalysis.analysis;
    if (!analysis || !analysis.keywords) return;

    const kws = analysis.keywords;
    const filter = state.keywordCategoryFilter;

    // Clear list
    elements.resKwsMatched.innerHTML = '';
    elements.resKwsMissing.innerHTML = '';

    // Filter functions
    const filterFn = (item) => filter === 'all' || item.category === filter;

    const matchedFiltered = kws.matched.filter(filterFn);
    const missingFiltered = kws.missing.filter(filterFn);

    // Show match ratios
    const totalMatch = kws.matched.length;
    const totalKeywords = totalMatch + kws.missing.length;
    elements.resKwRatio.textContent = `Matched: ${totalMatch} / ${totalKeywords}`;

    // Populate matched
    if (matchedFiltered.length === 0) {
        elements.resKwsMatched.innerHTML = `<span class="empty-list-placeholder">No matching terms.</span>`;
    } else {
        matchedFiltered.forEach(item => {
            const span = document.createElement('span');
            span.className = 'keyword-chip chip-matched';
            span.innerHTML = `
                ${escapeHTML(item.keyword)}
                <span class="chip-category-label">${escapeHTML(item.category)}</span>
            `;
            elements.resKwsMatched.appendChild(span);
        });
    }

    // Populate missing
    if (missingFiltered.length === 0) {
        elements.resKwsMissing.innerHTML = `<span class="empty-list-placeholder">No critical gaps. Excellent!</span>`;
    } else {
        missingFiltered.forEach(item => {
            const span = document.createElement('span');
            span.className = 'keyword-chip chip-missing';
            span.innerHTML = `
                ${escapeHTML(item.keyword)}
                <span class="chip-category-label">${escapeHTML(item.category)}</span>
            `;
            elements.resKwsMissing.appendChild(span);
        });
    }
}

// Render the requirement-by-requirement breakdown
const REQUIREMENT_STATUS = { met: 'Met', partial: 'Partly met', missing: 'Not found' };
const REQUIREMENT_SECTION = { title: 'Job title', required: 'Required', duties: 'Duty', preferred: 'Preferred', intro: 'Mentioned' };

function renderRequirements() {
    const requirements = state.currentAnalysis.analysis.requirements || [];
    elements.resRequirementsBox.classList.toggle('hidden', requirements.length === 0);
    elements.resRequirementsList.innerHTML = '';

    [...requirements].sort((a, b) => b.weight - a.weight).forEach(r => {
        const li = document.createElement('li');
        li.className = `requirement-row req-${r.status}`;
        li.innerHTML = `
            <div class="requirement-heading">
                <span class="requirement-name">${escapeHTML(r.requirement)}</span>
                <span class="requirement-status">${REQUIREMENT_STATUS[r.status]}</span>
            </div>
            <p class="requirement-evidence">${REQUIREMENT_SECTION[r.section]}${r.evidence ? ` &middot; ${escapeHTML(r.evidence)}` : ''}</p>
        `;
        elements.resRequirementsList.appendChild(li);
    });
}

// Render Suggestions & checklist
function renderSuggestions() {
    const analysis = state.currentAnalysis.analysis;
    if (!analysis) return;

    // 1. Load Suggestions Stack
    elements.resSuggestionsList.innerHTML = '';

    if (!analysis.suggestions || analysis.suggestions.length === 0) {
        elements.resSuggestionsList.innerHTML = `
            <div class="suggestion-item-card prio-low" style="border-left-color: var(--color-success);">
                <div class="suggestion-header-row">
                    <span class="suggestion-prio-tag tag-high" style="background-color: var(--color-success-light); color: var(--color-success);">Excellent</span>
                    <span class="suggestion-type-label">Resume Optimization</span>
                </div>
                <p class="suggestion-message">Your resume is highly optimized for this description. No major issues found.</p>
            </div>
        `;
    } else {
        analysis.suggestions.forEach(s => {
            const item = document.createElement('div');
            const prioClass = `prio-${s.priority.toLowerCase()}`;
            const tagClass = `tag-${s.priority.toLowerCase()}`;

            item.className = `suggestion-item-card ${prioClass}`;
            item.innerHTML = `
                <div class="suggestion-header-row">
                    <span class="suggestion-prio-tag ${tagClass}">${s.priority} Priority</span>
                    <span class="suggestion-type-label">${s.type.toUpperCase()}</span>
                </div>
                <p class="suggestion-message">${escapeHTML(s.message)}</p>
            `;
            elements.resSuggestionsList.appendChild(item);
        });
    }

    // 2. Load Section checklist sidebar
    elements.resChecklistStack.innerHTML = '';

    // Experience
    renderChecklistItem("Experience", analysis.sections_found.includes("Experience"));
    renderChecklistItem("Education", analysis.sections_found.includes("Education"));
    renderChecklistItem("Skills", analysis.sections_found.includes("Skills"));
    renderChecklistItem("Projects", analysis.sections_found.includes("Projects"));
}

function renderChecklistItem(name, isPresent) {
    const div = document.createElement('div');
    div.className = 'checklist-item';

    const iconClass = isPresent ? 'check-success' : 'check-missing';
    const icon = isPresent ? ICONS.check : ICONS.cross;

    div.innerHTML = `
        <div class="check-icon-circle ${iconClass}">
            ${icon}
        </div>
        <span>${name} Section</span>
    `;
    elements.resChecklistStack.appendChild(div);
}

// Helpers
function getInitials(name) {
    if (!name) return 'UN';
    const parts = name.trim().split(/\s+/);
    if (parts.length === 1) return parts[0].substring(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function escapeHTML(str) {
    if (!str) return '';
    return str.replace(/[&<>'"]/g,
        tag => ({
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            "'": '&#39;',
            '"': '&quot;'
        }[tag] || tag)
    );
}

// Mobile sidebar helpers
function openMobileSidebar() {
    if (elements.appContainer) {
        elements.appContainer.classList.add('sidebar-open');
    }
}

function closeMobileSidebar() {
    if (elements.appContainer) {
        elements.appContainer.classList.remove('sidebar-open');
    }
}
