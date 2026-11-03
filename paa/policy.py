"""Workspace authority is configuration, never an attribute of imported data."""
import math

from .library import SourceError


DEFAULTS = {'allow_preview_to_agent': False, 'allow_paid_api': False,
            'query_online_default': False, 'budget_usd': 0,
            'maintenance_vectors': False, 'aesthetics': 'unanswered'}


def online_options(settings, requested=False):
    for name in ('allow_paid_api', 'query_online_default'):
        if name in settings and type(settings[name]) is not bool:
            raise SourceError(f'{name} 必须为布尔值。')
    if requested is None:
        requested = settings.get('query_online_default', False)
    if type(requested) is not bool:
        raise SourceError('allow_online 必须为布尔值。')
    budget = settings.get('budget_usd', 0)
    if budget is not None and (type(budget) not in (int, float) or not math.isfinite(budget) or budget < 0):
        raise SourceError('预算必须为非负数，明确无上限时才使用 null。')
    return {'allow_online': requested and settings.get('allow_paid_api') is True,
            'budget_usd': budget}


def imported_settings(existing, *, library, runtime, cards):
    # Preserve the receiver's policies, unknown settings and opt-in decisions.
    result = {**DEFAULTS, **existing, 'library': str(library),
              'index_dir': str(runtime), 'card_store': str(cards)}
    result.setdefault('embedding_model', 'voyage-multimodal-3.5')
    online_options(result)
    return result
