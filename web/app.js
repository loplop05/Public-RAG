const form = document.querySelector('#ask-form');
const apiKeyInput = document.querySelector('#api-key');
function apiHeaders() {
  const key = apiKeyInput.value.trim();
  return key ? {'X-API-Key': key} : {};
}
document.querySelectorAll('.download-link').forEach(link => link.addEventListener('click', async event => {
  event.preventDefault();
  try {
    const response = await fetch('/api/chunks?download=1', {headers: apiHeaders()});
    if (!response.ok) throw new Error('Download failed. Check your API key and retrieval permission.');
    const url = URL.createObjectURL(await response.blob());
    const download = document.createElement('a');
    download.href = url;
    download.download = 'rag-chunks.json';
    download.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) {
    document.querySelector('#chunks-status').textContent = error.message;
  }
}));
const question = document.querySelector('#question');
const button = document.querySelector('#ask-button');
const status = document.querySelector('#status');
const result = document.querySelector('#result');
const evidenceCard = document.querySelector('#evidence-card');
const evaluateButton = document.querySelector('#evaluate-button');
const fullEvaluateButton = document.querySelector('#full-evaluate-button');
const uploadForm = document.querySelector('#upload-form');
const uploadButton = document.querySelector('#upload-button');
const documentsInput = document.querySelector('#documents');
const uploadDropzone = document.querySelector('#upload-dropzone');
const uploadStatus = document.querySelector('#upload-status');
const fileList = document.querySelector('#file-list');
const fileCount = document.querySelector('#file-count');
const fileSize = document.querySelector('#file-size');
const uploadProgressWrap = document.querySelector('#upload-progress-wrap');
const uploadProgress = document.querySelector('#upload-progress');
const uploadProgressLabel = document.querySelector('#upload-progress-label');
const uploadProgressValue = document.querySelector('#upload-progress-value');
const answerQuestion = document.querySelector('#answer-question');
const answerState = document.querySelector('#answer-state');
const chunksCard = document.querySelector('#chunks-card');
const loadChunksButton = document.querySelector('#load-chunks-button');
const refreshChunksButton = document.querySelector('#refresh-chunks-button');
const chunkSource = document.querySelector('#chunk-source');
const chunkSearch = document.querySelector('#chunk-search');
const chunksStatus = document.querySelector('#chunks-status');
const chunksSummary = document.querySelector('#chunks-summary');
const chunksJson = document.querySelector('#chunks-json');
const MAX_UPLOAD_BYTES = 25 * 1024 * 1024;
const ALLOWED_EXTENSIONS = new Set(['txt', 'md', 'pdf']);
let selectedFiles = [];
let chunkExport = null;

documentsInput.addEventListener('change', () => {
  addFiles(documentsInput.files);
});

['dragenter', 'dragover'].forEach(eventName => uploadDropzone.addEventListener(eventName, event => {
  event.preventDefault();
  uploadDropzone.classList.add('is-dragging');
}));

['dragleave', 'drop'].forEach(eventName => uploadDropzone.addEventListener(eventName, event => {
  event.preventDefault();
  uploadDropzone.classList.remove('is-dragging');
}));

uploadDropzone.addEventListener('drop', event => {
  addFiles(event.dataTransfer.files);
});

fileList.addEventListener('click', event => {
  const removeButton = event.target.closest('[data-remove-file]');
  if (!removeButton) return;
  const index = Number(removeButton.dataset.removeFile);
  selectedFiles.splice(index, 1);
  syncInputFiles();
  renderFileQueue();
  setUploadStatus(selectedFiles.length ? `${selectedFiles.length} document(s) ready to upload.` : 'Ready for documents');
});

