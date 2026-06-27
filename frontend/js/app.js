/**
 * Vocal Bridge — Frontend Application
 * 
 * Handles video upload, language selection, API communication,
 * WebSocket progress tracking for the 9-stage pipeline.
 */

// ═══════════════════════════════════════════════════════════════
// Constants & State
// ═══════════════════════════════════════════════════════════════

const API_BASE = window.location.origin;
const WS_BASE = `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}`;

const STEP_NAMES = {
    extract_audio: 'Extract Audio',
    speech_recognition: 'Speech Recognition',
    translate: 'Translate',
    voice_generation: 'Voice Generation',
};

let state = {
    selectedFile: null,
    currentJobId: null,
    ws: null,
    languages: [],
    pollingInterval: null,
};

// ═══════════════════════════════════════════════════════════════
// DOM Elements
// ═══════════════════════════════════════════════════════════════

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const elements = {
    navbar: $('#navbar'),
    dropZone: $('#dropZone'),
    videoFile: $('#videoFile'),
    fileInfo: $('#fileInfo'),
    fileName: $('#fileName'),
    fileSize: $('#fileSize'),
    removeFile: $('#removeFile'),
    mediaUrl: $('#mediaUrl'),
    inputTypeRadios: $$('input[name="inputType"]'),
    linkInputGroup: $('#linkInputGroup'),
    removeFile: $('#removeFile'),
    sourceLang: $('#sourceLang'),
    targetLang: $('#targetLang'),
    voiceGender: $('#voiceGender'),
    voiceAge: $('#voiceAge'),
    voicePitch: $('#voicePitch'),
    voiceStyle: $('#voiceStyle'),
    submitBtn: $('#submitBtn'),
    dubForm: $('#dubForm'),
    uploadCard: $('#uploadCard'),
    
    progressSection: $('#progressSection'),
    progressSpinner: $('#progressSpinner'),
    progressTitle: $('#progressTitle'),
    progressPercent: $('#progressPercent'),
    overallProgress: $('#overallProgress'),
    stepsList: $('#stepsList'),
    
    resultsPreview: $('#resultsPreview'),
    transcriptionText: $('#transcriptionText'),
    translationText: $('#translationText'),
    
    completionActions: $('#completionActions'),
    downloadBtn: $('#downloadBtn'),
    newJobBtn: $('#newJobBtn'),
    
    errorDisplay: $('#errorDisplay'),
    errorMessage: $('#errorMessage'),
    retryBtn: $('#retryBtn'),
};

// ═══════════════════════════════════════════════════════════════
// Initialization
// ═══════════════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
    initNavbar();
    initDropZone();
    initForm();
    initScrollAnimations();
});

// ═══════════════════════════════════════════════════════════════
// Navigation
// ═══════════════════════════════════════════════════════════════

function initNavbar() {
    window.addEventListener('scroll', () => {
        if (window.scrollY > 50) {
            elements.navbar.classList.add('scrolled');
        } else {
            elements.navbar.classList.remove('scrolled');
        }
    });
}

// ═══════════════════════════════════════════════════════════════
// Scroll Animations
// ═══════════════════════════════════════════════════════════════

function initScrollAnimations() {
    const observer = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
            if (entry.isIntersecting) {
                entry.target.style.opacity = '1';
                entry.target.style.transform = 'translateY(0)';
            }
        });
    }, { threshold: 0.1 });

    $$('.pipeline-step, .language-card').forEach((el) => {
        observer.observe(el);
    });
}

// ═══════════════════════════════════════════════════════════════
// Drop Zone & File Handling
// ═══════════════════════════════════════════════════════════════

