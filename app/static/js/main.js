const chatBox   = document.getElementById('chat');
const chatForm  = document.getElementById('chatForm');
const msgInput  = document.getElementById('msgInput');
const sendBtn   = chatForm.querySelector('button');

// Aquí tomamos el usuario desde la interfaz (o default)
let currentUser = 'default';
(async function() {
    try {
        const res = await fetch('/api/me');
        if (!res.ok) throw new Error('No se pudo obtener el usuario');
        const data = await res.json();
        currentUser = data.user || 'default';
    } catch(e) {
        console.error("Error al cargar usuario:", e);
    }
})();

function addMsg(text, sender) {
    const div       = document.createElement('div');
    div.className   = 'msg ' + sender;
    div.textContent = text;
    chatBox.appendChild(div);
    div.scrollIntoView({ behavior: 'smooth', block: 'end' });
    return div;
}

function addTyping() {
    const div       = document.createElement('div');
    div.id          = 'typing';
    div.className   = 'msg assistant typing';
    div.innerHTML   = 'coco está escribiendo<span class="dots"></span>';
    chatBox.appendChild(div);
    div.scrollIntoView({ behavior: 'smooth', block: 'end' });
    return div;
}

function removeTyping() {
    const t = document.getElementById('typing');
    if (t) t.remove();
}

async function sendMessage() {
    const msg = msgInput.value.trim();
    if (!msg) return;

    addMsg(msg, 'user');
    msgInput.value = '';
    sendBtn.disabled = true;
    removeTyping();
    const typingEl = addTyping();

    try {
        const res = await fetch('/api/chat', {
            method : 'POST',
            headers: { 'Content-Type': 'application/json' },
            body   : JSON.stringify({ msg, user: currentUser })
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}: ${res.statusText}`);
        const data = await res.json();
        removeTyping();
        addMsg(data.reply, 'assistant');
    } catch (err) {
        removeTyping();
        addMsg(`[Error: ${err.message}]`, 'assistant');
    } finally {
        sendBtn.disabled = false;
        msgInput.focus();
    }
}

chatForm.addEventListener('submit', e => {
    e.preventDefault();
    sendMessage();
});

msgInput.addEventListener('keydown', e => {
    if (e.ctrlKey && e.key === 'Enter') sendMessage();
});
