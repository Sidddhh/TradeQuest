import json
import re
from pathlib import Path
from random import choice
from difflib import SequenceMatcher, get_close_matches

_INTENTS_CACHE = None


def _load_intents() -> dict:
    global _INTENTS_CACHE
    if _INTENTS_CACHE is not None:
        return _INTENTS_CACHE
    intents_path = Path(__file__).resolve().parent.parent / 'chatbot_data' / 'intents.json'
    with open(intents_path, 'r', encoding='utf-8') as f:
        _INTENTS_CACHE = json.load(f)
    return _INTENTS_CACHE


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9\s/\-]", "", text.lower()).strip()


def get_chatbot_response(user_message: str) -> dict:
    intents = _load_intents().get('intents', [])
    text = _normalize(user_message or "")

    # Build a vocabulary from all patterns for lightweight typo correction
    vocab = set()
    for intent in intents:
        for p in intent.get('patterns', []):
            for tok in _normalize(p).split():
                if tok:
                    vocab.add(tok)

    def correct_typos(s: str) -> str:
        tokens = s.split()
        corrected = []
        for tok in tokens:
            if tok in vocab or len(tok) <= 2:
                corrected.append(tok)
                continue
            close = get_close_matches(tok, vocab, n=1, cutoff=0.8)
            corrected.append(close[0] if close else tok)
        return " ".join(corrected)

    text = correct_typos(text)

    def token_set(str_val: str) -> set:
        return set([t for t in str_val.split() if t])

    def similarity(a: str, b: str) -> float:
        return SequenceMatcher(None, a, b).ratio()

    # Score intents by multiple simple heuristics
    best_tag = None
    best_score = 0.0
    for intent in intents:
        patterns = intent.get('patterns', [])
        tag_score = 0.0
        for p in patterns:
            p_norm = _normalize(p)
            if not p_norm:
                continue
            # Exact or substring match gets a high base score
            if text == p_norm or p_norm in text or text in p_norm:
                tag_score = max(tag_score, 1.0)
            # Fuzzy similarity
            tag_score = max(tag_score, similarity(text, p_norm))
            # Token overlap score
            t_user = token_set(text)
            t_pat = token_set(p_norm)
            if t_pat:
                overlap = len(t_user & t_pat) / len(t_pat)
                tag_score = max(tag_score, 0.6 * overlap)
        if tag_score > best_score:
            best_score = tag_score
            best_tag = intent.get('tag')

    # Confidence threshold; if too low, fallback
    if not best_tag or best_score < 0.45:
        # Heuristic keyword mapping for finance terms to ensure formulas appear
        kw = f" {text} "  # pad for safe ' in ' checks
        keyword_map = [
            ([' p/e ', ' pe ', ' price to earnings ', ' pe ratio '], 'pe_ratio'),
            ([' d/e ', ' debt to equity ', ' de ratio '], 'debt_to_equity'),
            ([' p/b ', ' price to book ', ' pb ratio '], 'pb_ratio'),
            ([' roe ', ' return on equity '], 'roe'),
            ([' roce ', ' return on capital employed '], 'roce'),
            ([' eps ', ' earnings per share '], 'eps'),
            ([' dividend yield ', ' dividend '], 'dividend_yield')
        ]
        mapped = None
        for keys, tag in keyword_map:
            if any(k in kw for k in keys):
                mapped = tag
                break
        best_tag = mapped or 'fallback'

    # Optional formula map for finance intents
    formula_map = {
        'pe_ratio': 'P/E = Price per Share ÷ Earnings per Share',
        'debt_to_equity': 'D/E = Total Debt ÷ Shareholders\' Equity',
        'pb_ratio': 'P/B = Market Price per Share ÷ Book Value per Share',
        'roe': 'ROE = Net Income ÷ Shareholders\' Equity',
        'roce': 'ROCE = EBIT ÷ Capital Employed',
        'eps': 'EPS = Net Profit ÷ Number of Outstanding Shares',
        'dividend_yield': 'Dividend Yield = Annual Dividend per Share ÷ Price per Share'
    }

    example_map = {
        'pe_ratio': 'If price is ₹200 and EPS is ₹10, then P/E = 200 ÷ 10 = 20.',
        'debt_to_equity': 'If total debt is ₹300 crore and equity is ₹150 crore, D/E = 300 ÷ 150 = 2.',
        'pb_ratio': 'If price is ₹100 and book value per share is ₹50, P/B = 100 ÷ 50 = 2.',
        'roe': 'If net income is ₹50 crore and equity is ₹250 crore, ROE = 50 ÷ 250 = 20%.',
        'roce': 'If EBIT is ₹80 crore and capital employed is ₹400 crore, ROCE = 80 ÷ 400 = 20%.',
        'eps': 'If net profit is ₹100 crore and shares are 50 crore, EPS = 100 ÷ 50 = ₹2.',
        'dividend_yield': 'If annual dividend is ₹5 and price is ₹100, Dividend Yield = 5 ÷ 100 = 5%.'
    }

    # pick response
    reply_text = None
    for intent in intents:
        if intent.get('tag') == best_tag:
            responses = intent.get('responses', [])
            if responses:
                reply_text = choice(responses)
            break

    if not reply_text:
        reply_text = "I’m here to help with TradeQuest and stock market concepts."

    return {
        'reply': reply_text,
        'tag': best_tag,
        'formula': formula_map.get(best_tag),
        'example': example_map.get(best_tag)
    }


