"""Answers the eight common questions from config, not from code.

Matching is keyword scoring over the aliases in config/agency.json. Anything
that scores zero is not guessed at: the pipeline asks one clarifying question
and then hands the conversation to a person.
"""
from __future__ import annotations

from .config import Config
from .nlu import normalize


def match(text: str, cfg: Config) -> dict | None:
    t = normalize(text)
    best_score = 0.0
    best = None
    for faq in cfg.faqs:
        hits = [normalize(a) for a in faq["aliases"] if normalize(a) in t]
        if not hits:
            continue
        # Longer alias match wins ties: "service charge" beats "charge".
        score = len(hits) + max(len(h) for h in hits) / 1000.0
        if score > best_score:
            best_score, best = score, faq
    return best


def answer(text: str, cfg: Config) -> tuple[str | None, str | None]:
    faq = match(text, cfg)
    if faq is None:
        return None, None
    return faq["id"], faq["answer"]