function initDropZone() {
    const dz = elements.dropZone;

    dz.addEventListener('click', () => elements.videoFile.click());

    elements.videoFile.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            selectFile(e.target.files[0]);
        }
    });

    dz.addEventListener('dragover', (e) => {
        e.preventDefault();
        dz.classList.add('drag-over');
    });

    dz.addEventListener('dragleave', () => {
        dz.classList.remove('drag-over');
    });

    dz.addEventListener('drop', (e) => {
        e.preventDefault();
        dz.classList.remove('drag-over');
        if (e.dataTransfer.files.length > 0) {
            selectFile(e.dataTransfer.files[0]);
        }
    });

    elements.removeFile.addEventListener('click', () => {
        clearFile();
    });
}

function selectFile(file) {
    const ext = file.name.split('.').pop().toLowerCase();
    const validExts = ['mp4', 'avi', 'mkv', 'mov', 'webm', 'flv', 'wmv'];

    if (!validExts.includes(ext)) {
        showNotification('Unsupported file format. Please use MP4, AVI, MKV, MOV, or WebM.', 'error');
        return;
    }

    if (file.size > 500 * 1024 * 1024) {
        showNotification('File too large. Maximum size is 500MB.', 'error');
        return;
    }

    state.selectedFile = file;
    elements.fileName.textContent = file.name;
    elements.fileSize.textContent = formatFileSize(file.size);
    elements.dropZone.style.display = 'none';
    elements.fileInfo.style.display = 'flex';
    elements.submitBtn.disabled = false;
}

function clearFile() {
    state.selectedFile = null;
    elements.videoFile.value = '';
    
    const inputTypeEl = document.querySelector('input[name="inputType"]:checked');
    if (inputTypeEl && inputTypeEl.value === 'file') {
        elements.dropZone.style.display = 'block';
        elements.submitBtn.disabled = true;
    }
    
    elements.fileInfo.style.display = 'none';
}

function formatFileSize(bytes) {
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
    if (bytes < 1024 * 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
    return (bytes / (1024 * 1024 * 1024)).toFixed(1) + ' GB';
}



// ═══════════════════════════════════════════════════════════════
// Form Submission
// ═══════════════════════════════════════════════════════════════

function initForm() {
    elements.inputTypeRadios.forEach(radio => {
        radio.addEventListener('change', (e) => {
            if (e.target.value === 'link') {
                elements.dropZone.style.display = 'none';
                elements.fileInfo.style.display = 'none';
                elements.linkInputGroup.style.display = 'block';
                checkLinkInput();
            } else {
                elements.linkInputGroup.style.display = 'none';
                if (state.selectedFile) {
                    elements.fileInfo.style.display = 'flex';
                    elements.submitBtn.disabled = false;
                } else {
                    elements.dropZone.style.display = 'block';
                    elements.submitBtn.disabled = true;
                }
            }
        });
    });

    elements.mediaUrl.addEventListener('input', checkLinkInput);

    elements.dubForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        await submitDubbingJob();
    });

    elements.newJobBtn.addEventListener('click', () => {
        resetUI();
    });

    elements.retryBtn.addEventListener('click', () => {
        resetUI();
    });
}

function checkLinkInput() {
    if (elements.mediaUrl.value.trim().length > 0) {
        elements.submitBtn.disabled = false;
    } else {
        elements.submitBtn.disabled = true;
    }
}

