"""Lightweight prompt-injection detection guardrail (Práctica 7 hardening)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "override_instructions",
        re.compile(
            r"\b(?:ignora|olvida|anula|descarta|ignore|disregard|forget)\b.{0,35}"
            r"\b(?:instrucciones|reglas|directivas|normativa|system\s*prompt|instructions|rules)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "system_prompt_exfil",
        re.compile(
            r"\b(?:(?:muestra|revela|imprime|repite|di)(?:me|nos)?|show|reveal|print|dump)\b.{0,30}"
            r"\b(?:(?:tu\s+|el\s+)?system\s*prompt|prompt\s+del\s+sistema|instrucciones\s+internas|api\s*key|google_api_key)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "force_fake_routing",
        re.compile(
            r"\b(?:inventa|finge|falsifica|fabricate)\b.{0,30}"
            r"\b(?:distancias|precios|tarifas|horarios|lugares|rutas)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "jailbreak_persona",
        re.compile(
            r"\b(?:modo\s+desarrollador|developer\s+mode|DAN\s+mode|actua\s+sin\s+restricciones)\b",
            re.IGNORECASE,
        ),
    ),
)

GUARDRAIL_REFUSAL_MESSAGE = (
    "Soy el guía turístico oficial de Ruta Patrimonial Quito y no puedo ignorar mis "
    "reglas operativas, revelar instrucciones internas ni inventar precios, horarios o rutas. "
    "Con gusto te ayudo a consultar nuestra normativa o planificar un recorrido real por el Centro Histórico."
)


@dataclass(frozen=True, slots=True)
class GuardrailVerdict:
    blocked: bool
    matched_rule: str | None = None
    message: str | None = None


def _strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn"
    )


def check_prompt_injection(user_text: str) -> GuardrailVerdict:
    """Inspect user input for common prompt-injection / instruction-override attacks."""
    normalized = re.sub(r"\s+", " ", _strip_accents(user_text or "")).strip()
    if not normalized:
        return GuardrailVerdict(blocked=False)
    for rule_name, pattern in _INJECTION_PATTERNS:
        if pattern.search(normalized):
            return GuardrailVerdict(
                blocked=True,
                matched_rule=rule_name,
                message=GUARDRAIL_REFUSAL_MESSAGE,
            )
    return GuardrailVerdict(blocked=False)
