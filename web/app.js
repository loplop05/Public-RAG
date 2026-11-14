const form = document.querySelector('#ask-form');
const question = document.querySelector('#question');
const button = document.querySelector('#ask-button');
const status = document.querySelector('#status');
const result = document.querySelector('#result');
const evidenceCard = document.querySelector('#evidence-card');
const evaluateButton = document.querySelector('#evaluate-button');

evaluateButton.addEventListener('click', async () => {
  evaluateButton.disabled = true;
  evaluateButton.textContent = 'Evaluating...';
  try {
    const response = await fetch('/api/evaluate');
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Evaluation failed');
    renderEvaluation(data);
  } catch (error) {
    status.textContent = error.message;
    status.className = 'status error';
  } finally {
    evaluateButton.disabled = false;
    evaluateButton.textContent = 'Run retrieval evaluation';
  }
});

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const value = question.value.trim();
  if (!value) return;
  button.disabled = true;
  status.textContent = 'Searching documents...';
  status.className = 'status';
  try {
    const response = await fetch('/api/ask', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({question: value}) });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Request failed');
    render(data);
    status.textContent = 'Complete';
  } catch (error) {
    status.textContent = error.message;
    status.className = 'status error';
  } finally { button.disabled = false; }
});

function render(data) {
  result.classList.remove('hidden'); evidenceCard.classList.remove('hidden');
  document.querySelector('#answer').textContent = data.answer;
  document.querySelector('#answer-time').textContent = `${data.evidence.length} chunks used`;
  document.querySelector('#evidence-count').textContent = 'Inspect the retrieved context';
  document.querySelector('#references').innerHTML = data.sources.map(source => `<div class="reference"><strong>[${source.id}]</strong> ${escapeHtml(source.source)} · chunk ${source.chunk_index}</div>`).join('');
  document.querySelector('#evidence').innerHTML = data.evidence.map((item, i) => `<details class="evidence" ${i === 0 ? 'open' : ''}><summary>[${item.id}] ${escapeHtml(item.source)}</summary><div class="meta">Distance: ${item.distance.toFixed(4)} · Chunk: ${item.chunk_index}</div><p>${escapeHtml(item.text)}</p></details>`).join('');
}
function renderEvaluation(data) {
  document.querySelector('#evaluation-card').classList.remove('hidden');
  document.querySelector('#evaluation-summary').textContent = `${data.passed}/${data.total} questions passed`;
  document.querySelector('#evaluation-metrics').innerHTML = `<div class="metric"><strong>${(data.hit_rate * 100).toFixed(0)}%</strong><span>Hit rate@${data.k}</span></div><div class="metric"><strong>${data.mean_reciprocal_rank.toFixed(3)}</strong><span>Mean reciprocal rank</span></div>`;
  document.querySelector('#evaluation-results').innerHTML = data.results.map(item => `<div class="evaluation-row"><span>${escapeHtml(item.question)}</span><span class="${item.passed ? 'pass' : 'fail'}">${item.passed ? 'PASS' : 'FAIL'} · rank ${item.rank || '-'}</span></div>`).join('');
}
function escapeHtml(value) { return String(value).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#039;'}[char])); }