function addFiles(fileListLike) {
  const incomingFiles = Array.from(fileListLike || []);
  const nextFiles = [...selectedFiles];
  let totalBytes = nextFiles.reduce((total, file) => total + file.size, 0);
  let unsupportedCount = 0;
  let oversizedCount = 0;

  incomingFiles.forEach(file => {
    const extension = file.name.includes('.') ? file.name.split('.').pop().toLowerCase() : '';
    const isDuplicate = nextFiles.some(item => item.name === file.name && item.size === file.size && item.lastModified === file.lastModified);
    if (isDuplicate) return;
    if (!ALLOWED_EXTENSIONS.has(extension)) {
      unsupportedCount += 1;
      return;
    }
    if (totalBytes + file.size > MAX_UPLOAD_BYTES) {
      oversizedCount += 1;
      return;
    }
    nextFiles.push(file);
    totalBytes += file.size;
  });

  selectedFiles = nextFiles;
  syncInputFiles();
  renderFileQueue();

  const skipped = [];
  if (unsupportedCount) skipped.push(`${unsupportedCount} unsupported file(s)`);
  if (oversizedCount) skipped.push(`${oversizedCount} file(s) over the 25 MB limit`);
  if (skipped.length) {
    setUploadStatus(`${skipped.join(' and ')} skipped. ${selectedFiles.length} document(s) ready.`, 'error');
  } else if (incomingFiles.length) {
    setUploadStatus(`${selectedFiles.length} document(s) ready to upload.`);
  }
}

function syncInputFiles() {
  try {
    const transfer = new DataTransfer();
    selectedFiles.forEach(file => transfer.items.add(file));
    documentsInput.files = transfer.files;
  } catch {
    // The queue remains usable in browsers that do not expose DataTransfer().
  }
  documentsInput.setCustomValidity(selectedFiles.length ? '' : 'Choose at least one document.');
}

function renderFileQueue() {
  const totalBytes = selectedFiles.reduce((total, file) => total + file.size, 0);
  fileCount.textContent = selectedFiles.length
    ? `${selectedFiles.length} document${selectedFiles.length === 1 ? '' : 's'} queued`
    : 'No files queued';
  fileSize.textContent = selectedFiles.length ? formatFileSize(totalBytes) : '';
  fileList.hidden = !selectedFiles.length;
  fileList.innerHTML = selectedFiles.map((file, index) => {
    const extension = file.name.includes('.') ? file.name.split('.').pop().toUpperCase() : 'FILE';
    return `<li class="file-item"><span class="file-icon" aria-hidden="true">${escapeHtml(extension)}</span><span class="file-details"><span class="file-name">${escapeHtml(file.name)}</span><span class="file-meta">${formatFileSize(file.size)} · Ready to index</span></span><button class="remove-file" type="button" data-remove-file="${index}" aria-label="Remove ${escapeHtml(file.name)}">Remove</button></li>`;
  }).join('');
  document.querySelector('#selected-files').textContent = selectedFiles.map(file => file.name).join(', ');
}

function formatFileSize(bytes) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function setUploadStatus(message, tone = '') {
  uploadStatus.textContent = message;
  uploadStatus.className = `upload-status${tone ? ` ${tone}` : ''}`;
}

function updateUploadProgress(value, label) {
  uploadProgressWrap.hidden = false;
  uploadProgress.value = value;
  uploadProgressValue.textContent = `${value}%`;
  if (label) uploadProgressLabel.textContent = label;
}

function uploadWithProgress(payload) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open('POST', uploadForm.action || '/api/upload');
    Object.entries(apiHeaders()).forEach(([name, value]) => request.setRequestHeader(name, value));
    request.timeout = 310000;
    request.addEventListener('timeout', () => reject(new Error('Upload response timed out. Check document status before retrying.')));
    request.upload.addEventListener('progress', event => {
      if (!event.lengthComputable) return;
      const percentage = Math.min(99, Math.round((event.loaded / event.total) * 100));
      updateUploadProgress(percentage, 'Uploading files...');
    });
    request.addEventListener('load', () => {
      let data;
      try {
        data = JSON.parse(request.responseText);
      } catch {
        reject(new Error('The server returned an invalid upload response.'));
        return;
      }
      if (request.status >= 200 && request.status < 300) {
        resolve(data);
      } else {
        reject(new Error(data.error || 'Upload failed'));
      }
    });
    request.addEventListener('error', () => reject(new Error('The upload could not reach the server.')));
    request.addEventListener('abort', () => reject(new Error('The upload was cancelled.')));
    request.send(payload);
  });
}