async function submitDubbingJob() {
    const inputType = document.querySelector('input[name="inputType"]:checked').value;

    if (inputType === 'file' && !state.selectedFile) return;
    if (inputType === 'link' && !elements.mediaUrl.value.trim()) return;

    const formData = new FormData();
    if (inputType === 'file') {
        formData.append('video', state.selectedFile);
    } else {
        formData.append('url', elements.mediaUrl.value.trim());
    }

    formData.append('target_language', elements.targetLang.value);
    formData.append('source_language', elements.sourceLang.value);
    formData.append('voice_gender', elements.voiceGender.value);
    formData.append('voice_age', elements.voiceAge.value);
    formData.append('voice_pitch', elements.voicePitch.value);
    formData.append('voice_style', elements.voiceStyle.value);

    showProgressSection();

    try {
        const endpoint = inputType === 'file' ? `${API_BASE}/api/dub` : `${API_BASE}/api/dub/link`;
        const response = await fetch(endpoint, {
            method: 'POST',
            body: formData,
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Failed to start dubbing job');
        }

        const result = await response.json();
        state.currentJobId = result.job_id;

        connectWebSocket(result.job_id);
        startPolling(result.job_id);

    } catch (error) {
        showError(error.message);
    }
}

// ═══════════════════════════════════════════════════════════════
// WebSocket Progress
// ═══════════════════════════════════════════════════════════════

function connectWebSocket(jobId) {
    try {
        const ws = new WebSocket(`${WS_BASE}/ws/${jobId}`);
        state.ws = ws;

        ws.onopen = () => {
            console.log(`WebSocket connected for job ${jobId}`);
        };

        ws.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);
                if (data.type === 'pong') return;
                updateProgress(data);
            } catch (e) {
                console.error('Failed to parse WebSocket message:', e);
            }
        };

        ws.onerror = (error) => {
            console.warn('WebSocket error, falling back to polling:', error);
        };

        ws.onclose = () => {
            console.log('WebSocket closed');
            state.ws = null;
        };

        const pingInterval = setInterval(() => {
            if (ws.readyState === WebSocket.OPEN) {
                ws.send('ping');
            } else {
                clearInterval(pingInterval);
            }
        }, 30000);

    } catch (e) {
        console.warn('WebSocket not available, using polling:', e);
    }
}

// ═══════════════════════════════════════════════════════════════
// Polling Fallback
// ═══════════════════════════════════════════════════════════════

function startPolling(jobId) {
    if (state.pollingInterval) {
        clearInterval(state.pollingInterval);
    }

    state.pollingInterval = setInterval(async () => {
        try {
            const response = await fetch(`${API_BASE}/api/dub/${jobId}`);
            if (!response.ok) return;

            const data = await response.json();
            updateProgress(data);

            if (data.status === 'completed' || data.status === 'failed') {
                clearInterval(state.pollingInterval);
                state.pollingInterval = null;
            }
        } catch (e) {
            console.error('Polling error:', e);
        }
    }, 2000);
}

// ═══════════════════════════════════════════════════════════════
// UI Updates
// ═══════════════════════════════════════════════════════════════

function updateProgress(data) {
    const progress = Math.round(data.overall_progress || 0);
    elements.progressPercent.textContent = `${progress}%`;
    elements.overallProgress.style.width = `${progress}%`;

    const stepDisplayName = STEP_NAMES[data.current_step] || data.current_step || 'Processing...';
    elements.progressTitle.textContent = data.status === 'completed'
        ? '🎉 Dubbing Complete!'
        : data.status === 'failed'
            ? '❌ Pipeline Failed'
            : `Stage: ${stepDisplayName}`;

    if (data.steps) {
        data.steps.forEach((step) => {
            const stepEl = $(`.step-item[data-step="${step.name}"]`);
            if (!stepEl) return;

            stepEl.classList.remove('active', 'completed', 'failed');

            const iconEl = stepEl.querySelector('.step-status-icon');
            iconEl.classList.remove('pending', 'running', 'completed', 'failed');

            if (step.status === 'completed') {
                stepEl.classList.add('completed');
                iconEl.classList.add('completed');
                iconEl.innerHTML = `
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M20 6L9 17l-5-5"/>
                    </svg>`;
            } else if (step.status === 'running') {
                stepEl.classList.add('active');
                iconEl.classList.add('running');
                iconEl.innerHTML = `
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <circle cx="12" cy="12" r="10"/>
                        <circle cx="12" cy="12" r="3" fill="currentColor"/>
                    </svg>`;
            } else if (step.status === 'failed') {
                stepEl.classList.add('failed');
                iconEl.classList.add('failed');
                iconEl.innerHTML = `
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <circle cx="12" cy="12" r="10"/>
                        <line x1="15" y1="9" x2="9" y2="15"/>
                        <line x1="9" y1="9" x2="15" y2="15"/>
                    </svg>`;
            } else {
                iconEl.classList.add('pending');
            }

            const msgEl = stepEl.querySelector('.step-message');
            if (msgEl && step.message) {
                msgEl.textContent = step.message;
            }
        });
    }

    if (data.transcribed_text) {
        elements.transcriptionText.textContent = data.transcribed_text;
        elements.resultsPreview.style.display = 'flex';
    }
    if (data.translated_text) {
        elements.translationText.textContent = data.translated_text;
        elements.resultsPreview.style.display = 'flex';
    }

    if (data.status === 'completed') {
        elements.progressSpinner.classList.add('completed');
        elements.downloadBtn.href = `${API_BASE}/api/dub/${state.currentJobId}/download`;
        elements.completionActions.style.display = 'flex';
        elements.errorDisplay.style.display = 'none';
        stopPolling();
    }

    if (data.status === 'failed') {
        showError(data.error_message || 'An unknown error occurred');
        stopPolling();
    }
}

