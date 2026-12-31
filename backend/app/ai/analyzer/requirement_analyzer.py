"""Requirement analyzer orchestration pipeline."""

from __future__ import annotations

from typing import Any, Protocol

from app.ai.analyzer.preprocessor import preprocess_prompt
from app.ai.analyzer.prompt_builder import SYSTEM_PROMPT, build_user_prompt
from app.ai.analyzer.validator import AnalysisValidationError, validate_and_normalize_analysis
from app.ai.schemas.analysis import RequirementAnalysis


class JsonGenerator(Protocol):
    """Duck-typed provider interface for JSON-mode LLM generation."""

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        timeout: float | None = None,
    ) -> Any:
        """Generate a JSON response from the backing provider."""


class RequirementAnalyzer:
    """Orchestrates prompt preprocessing, LLM invocation, and output validation."""

    def analyze(
        self,
        prompt: str,
        provider: JsonGenerator,
        model: str | None = None,
        timeout: float | None = None,
    ) -> tuple[RequirementAnalysis, str, str]:
        """Analyze a user project requirement using the supplied JSON generator.

        Returns a tuple of ``(analysis, provider_name, model_name)``.
        """
        preprocessed = preprocess_prompt(prompt)
        user_prompt = build_user_prompt(preprocessed.cleaned)

        result = provider.generate_json(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            model=model,
            timeout=timeout,
        )

        raw_content = getattr(result, "content", None)
        provider_name = getattr(result, "provider", None)
        model_name = getattr(result, "model_name", None)

        if not isinstance(raw_content, str):
            raise AnalysisValidationError("Provider returned an unexpected response shape.")
        if not isinstance(provider_name, str) or not provider_name.strip():
            raise AnalysisValidationError("Provider response is missing a provider identifier.")
        if not isinstance(model_name, str) or not model_name.strip():
            raise AnalysisValidationError("Provider response is missing a model name.")

        analysis = validate_and_normalize_analysis(raw_content, preprocessed.cleaned)
        return analysis, provider_name.strip(), model_name.strip()