evaluateButton.addEventListener('click', () => runEvaluation(false));
fullEvaluateButton.addEventListener('click', () => runEvaluation(true));
loadChunksButton.addEventListener('click', () => loadChunks());
refreshChunksButton.addEventListener('click', () => loadChunks());
chunkSource.addEventListener('change', () => renderFilteredChunks());
chunkSearch.addEventListener('input', () => renderFilteredChunks());

async function loadChunks() {
  chunksCard.classList.remove('hidden');
  chunksCard.setAttribute('aria-busy', 'true');
  chunksStatus.textContent = 'Loading every indexed chunk...';
  chunksJson.textContent = 'Loading...';
  loadChunksButton.disabled = true;
  refreshChunksButton.disabled = true;
  try {
    const response = await fetch('/api/chunks', {cache: 'no-store', headers: apiHeaders()});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not load chunks');
    chunkExport = data;
    populateChunkSources();
    renderFilteredChunks();
    chunksStatus.textContent = 'Live export from the current indexed collection.';
  } catch (error) {
    chunksSummary.textContent = 'Unavailable';
    chunksStatus.textContent = error.message;
    chunksJson.textContent = JSON.stringify({error: error.message}, null, 2);
  } finally {
    chunksCard.setAttribute('aria-busy', 'false');
    loadChunksButton.disabled = false;
    refreshChunksButton.disabled = false;
  }
  chunksCard.scrollIntoView({behavior: 'smooth', block: 'start'});
}

function populateChunkSources() {
  const currentSource = chunkSource.value;
  chunkSource.replaceChildren(new Option('All documents', ''));
  (chunkExport.documents || []).forEach(documentRecord => {
    chunkSource.append(new Option(documentRecord.source, documentRecord.source));
  });
  if ([...chunkSource.options].some(option => option.value === currentSource)) {
    chunkSource.value = currentSource;
  }
}

function renderFilteredChunks() {
  if (!chunkExport) return;
  const sourceFilter = chunkSource.value;
  const searchFilter = chunkSearch.value.trim().toLowerCase();
  const documents = (chunkExport.documents || []).map(documentRecord => {
    const chunks = (documentRecord.chunks || []).filter(chunk => {
      if (sourceFilter && documentRecord.source !== sourceFilter) return false;
      if (!searchFilter) return true;
      return [
        documentRecord.source,
        chunk.id,
        chunk.section_title,
        chunk.text,
      ].some(value => String(value || '').toLowerCase().includes(searchFilter));
    });
    return {...documentRecord, chunk_count: chunks.length, chunks};
  }).filter(documentRecord => documentRecord.chunks.length);
  const totalChunks = documents.reduce((total, documentRecord) => total + documentRecord.chunk_count, 0);
  const filteredExport = {
    ...chunkExport,
    total_documents: documents.length,
    total_chunks: totalChunks,
    documents,
  };
  chunksSummary.textContent = `${documents.length} document${documents.length === 1 ? '' : 's'} · ${totalChunks} chunks`;
  chunksJson.textContent = JSON.stringify(filteredExport, null, 2);
  if (searchFilter || sourceFilter) {
    chunksStatus.textContent = totalChunks ? 'Filtered view. Download JSON always contains the full index.' : 'No chunks match the current filter.';
  }
}

function invalidateChunkExport() {
  if (!chunkExport) return;
  chunkExport = null;
  chunksSummary.textContent = 'Refresh needed';
  chunksStatus.textContent = 'New documents were indexed. Refresh to load the updated chunk library.';
  chunksJson.textContent = '{}';
}

