/* ═══════════════════════════════════════════════════════════════════
   SAP Project Intelligence — Frontend Controller
   ═══════════════════════════════════════════════════════════════════ */

let sessionId = null;
let currentVerbosity = 'concise';

const el = {
    chatHistory:     document.getElementById('chat-history'),
    userInput:       document.getElementById('user-input'),
    sendBtn:         document.getElementById('send-btn'),
    welcomeCard:     document.getElementById('welcome-card'),
    loadingOverlay:  document.getElementById('loading-overlay'),
    newSessionBtn:   document.getElementById('new-session-btn'),
    verbosityToggle: document.getElementById('verbosity-toggle'),
    sessionBadge:    document.getElementById('session-badge'),
    telStatus:       document.getElementById('telemetry-status'),
    telTool:         document.getElementById('telemetry-tool'),
    telConfidence:   document.getElementById('telemetry-confidence'),
    telMissing:      document.getElementById('telemetry-missing'),
    telReasoning:    document.getElementById('telemetry-reasoning'),
    telEndpoint:     document.getElementById('telemetry-endpoint'),
    rawResponse:     document.getElementById('raw-response'),
};

// ── Events ──────────────────────────────────────────────────────────
el.sendBtn.addEventListener('click', handleSend);
el.userInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend(); }
});
el.newSessionBtn.addEventListener('click', resetSession);

el.verbosityToggle.addEventListener('click', (e) => {
    const btn = e.target.closest('.verb-pill');
    if (!btn) return;
    document.querySelectorAll('.verb-pill').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentVerbosity = btn.dataset.verbosity;
});

document.querySelectorAll('.example-chip').forEach(btn => {
    btn.addEventListener('click', () => { el.userInput.value = btn.dataset.prompt; handleSend(); });
});

// ── Send ────────────────────────────────────────────────────────────
async function handleSend() {
    const text = el.userInput.value.trim();
    if (!text) return;

    if (el.welcomeCard) el.welcomeCard.style.display = 'none';

    appendMessage('user', text);
    el.userInput.value = '';
    el.loadingOverlay.classList.remove('hidden');
    setTelemetry({ status: 'processing' });

    try {
        const payload = { message: text, verbosity: currentVerbosity };
        if (sessionId) payload.session_id = sessionId;

        const res = await fetch('/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await res.json();

        if (data.session_id) {
            sessionId = data.session_id;
            el.sessionBadge.textContent = sessionId.substring(0, 8);
        }

        // Read inspector data from the separated _inspector key
        const inspector = data._inspector || {};

        if (data.status === 'pending_fields') {
            appendMessage('assistant', data.response);
            setTelemetry({
                status: 'pending',
                tool: inspector.tool_selected,
                confidence: inspector.confidence,
                missing: inspector.missing_fields?.join(', '),
                reasoning: inspector.reasoning,
                reasoningType: inspector.reasoning_type,
                coreIntent: inspector.core_intent,
            });
        } else if (data.status === 'completed') {
            // Parse markdown in the response
            appendMessage('assistant', marked.parse(data.response || ''), true);
            setTelemetry({
                status: 'completed',
                tool: inspector.tool_selected,
                confidence: inspector.confidence,
                endpoint: inspector.endpoint_called,
                raw: inspector.raw_response,
                reasoning: inspector.reasoning,
                reasoningType: inspector.reasoning_type,
                coreIntent: inspector.core_intent,
                criteria: inspector.evaluation_criteria,
                constraints: inspector.constraints,
            });
        } else {
            appendMessage('assistant', data.response || 'Something went wrong.');
            setTelemetry({ status: 'error' });
        }
    } catch (err) {
        console.error(err);
        appendMessage('assistant', 'Could not reach the server. Is the backend running?');
        setTelemetry({ status: 'error' });
    } finally {
        el.loadingOverlay.classList.add('hidden');
    }
}

// ── Message ─────────────────────────────────────────────────────────
function appendMessage(role, content, isHtml = false) {
    const div = document.createElement('div');
    div.classList.add('message', role);
    if (isHtml) div.innerHTML = content; else div.textContent = content;
    el.chatHistory.appendChild(div);
    requestAnimationFrame(() => { el.chatHistory.scrollTop = el.chatHistory.scrollHeight; });
}

// ── Telemetry ───────────────────────────────────────────────────────
function setTelemetry(o) {
    if (o.status) {
        const labels = { idle:'Idle', pending:'Awaiting input', processing:'Processing…', completed:'Done', error:'Error' };
        el.telStatus.innerHTML = `<i class="dot ${o.status}"></i>${labels[o.status]||o.status}`;
    }
    if (o.tool !== undefined) el.telTool.textContent = o.tool || 'None';
    if (o.confidence != null) {
        const p = Math.round(o.confidence * 100);
        const c = p >= 80 ? 'var(--success)' : p >= 50 ? 'var(--warning)' : 'var(--error)';
        el.telConfidence.innerHTML = `<span style="color:${c};font-weight:600">${p}%</span>`;
    }
    if (o.missing !== undefined) el.telMissing.textContent = o.missing || 'None';
    if (o.reasoning) el.telReasoning.textContent = o.reasoning;
    if (o.endpoint) el.telEndpoint.textContent = o.endpoint;
    if (o.raw) el.rawResponse.textContent = JSON.stringify(o.raw, null, 2);
}

// ── Reset ───────────────────────────────────────────────────────────
async function resetSession() {
    if (sessionId) {
        try { await fetch('/reset', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({session_id:sessionId}) }); } catch(e){}
    }
    sessionId = null;
    el.chatHistory.innerHTML = `
        <div class="welcome" id="welcome-card">
            <p class="welcome-hi">Hello there 👋</p>
            <h1 class="welcome-title">What would you like to know about your SAP projects?</h1>
            <p class="welcome-desc">Ask me anything — project details, team members, roles, elements, or block functions. I'll fetch the data and summarize it for you.</p>
        </div>`;
    el.sessionBadge.textContent = 'no session';
    setTelemetry({ status: 'idle' });
    el.telTool.textContent = 'None';
    el.telConfidence.innerHTML = '—';
    el.telMissing.textContent = 'None';
    el.telReasoning.textContent = 'Waiting for a query…';
    el.telEndpoint.textContent = '—';
    el.rawResponse.textContent = '{}';
}

el.userInput.focus();
