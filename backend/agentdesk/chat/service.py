"""Stateless unified chat flow: classify -> validate -> dispatch -> inspect."""
from uuid import uuid4

from agentdesk.chat.intent import (
    InvalidClassificationError, classify_intent, explicit_order_ids,
)
from agentdesk.chat.schemas import ChatRequest, ChatResponse, TraceEvent
from agentdesk.llm.providers import ProviderError
from agentdesk.llm.router import ModelRouter
from agentdesk.services.support import answer_shipment
from agentdesk.tools.synthetic import SyntheticOrderTools

MIN_CONFIDENCE = 0.65


def answer_chat(
    request: ChatRequest, tools: SyntheticOrderTools, router: ModelRouter
) -> ChatResponse:
    """One read-only request; there is no durable session or human-review queue."""
    request_id = str(uuid4())
    trace: list[TraceEvent] = [
        TraceEvent(stage="request_validation", outcome="success", detail="Message accepted")
    ]

    def reply(status: str, answer: str, intent: str = "unknown", **kwargs) -> ChatResponse:
        return ChatResponse(
            request_id=request_id, status=status, answer=answer,
            intent=intent, trace=list(trace), **kwargs,
        )

    classifier_provider = router.select_route("intent_classification")
    try:
        classification, classifier_provider = classify_intent(request.message, router)
    except (ProviderError, InvalidClassificationError) as exc:
        trace.append(TraceEvent(
            stage="intent_classification", outcome="error",
            provider=classifier_provider,
            detail=("Provider unavailable" if isinstance(exc, ProviderError)
                    else "Invalid structured classifier output"),
        ))
        return reply(
            "model_unavailable" if isinstance(exc, ProviderError) else "needs_clarification",
            "I couldn't reliably understand that request. Please try again or describe the issue differently.",
            classification_provider=classifier_provider,
        )

    trace.append(TraceEvent(
        stage="intent_classification", outcome="success",
        provider=classifier_provider,
        detail=f"Intent: {classification.intent}; confidence: {classification.confidence:.2f}",
    ))

    if classification.intent == "unknown" or classification.confidence < MIN_CONFIDENCE:
        trace.append(TraceEvent(
            stage="workflow_dispatch", outcome="skipped",
            detail="Intent is unknown or confidence is below threshold",
        ))
        return reply(
            "needs_clarification",
            "I can help investigate a delivery, or explain upcoming ticket and return features. What would you like to do?",
            classification_provider=classifier_provider,
        )

    if classification.intent == "general":
        trace.append(TraceEvent(
            stage="workflow_dispatch", outcome="success", detail="General information response"
        ))
        return reply(
            "draft_ready",
            "Hello! I'm AgentDesk AI. I can investigate a synthetic shipment if you provide an order ID such as ORD-1001. Ticket and return workflows are coming later.",
            intent="general", classification_provider=classifier_provider,
        )

    if classification.intent in {"support_ticket", "return_request"}:
        trace.append(TraceEvent(
            stage="workflow_dispatch", outcome="skipped",
            detail=f"{classification.intent} workflow not implemented yet",
        ))
        feature = "support ticket" if classification.intent == "support_ticket" else "return"
        return reply(
            "not_implemented",
            f"I recognized your {feature} request, but that workflow is not available in this demo yet. No business action has been taken.",
            intent=classification.intent, classification_provider=classifier_provider,
        )

    # The only currently implemented dispatch target is shipment investigation.
    identifiers = explicit_order_ids(request.message)
    if len(identifiers) > 1:
        trace.append(TraceEvent(
            stage="workflow_dispatch", outcome="skipped", detail="Multiple order IDs provided"
        ))
        return reply(
            "needs_clarification",
            "I found multiple order IDs. Please ask about one order at a time.",
            intent="shipment_investigation", classification_provider=classifier_provider,
        )

    if classification.order_id and classification.order_id.upper() not in (
        identifiers or ([request.context_order_id.upper()] if request.context_order_id else [])
    ):
        trace.append(TraceEvent(
            stage="entity_validation", outcome="error", detail="Classifier supplied an unverified order ID"
        ))
        return reply(
            "needs_clarification",
            "Please include the order ID you want me to investigate, for example ORD-1001.",
            intent="shipment_investigation", classification_provider=classifier_provider,
        )

    order_id = identifiers[0] if identifiers else request.context_order_id
    if not order_id:
        trace.append(TraceEvent(
            stage="workflow_dispatch", outcome="skipped", detail="Missing order ID"
        ))
        return reply(
            "needs_clarification", "Which order should I investigate? Please provide an ID such as ORD-1001.",
            intent="shipment_investigation", classification_provider=classifier_provider,
        )

    trace.append(TraceEvent(
        stage="workflow_dispatch", outcome="success", detail="Shipment workflow selected"
    ))
    result = answer_shipment(request.message, order_id, tools, router)

    for tool in result.evidence.tool_trace:
        trace.append(TraceEvent(
            stage=tool,
            outcome="error" if tool == "lookup_timeout" else "success",
            detail="Shipment business tool result",
        ))

    draft_provider = None
    if result.evidence.status == "resolved":
        draft_provider = router.select_route("response_draft")
        trace.append(TraceEvent(
            stage="response_draft",
            outcome="success" if result.status == "draft_ready" else "error",
            provider=draft_provider,
            detail=("Response drafted from verified evidence" if result.status == "draft_ready"
                    else "Provider unavailable; deterministic evidence response used"),
        ))
    else:
        trace.append(TraceEvent(
            stage="response_draft", outcome="skipped",
            detail="Insufficient verified evidence; model not called",
        ))

    return reply(
        result.status, result.answer,
        intent="shipment_investigation",
        order_id=order_id,
        classification_provider=classifier_provider,
        draft_provider=draft_provider,
        is_ai_draft=result.is_ai_draft,
        review_required=result.evidence.review_required,
        evidence=result.evidence,
    )
