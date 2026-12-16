"""Optional model-provider observability adapter."""

from __future__ import annotations

import inspect
import logging
import time
from typing import Protocol

from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)
from services.ai_sre_agent.reasoning.provider import (
    ModelProviderError,
)

logger = logging.getLogger(__name__)


class ModelGenerator(Protocol):
    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str: ...


class ObservedModelProvider:
    """Observe model calls without changing their results."""

    def __init__(
        self,
        *,
        provider: ModelGenerator,
        metrics: AiSreMetrics,
    ) -> None:
        self._provider = provider
        self._metrics = metrics

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float | None = None,
    ) -> str:
        started = time.monotonic()
        outcome = "success"

        try:
            arguments = {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
            }

            if timeout_seconds is not None:
                try:
                    signature = inspect.signature(self._provider.generate)
                    signature.bind(
                        **arguments,
                        timeout_seconds=timeout_seconds,
                    )
                except (TypeError, ValueError) as exc:
                    raise TypeError(
                        "Model provider does not support the requested timeout."
                    ) from exc

                arguments["timeout_seconds"] = timeout_seconds

            return self._provider.generate(**arguments)
        except ModelProviderError as exc:
            message = str(exc).lower()
            outcome = (
                "timeout" if "timed out" in message or "timeout" in message else "error"
            )
            raise
        except Exception:
            outcome = "error"
            raise
        finally:
            duration = max(
                0.0,
                time.monotonic() - started,
            )

            try:
                self._metrics.record_model_request(
                    outcome=outcome,
                    duration_seconds=duration,
                )
            except Exception:
                logger.warning(
                    "AI-SRE metric recording failed.",
                    exc_info=True,
                )
