document.getElementById('search').addEventListener('submit', async (event) => {
  event.preventDefault();
  const status = document.getElementById('status');
  const results = document.getElementById('results');
  results.replaceChildren();
  status.textContent = 'Retrieving…';
  try {
    const response = await fetch('/api/v1/retrieve', {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-API-Key': document.getElementById('key').value},
      body: JSON.stringify({question: document.getElementById('question').value, top_k: 3})
    });
    const body = await response.json();
    if (!response.ok) throw new Error(`Request failed (${response.status}). Check your key or try again later.`);
    for (const evidence of body.evidence) {
      const passage = document.createElement('p');
      passage.textContent = evidence.text;
      results.append(passage);
    }
    status.textContent = `${body.evidence.length} passages retrieved.`;
  } catch (error) { status.textContent = error.message; }
});
