"""Condition coverage and explicit alternatives for current library text.

Adapted from the retrieval method in the author's local PAA implementation;
no library statistics, preference data or private evaluation results are bundled.
"""
from __future__ import annotations

import math
import re
import unicodedata


def fold(text):
    return unicodedata.normalize('NFKC', text or '').casefold()


def split_query(query):
    keep, exclude = [], []
    for word in (query or '').split():
        normalized = fold(word)
        if len(normalized) > 1 and normalized.startswith('-'):
            exclude.append(normalized[1:])
        else:
            keep.append(word)
    return ' '.join(keep), list(dict.fromkeys(exclude))


def pattern(concept):
    parts = []
    for form in concept.split('|'):
        if not form:
            continue
        value = re.escape(form)
        if form[0].isascii() and form[0].isalnum():
            value = '(?<![a-z0-9])' + value
        if form[-1].isascii() and form[-1].isalnum():
            value += '(?![a-z0-9])'
        parts.append(value)
    if not parts:
        raise ValueError('检索条件不能为空。')
    return re.compile('|'.join(parts))


def rank(query, texts):
    """Explicit space-separated conditions; coverage first, repetition second.

    Unlike the private implementation this deliberately does not learn word
    segmentation from an author's corpus. Agents should separate conditions
    and can supply alternatives with |. Matching is not visual verification.
    """
    terms = list(dict.fromkeys(word for word in fold(query).split() if word))
    patterns = [pattern(term) for term in terms]
    normalized = {item: fold(text) for item, text in texts.items()}
    counts = {item: [len(p.findall(text)) for p in patterns] for item, text in normalized.items()}
    n = len(texts) or 1
    df = [sum(bool(hits[k]) for hits in counts.values()) for k in range(len(terms))]
    matches = {}
    for item, hits in counts.items():
        covered = [term for term, count in zip(terms, hits) if count]
        if terms and not covered:
            continue
        score = sum(math.log(1 + (n - df[k] + 0.5) / (df[k] + 0.5)) * count / (count + 1.2)
                    for k, count in enumerate(hits) if count)
        matches[item] = {'coverage': len(covered), 'score': score,
                         'missing': [term for term, count in zip(terms, hits) if not count]}
    return terms, matches
