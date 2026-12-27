"""Stateless unified chat flow: classify -> validate -> dispatch -> inspect."""
from uuid import uuid4

from agentdesk.chat.intent import (
    InvalidClassificationError, classify_intent, explicit_order_ids,
)
from agentdesk.chat.schemas import ChatRequest, ChatResponse, TraceEvent
from agentdesk.llm.providers import ProviderError
from agentdesk.llm.router import ModelRouter
from agentdesk.orchestration.planner import mock_needs_orchestration
from agentdesk.orchestration.service import answer_orchestration
from agentdesk.services.parallel import PARALLEL_GROUP
from agentdesk.services.support import answer_shipment
from agentdesk.tools.synthetic import SyntheticOrderTools
from agentdesk.tickets.discovery import DEMO_CUSTOMER
from agentdesk.tickets.service import prepare_ticket, select_ticket_order
from agentdesk.tickets.store import DraftUnavailable, TicketStore, default_ticket_store

MIN_CONFIDENCE = 0.65


def answer_chat(
    request: ChatRequest, tools: SyntheticOrderTools, router: ModelRouter,
    ticket_store: TicketStore | None = None,
) -> ChatResponse:
    """One request; ticket/selection state is persisted without a durable chat session."""
    request_id = str(uuid4())
    trace: list[TraceEvent] = [
        TraceEvent(stage="request_validation", outcome="success", detail="Message accepted")
    ]

    def reply(status: str, answer: str, intent: str = "unknown", **kwargs) -> ChatResponse:
        return ChatResponse(
            request_id=request_id, status=status, answer=answer,
            intent=intent, trace=list(trace), **kwargs,
        )


    continuation = (request.orchestration_token, request.orchestration_task_id, request.orchestration_item_id)
    if any(continuation):
        if (not request.orchestration_token or bool(request.orchestration_task_id) != bool(request.orchestration_item_id)
                or request.ticket_action or request.order_selection_id or request.selected_item_id):
            return reply("needs_clarification", "Choose a valid orchestration purchase first.")
        return answer_orchestration(request, tools, router, ticket_store or default_ticket_store(),
                                    trace, request_id=request_id)

    if request.order_selection_id or request.selected_item_id:
        if request.ticket_action or not request.order_selection_id or not request.selected_item_id:
            return reply("needs_clarification", "Choose a valid order item first.", intent="support_ticket")
        outcome = select_ticket_order(request.order_selection_id, request.selected_item_id,
                                      tools, router, ticket_store or default_ticket_store())
        trace.extend(outcome.trace)
        return reply(outcome.status, outcome.answer, intent="support_ticket", order_id=outcome.order_id,
                     draft_provider=outcome.draft_provider, ticket_preview=outcome.preview,
                     is_ai_draft=outcome.preview is not None and outcome.draft_provider != "mock")

    # Ticket confirmation is an explicit customer action; never let a model
    # infer or authorize this write. A retry is idempotent in TicketStore.
    if request.ticket_action:
        store = ticket_store or default_ticket_store()
        if not request.ticket_draft_id:
            return reply("needs_clarification", "Select a pending ticket draft first.",
                         intent="support_ticket")
        if request.ticket_action == "cancel":
            cancelled = store.cancel(request.ticket_draft_id)
            trace.append(TraceEvent(
                stage="ticket_confirmation", outcome="success" if cancelled else "error",
                detail="Pending ticket draft cancelled" if cancelled else "Draft not available to cancel",
            ))
            return reply(
                "ticket_cancelled" if cancelled else "needs_clarification",
                "The draft was cancelled. No ticket was created." if cancelled
                else "That ticket draft is unavailable. Start a new support request.",
                intent="support_ticket",
            )
        try:
            created = store.confirm(request.ticket_draft_id)
        except DraftUnavailable:
            trace.append(TraceEvent(
                stage="ticket_confirmation", outcome="error",
                detail="Draft missing, cancelled or expired",
            ))
            return reply(
                "needs_clarification",
                "That ticket draft is unavailable or expired. Please prepare a new ticket.",
                intent="support_ticket",
            )
        trace.append(TraceEvent(
            stage="ticket_confirmation", outcome="success",
            detail="Explicit confirmation accepted; synthetic ticket created or previously confirmed",
        ))
        return reply(
            "ticket_created",
            f"Your synthetic support ticket {created.ticket_id} is now open" + (f" for {created.order_id}." if created.order_id else "."),
            intent="support_ticket", order_id=created.order_id, created_ticket=created,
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

    explicit_ids = explicit_order_ids(request.message)
    if classification.order_id and classification.order_id.upper() not in (
        explicit_ids or ([request.context_order_id.upper()] if request.context_order_id else [])
    ):
        trace.append(TraceEvent(stage="entity_validation", outcome="error", detail="Classifier supplied an unverified order ID"))
        return reply("needs_clarification", "Please clarify which order you mean.",
                     intent=classification.intent, classification_provider=classifier_provider)
    if classification.confidence >= MIN_CONFIDENCE or classifier_provider == "mock":
        complex_request = classification.intent == "orchestration" or (
            classifier_provider == "mock" and mock_needs_orchestration(
                request.message, tools, classification.intent, request.context_order_id)
        ) or len(explicit_ids) > 1 or (
            classification.intent == "shipment_investigation" and not explicit_ids and not request.context_order_id
        )
        if complex_request:
            trace.append(TraceEvent(stage="workflow_dispatch", outcome="success", detail="Orchestrator–Workers selected"))
            return answer_orchestration(request, tools, router, ticket_store or default_ticket_store(),
                                        trace, classifier_provider, request_id)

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
            "Hello! I'm AgentDesk AI. I can investigate a synthetic shipment if you provide an order ID such as ORD-1001. Support ticket drafts can be reviewed and confirmed; return workflows are coming later.",
            intent="general", classification_provider=classifier_provider,
        )

    if classification.intent == "support_ticket":
        trace.append(TraceEvent(
            stage="workflow_dispatch", outcome="success",
            detail="Support ticket prompt-chaining workflow selected",
        ))
        outcome = prepare_ticket(
            message=request.message, context_order_id=request.context_order_id,
            tools=tools, router=router, store=ticket_store or default_ticket_store(),
        )
        trace.extend(outcome.trace)
        return reply(
            outcome.status, outcome.answer,
            intent="support_ticket", order_id=outcome.order_id,
            classification_provider=classifier_provider,
            extraction_provider=outcome.extraction_provider,
            draft_provider=outcome.draft_provider,
            ticket_preview=outcome.preview,
            order_selection=outcome.selection,
            is_ai_draft=(outcome.preview is not None and outcome.draft_provider != "mock"),
        )

    if classification.intent == "return_request":
        trace.append(TraceEvent(
            stage="workflow_dispatch", outcome="skipped",
            detail="return_request workflow not implemented yet",
        ))
        return reply(
            "not_implemented",
            "I recognized your return request, but that workflow is not available in this demo yet. No business action has been taken.",
            intent="return_request", classification_provider=classifier_provider,
        )

    # Shipment investigation remains an independent dispatch target.
    identifiers = explicit_order_ids(request.message)
    order_id = identifiers[0] if identifiers else request.context_order_id
    if not order_id:
        trace.append(TraceEvent(
            stage="workflow_dispatch", outcome="skipped", detail="Missing order ID"
        ))
        return reply(
            "needs_clarification", "Which order should I investigate? Please provide an ID such as ORD-1001.",
            intent="shipment_investigation", classification_provider=classifier_provider,
        )

    record = tools.orders.get(order_id)
    if record and record.get("customer_id") != DEMO_CUSTOMER:
        return reply("needs_clarification", "No matching demo purchase was found.",
                     intent="shipment_investigation", classification_provider=classifier_provider)

    trace.append(TraceEvent(
        stage="workflow_dispatch", outcome="success",
        detail="Parallel shipment and policy workflow selected",
    ))
    trace.append(TraceEvent(
        stage="parallel_dispatch", outcome="info",
        detail="Started shipment evidence and support policy workers",
        parallel_group=PARALLEL_GROUP,
    ))
    result = answer_shipment(request.message, order_id, tools, router)

    shipment_duration = result.worker_durations_ms.get("shipment_evidence")
    trace.append(TraceEvent(
        stage="shipment_evidence_worker",
        outcome=("error" if result.evidence.reason_code in {
            "shipment_worker_error", "shipment_worker_timeout",
        } else "success"),
        detail=f"Shipment worker completed with {result.evidence.status}",
        parallel_group=PARALLEL_GROUP,
        worker="shipment_evidence",
        duration_ms=shipment_duration,
    ))
    for tool in result.evidence.tool_trace:
        trace.append(TraceEvent(
            stage=tool,
            outcome="error" if tool == "lookup_timeout" else "success",
            detail="Shipment business tool result",
            parallel_group=PARALLEL_GROUP,
            worker="shipment_evidence",
        ))

    policy_duration = result.worker_durations_ms.get("support_policy")
    trace.append(TraceEvent(
        stage="support_policy_worker",
        outcome="success" if result.policy_evidence.status == "resolved" else "error",
        detail=(f"Policy worker ({result.policy_evidence.retrieval_mode}) completed with "
                f"{result.policy_evidence.status}"),
        parallel_group=PARALLEL_GROUP,
        worker="support_policy",
        duration_ms=policy_duration,
    ))
    if result.policy_evidence.retrieval_mode == "rag":
        trace.append(TraceEvent(
            stage="policy_retrieval",
            outcome="success" if result.policy_evidence.status == "resolved" else "error",
            detail=(f"Retrieved {len(result.policy_evidence.retrieved_chunks)} approved policy sections"
                    if result.policy_evidence.status == "resolved"
                    else f"Policy retrieval unavailable: {result.policy_evidence.reason_code}"),
            provider=result.policy_evidence.embedding_model,
            parallel_group=PARALLEL_GROUP, worker="support_policy",
        ))
    trace.append(TraceEvent(
        stage="parallel_aggregation",
        outcome="error" if result.review_required else "success",
        detail=("A required worker was unresolved; response failed closed"
                if result.review_required
                else "Validated shipment and policy evidence combined"),
        parallel_group=PARALLEL_GROUP,
    ))

    draft_provider = None
    if not result.review_required:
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
        review_required=result.review_required,
        evidence=result.evidence,
        policy_evidence=result.policy_evidence,
    )
