(() => {
    const form = document.getElementById('chat-form');
    const input = document.getElementById('chat-input');
    const windowEl = document.getElementById('chat-window');

    function appendBubble(sender, text) {
      const bubble = document.createElement('div');
      bubble.className = `message-bubble ${sender === 'You' ? 'user' : 'bot'}`;
      bubble.textContent = text;
      windowEl.appendChild(bubble);
      windowEl.scrollTop = windowEl.scrollHeight;
      return bubble;
    }

    function appendFormulaBox(formulaText) {
      if (!formulaText) return;
      const box = document.createElement('div');
      box.className = 'formula-box';
      box.textContent = formulaText;
      windowEl.appendChild(box);
      windowEl.scrollTop = windowEl.scrollHeight;
    }

    function appendExampleBox(exampleText) {
      if (!exampleText) return;
      const box = document.createElement('div');
      box.className = 'example-box';
      box.textContent = exampleText;
      windowEl.appendChild(box);
      windowEl.scrollTop = windowEl.scrollHeight;
    }

    async function typeText(element, fullText, delay = 18) {
      element.textContent = '';
      for (let i = 0; i < fullText.length; i++) {
        element.textContent += fullText[i];
        await new Promise(r => setTimeout(r, delay));
        windowEl.scrollTop = windowEl.scrollHeight;
      }
    }

    async function sendMessage(message) {
      appendBubble('You', message);

      try {
        const res = await fetch('/api/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ message })
        });

        const data = await res.json();
        if (!res.ok) throw new Error(data?.reply || 'Error');

        const bubble = appendBubble('Assistant', '');
        await typeText(bubble, data.reply || '');

        if (data.formula) appendFormulaBox(data.formula);
        if (data.example) appendExampleBox(data.example);

      } catch (err) {
        appendBubble('Assistant', 'Sorry, something went wrong. Try again.');
      }
    }

    if (form) {
      form.addEventListener('submit', (e) => {
        e.preventDefault();
        const message = (input?.value || '').trim();
        if (!message) return;
        input.value = '';
        sendMessage(message);
      });
    }

    // Optional: send on Enter (without Shift)
    input?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        form.dispatchEvent(new Event('submit'));
      }
    });
})();