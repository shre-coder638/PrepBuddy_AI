"""Configured ANN backend with optional structured telemetry."""

import logging
import time

from django.conf import settings

from chatbot.rag import SAFE_FALLBACK

from .pipeline import answer_with_ann
from .experience_service import record_experience


logger = logging.getLogger(__name__)

BACKEND_VERSION = "e5-pipeline-v1"


def fallback():
    return {
        "answer": SAFE_FALLBACK,
        "sources": [],
        "needs_clinical_team": True,
    }


def answer_configured_ann(
    question,
    protocol_id=None,
    communication_style="neutral",
    requires_human=False,
    history=None,
    *,
    corpus_records=None,
    include_ranked_step_ids=False,
):

    if getattr(settings, "CHATBOT_BACKEND", "rag") != "ann":

        logger.error("Invalid ANN backend configuration.")
        return fallback()

    started = time.perf_counter()

    trace = {
        "outcome": "abstention",
        "retrieved_step_ids": [],
    }

    corpus_kwargs = (
        {}
        if corpus_records is None
        else {"corpus_records": corpus_records}
    )

    try:

        result = answer_with_ann(
            question,
            protocol_id=protocol_id,
            communication_style=communication_style,
            requires_human=requires_human,
            history=history,
            trace=trace,
            **corpus_kwargs,
        )

    except Exception as exc:

        logger.error(
            "ANN backend failure: %s",
            type(exc).__name__,
        )

        trace["outcome"] = "error"
        result = fallback()

    # Supplied-corpus inference must remain database-independent.
    # Experience recording belongs to the database-backed application.
    if (
        corpus_records is None
        and getattr(settings, "ANN_RECORD_EXPERIENCES", False)
    ):

        try:

            valid_protocol = (
                protocol_id
                if type(protocol_id) is int and protocol_id > 0
                else None
            )

            returned = [
                source["step_id"]
                for source in result.get("sources", [])
            ]

            record_experience(
                protocol_id=valid_protocol,
                model_version=BACKEND_VERSION,
                outcome=trace["outcome"],
                retrieved_step_ids=trace["retrieved_step_ids"],
                returned_step_ids=returned,
                needs_clinical_team=result.get(
                    "needs_clinical_team",
                    False,
                ),
                latency_ms=round(
                    (time.perf_counter() - started) * 1000
                ),
            )

        except Exception as exc:

            # Telemetry failure must not change the answer.
            logger.warning(
                "ANN experience recording failed: %s",
                type(exc).__name__,
            )

    if (
        include_ranked_step_ids is True
        and corpus_records is not None
        and trace.get("outcome") == "abstention"
        and trace.get("guidance_eligible") is True
        and result == fallback()
    ):
        try:
            from .topic_navigation import (
                build_ranked_topic_navigation,
            )

            ranked = trace["retrieved_step_ids"][:3]

            suggestion = build_ranked_topic_navigation(
                question,
                corpus_records,
                ranked,
                protocol_id=protocol_id,
                requires_human=requires_human,
            )

            if suggestion is not None:
                result = {
                    **result,
                    "ranked_step_ids": ranked,
                }

        except Exception as exc:
            logger.warning(
                "Ranked guidance unavailable: %s",
                type(exc).__name__,
            )

    return result
