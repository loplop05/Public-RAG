"""Deterministic callback scenarios used to capture pre-extraction behavior."""

import hashlib
import json
from pathlib import Path
from unittest.mock import patch


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def synthetic_retriever(cases):
    mapping = {case['question']: (index, case) for index, case in enumerate(cases)}
    calls = []
    def retrieve(question, k):
        calls.append((question, k))
        index, case = mapping[question]
        if not case.get('should_answer', True) or index % 5 == 0:
            return []
        terms = case['terms'][:-1] if index % 5 == 1 else case['terms']
        return [{'id': f'evidence-{index}', 'text': ' | '.join(terms), 'source': case['source'], 'chunk_index': index},
                {'id': f'noise-{index}', 'text': 'Unrelated material', 'source': 'noise.txt'}]
    return retrieve, calls


class MockGenerator:
    def __init__(self, cases):
        self.mapping = {case['question']: (index, case) for index, case in enumerate(cases)}
        self.calls = []
        self.attempts = {}
        self.metadata = {}

    def generate(self, question, context):
        self.calls.append((question, context))
        index, case = self.mapping[question]
        self.attempts[question] = self.attempts.get(question, 0) + 1
        if index == 1 and self.attempts[question] == 1:
            raise RuntimeError('429 mock rate limit')
        if index == 4:
            raise RuntimeError('mock provider failure')
        self.metadata = {'finish_reason': 'length' if index == 3 else 'stop', 'truncated': index == 3,
                         'attempts': 2 if index == 1 else 1}
        if not case.get('should_answer', True):
            return "I don't have enough information to answer this question." if index % 2 == 0 else 'Unsupported claim [S1].'
        terms = case['terms'][:-1] if index == 2 else case['terms']
        return ' | '.join(terms) + (' [S999].' if index == 5 else ' [S1].')

    def get_last_generation_metadata(self):
        return dict(self.metadata)


def full_reports(evaluation, directory):
    cases = evaluation.EVAL_CASES
    mapping = {case['question']: index for index, case in enumerate(cases)}
    def retrieve(question, k):
        index = mapping[question]
        return [] if index % 11 == 0 else [{'id': f'chunk-{index}', 'text': 'evidence', 'source': 'doc.txt'}]
    def context(chunks):
        return 'stable context ' + chunks[0]['id'], []
    cache = Path(directory) / 'answers.json'
    sleeps, reports, calls = [], [], []
    with patch.object(evaluation.time, 'sleep', side_effect=sleeps.append):
        for _ in range(2):
            generator = MockGenerator(cases)
            reports.append(evaluation.run_answer_evaluation(retrieve, context, generator.generate,
                           cache_path=cache, model='deterministic-test', delay=0.125, retries=2))
            calls.append(generator.calls)
    return {'reports': reports, 'sleeps': sleeps, 'calls': calls,
            'cache': json.loads(cache.read_text(encoding='utf-8'))}