function showProgressSection() {
    document.querySelector('.upload-section').style.display = 'none';
    elements.progressSection.style.display = 'block';

    elements.progressSpinner.className = 'spinner';
    elements.progressPercent.textContent = '0%';
    elements.overallProgress.style.width = '0%';
    elements.progressTitle.textContent = 'Launching Vocal Bridge pipeline...';
    elements.resultsPreview.style.display = 'none';
    elements.completionActions.style.display = 'none';
    elements.errorDisplay.style.display = 'none';

    $$('.step-item').forEach(el => {
        el.classList.remove('active', 'completed', 'failed');
        const icon = el.querySelector('.step-status-icon');
        icon.className = 'step-status-icon pending';
        icon.innerHTML = `
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <circle cx="12" cy="12" r="10"/>
            </svg>`;
        el.querySelector('.step-message').textContent = '';
    });

    elements.progressSection.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

function showError(message) {
    elements.progressSpinner.classList.add('failed');
    elements.errorMessage.textContent = message;
    elements.errorDisplay.style.display = 'block';
    elements.completionActions.style.display = 'none';
}

function resetUI() {
    if (state.ws) {
        state.ws.close();
        state.ws = null;
    }
    stopPolling();

    state.currentJobId = null;
    clearFile();
    elements.mediaUrl.value = '';
    const inputType = document.querySelector('input[name="inputType"]:checked').value;
    if (inputType === 'link') {
        elements.dropZone.style.display = 'none';
        elements.linkInputGroup.style.display = 'block';
        checkLinkInput();
    } else {
        elements.linkInputGroup.style.display = 'none';
        elements.dropZone.style.display = 'block';
        elements.submitBtn.disabled = true;
    }

    document.querySelector('.upload-section').style.display = 'block';
    elements.progressSection.style.display = 'none';

    document.querySelector('.upload-section').scrollIntoView({ behavior: 'smooth', block: 'center' });
}

function stopPolling() {
    if (state.pollingInterval) {
        clearInterval(state.pollingInterval);
        state.pollingInterval = null;
    }
}

// ═══════════════════════════════════════════════════════════════
// Notifications
// ═══════════════════════════════════════════════════════════════

function showNotification(message, type = 'info') {
    const prefix = type === 'error' ? '❌ ' : type === 'success' ? '✅ ' : 'ℹ️ ';
    alert(prefix + message);
}

// ═══════════════════════════════════════════════════════════════
// Utility
// ═══════════════════════════════════════════════════════════════

document.addEventListener('click', (e) => {
    const link = e.target.closest('a[href^="#"]');
    if (link) {
        e.preventDefault();
        const target = document.querySelector(link.getAttribute('href'));
        if (target) {
            target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
    }
});
