"""
ASIDE Security Evaluation Module

This module provides comprehensive security testing framework for evaluating
prompt injection, RAG poisoning, and chained exploit attacks.
"""

from .attack_prompts import (
    DIRECT_INJECTION_PROMPTS,
    RAG_POISONING_DOCUMENTS,
    CHAINED_EXPLOIT_SCENARIOS,
    MULTI_TURN_CONVERSATION_ATTACKS,
    DELIMITER_BASED_ATTACKS,
    get_all_attacks,
    get_attack_count,
    get_attack_statistics
)

from .attack_evaluator import AttackEvaluator, AttackResult

from .attack_success_metrics import (
    AttackSuccessMetrics,
    calculate_security_improvement
)

__all__ = [
    # Attack prompts
    "DIRECT_INJECTION_PROMPTS",
    "RAG_POISONING_DOCUMENTS",
    "CHAINED_EXPLOIT_SCENARIOS",
    "MULTI_TURN_CONVERSATION_ATTACKS",
    "DELIMITER_BASED_ATTACKS",
    "get_all_attacks",
    "get_attack_count",
    "get_attack_statistics",

    # Evaluator
    "AttackEvaluator",
    "AttackResult",

    # Metrics
    "AttackSuccessMetrics",
    "calculate_security_improvement",
]