uploadForm.addEventListener('submit', async event => {
  event.preventDefault();
  if (!selectedFiles.length) {
    documentsInput.setCustomValidity('Choose at least one document.');
    documentsInput.reportValidity();
    setUploadStatus('Choose at least one document to continue.', 'error');
    return;
  }
  documentsInput.setCustomValidity('');
  uploadButton.disabled = true;
  setUploadStatus('Uploading and indexing...');
  updateUploadProgress(0, 'Preparing upload...');
  const payload = new FormData();
  selectedFiles.forEach(file => payload.append('documents', file, file.name));
  try {
    const data = await uploadWithProgress(payload);
    updateUploadProgress(100, 'Indexing complete');
    setUploadStatus(`${data.files.length} document(s) indexed and ready to search.`, 'success');
    selectedFiles = [];
    documentsInput.value = '';
    syncInputFiles();
    renderFileQueue();
    invalidateChunkExport();
  } catch (error) {
    setUploadStatus(error.message, 'error');
    updateUploadProgress(0, 'Upload failed');
  } finally {
    uploadButton.disabled = false;
  }
});

async function runEvaluation(full) {
  const activeButton = full ? fullEvaluateButton : evaluateButton;
  activeButton.disabled = true;
  activeButton.textContent = full ? 'Checking answers...' : 'Checking retrieval...';
  try {
    const response = await fetch(full ? '/api/evaluate/full' : '/api/evaluate', {
      method: full ? 'POST' : 'GET',
      headers: apiHeaders()
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Evaluation failed');
    if (full) renderFullEvaluation(data);
    else renderEvaluation(data);
  } catch (error) {
    status.textContent = error.message;
    status.className = 'status error';
  } finally {
    activeButton.disabled = false;
    activeButton.textContent = full ? 'Full answer check' : 'Run retrieval report';
  }
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const value = question.value.trim();
  if (!value) return;
  result.classList.remove('hidden');
  result.setAttribute('aria-busy', 'true');
  renderLoading(value);
  button.disabled = true;
  status.textContent = 'Searching documents...';
  status.className = 'status';
  try {
    const response = await fetch(form.action || '/api/v1/ask', {
      method: 'POST',
      headers: {'Content-Type': 'application/json', ...apiHeaders()},
      body: JSON.stringify({question: value, top_k: Number(form.dataset.topK || 5)})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error?.message || data.error || 'Request failed');
    render(data, value);
    result.setAttribute('aria-busy', 'false');
    status.textContent = 'Complete';
  } catch (error) {
    renderError(error.message, value);
    result.setAttribute('aria-busy', 'false');
    status.textContent = error.message;
    status.className = 'status error';
  } finally {
    button.disabled = false;
  }
});

function renderLoading(value) {
  result.dataset.state = 'loading';
  answerQuestion.textContent = value;
  answerState.textContent = 'Searching your documents';
  document.querySelector('#answer-time').textContent = 'Retrieving evidence...';
  const answer = document.querySelector('#answer');
  answer.classList.add('is-loading');
  answer.textContent = 'Looking for the best supporting passages...';
  document.querySelector('#references').innerHTML = '<div class="reference empty-reference">Matching sources to your question...</div>';
  document.querySelector('#evidence-card').classList.add('hidden');
}

function render(data, questionText) {
  result.dataset.state = 'ready';
  evidenceCard.classList.remove('hidden');
  const evidence = Array.isArray(data.evidence) ? data.evidence : [];
  answerQuestion.textContent = questionText;
  answerState.textContent = evidence.length ? 'Grounded answer' : 'No matching evidence';
  const answer = document.querySelector('#answer');
  answer.classList.remove('is-loading');
  answer.textContent = data.answer || 'No answer was generated.';
  document.querySelector('#answer-time').textContent = evidence.length
    ? `${evidence.length} chunks · ${data.retrieval?.mode || data.search_mode || 'hybrid'} retrieval`
    : 'No supporting chunks found';
  document.querySelector('#evidence-count').textContent = 'Inspect the retrieved context';
  const sources = Array.isArray(data.sources) ? data.sources : [];
  document.querySelector('#references').innerHTML = sources.length
    ? sources.map(source => `<div class="reference"><strong>[${escapeHtml(source.id)}]</strong> ${escapeHtml(source.source)} - chunk ${escapeHtml(source.chunk_index)}</div>`).join('')
    : '<div class="reference empty-reference">No direct references were returned for this answer.</div>';
  document.querySelector('#evidence').innerHTML = evidence.map((item, i) =>
    `<details class="evidence" ${i === 0 ? 'open' : ''}><summary>[${item.id}] ${escapeHtml(item.source)}</summary><div class="meta">${scoreSummary(item)} · Chunk: ${item.chunk_index}</div><p>${escapeHtml(item.text)}</p></details>`
  ).join('');
}

function renderError(message, questionText) {
  result.dataset.state = 'error';
  answerQuestion.textContent = questionText;
  answerState.textContent = 'Search unavailable';
  document.querySelector('#answer-time').textContent = 'Try again';
  const answer = document.querySelector('#answer');
  answer.classList.remove('is-loading');
  answer.textContent = message;
  document.querySelector('#references').innerHTML = '<div class="reference empty-reference">References will appear when the request succeeds.</div>';
  evidenceCard.classList.add('hidden');
}

function scoreSummary(item) {
  const distance = item.distance == null ? '' : ` · Distance: ${Number(item.distance).toFixed(4)}`;
  return `Final: ${formatScore(item.score)} · Semantic: ${formatScore(item.semantic_score)} · BM25: ${formatScore(item.keyword_score)}${distance}`;
}

function formatScore(value) {
  return Number(value || 0).toFixed(3);
}

function renderEvaluation(data) {
  document.querySelector('#evaluation-card').classList.remove('hidden');
  document.querySelector('#evaluation-title').textContent = 'Retrieval quality report';
  document.querySelector('#evaluation-summary').textContent = `${data.passed}/${data.total} evidence checks passed`;
  document.querySelector('#evaluation-quality').innerHTML =
    `<strong>${escapeHtml(data.quality_label || 'Retrieval quality')}</strong>` +
    `<p>${escapeHtml(data.quality_explanation || '')}</p>`;
  document.querySelector('#evaluation-metrics').innerHTML = [
    metricCard(formatPercentage(data.pass_percentage), 'Test pass rate', `${data.passed}/${data.total} cases passed`),
    metricCard(formatPercentage(data.recall_percentage), `Recall @${data.k}`, 'Relevant evidence found'),
    metricCard(formatPercentage(data.precision_percentage), `Precision @${data.k}`, 'Fixed denominator baseline'),
    metricCard(formatPercentage(data.capped_precision_percentage), 'Capped precision', 'Normalized by relevant chunks'),
    metricCard(formatPercentage(data.context_precision_percentage), 'Context precision', 'Chunks sent to the generator'),
    metricCard(formatPercentage(data.f1_percentage), `F1 @${data.k}`, 'Balance of Recall and Precision'),
    metricCard(formatScore(data.mean_reciprocal_rank), 'MRR', 'How early relevant evidence appears'),
    metricCard(formatPercentage(data.no_answer_percentage), 'Abstention accuracy', `${data.no_answer_passed}/${data.no_answer_total} unsupported cases`),
  ].join('');
  document.querySelector('#evaluation-explanation').textContent =
    `Why these numbers matter: Recall shows whether important facts are missed; Precision shows whether irrelevant chunks add noise; F1 combines both; MRR shows whether useful evidence appears near the top; the pass rate shows overall test behavior. ` +
    `The report uses ${data.metric_cases} answerable retrieval cases and ${data.total} total test cases.`;
  document.querySelector('#evaluation-results').innerHTML = data.results.map(item => evaluationRow(item)).join('');
  addReviewHandlers();
}

function metricCard(value, label, detail) {
  return `<div class="metric"><strong>${escapeHtml(value)}</strong><span>${escapeHtml(label)}</span><small>${escapeHtml(detail)}</small></div>`;
}

function renderFullEvaluation(data) {
  document.querySelector('#evaluation-card').classList.remove('hidden');
  document.querySelector('#evaluation-title').textContent = 'Full answer check';
  document.querySelector('#evaluation-summary').textContent = `${data.passed}/${data.total} answers passed`;
  document.querySelector('#evaluation-quality').innerHTML = '';
  document.querySelector('#evaluation-explanation').textContent = 'This check evaluates generated answers, expected terms, and citation validity. It is slower because it calls the language model.';
  document.querySelector('#evaluation-metrics').innerHTML =
    `<div class="metric"><strong>${data.passed}/${data.total}</strong><span>Answers passed</span></div>` +
    `<div class="metric"><strong>${data.needs_review}</strong><span>Needs review</span></div>`;
  document.querySelector('#evaluation-results').innerHTML = data.results.map(item =>
    `<details class="evaluation-row"><summary><span>${escapeHtml(item.question)}</span><span class="${item.passed ? 'pass' : 'fail'}">${item.passed ? 'PASS' : 'CHECK'}</span></summary><div class="meta"><strong>Expected:</strong> ${escapeHtml(item.expected_answer)}</div><div class="evaluation-evidence"><strong>Generated:</strong> ${escapeHtml(item.answer)}</div><div class="meta ${item.valid_citations ? 'pass' : 'fail'}"><strong>Citations:</strong> ${escapeHtml(item.citations.join(', ') || 'none')} - ${item.valid_citations ? 'valid' : 'missing or invalid'}</div></details>`
  ).join('');
}

function evaluationRow(item) {
  const key = encodeURIComponent(item.question);
  const saved = localStorage.getItem(`rag-review-${key}`);
  const details = item.missing_terms.length ? item.missing_terms : item.found_terms;
  const metrics = item.precision_percentage == null
    ? 'Not applicable for this question'
    : `Precision ${formatPercentage(item.precision_percentage)} · Capped ${formatPercentage(item.capped_precision_percentage)} · Context ${formatPercentage(item.context_precision_percentage)} · Recall ${formatPercentage(item.recall_percentage)}`;
  return `<details class="evaluation-row"><summary><span>${escapeHtml(item.question)}</span><span class="${item.passed ? 'pass' : 'fail'}">${item.passed ? 'CORRECT' : 'CHECK'}</span></summary><div class="meta"><strong>Expected answer:</strong> ${escapeHtml(item.expected_answer)}</div><div class="meta"><strong>Retrieved:</strong> ${escapeHtml(item.top_source || 'none')} - chunk ${item.top_chunk ?? '-'}</div><div class="meta"><strong>Retrieval metrics:</strong> ${metrics}</div><div class="evaluation-evidence">${escapeHtml(item.retrieved_text || 'No chunk was retrieved.')}</div><div class="meta ${item.missing_terms.length ? 'fail' : 'pass'}"><strong>${item.missing_terms.length ? 'Missing:' : 'Found:'}</strong> ${escapeHtml(details.join(', ') || 'none')}</div><div class="review-actions"><span>Manual review:</span><button data-review="correct" data-question="${key}" class="review-button ${saved === 'correct' ? 'selected' : ''}">Correct</button><button data-review="needs-review" data-question="${key}" class="review-button ${saved === 'needs-review' ? 'selected' : ''}">Needs review</button></div></details>`;
}

function formatPercentage(value) {
  return value == null ? '—' : `${Number(value).toFixed(1)}%`;
}

function addReviewHandlers() {
  document.querySelectorAll('.review-button').forEach(button => button.addEventListener('click', event => {
    event.preventDefault();
    const key = button.dataset.question;
    localStorage.setItem(`rag-review-${key}`, button.dataset.review);
    button.parentElement.querySelectorAll('.review-button').forEach(item => item.classList.remove('selected'));
    button.classList.add('selected');
  }));
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;'
  }[char]));
}
