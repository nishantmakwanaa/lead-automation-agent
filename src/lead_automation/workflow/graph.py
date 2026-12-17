"""Explicit 12-node LangGraph workflow for lead qualification, scoring, and routing."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from lead_automation.audit.redaction import mask_email, mask_phone
from lead_automation.delivery.outbox import OutboxProcessor
from lead_automation.domain.enums import (
    LeadClassification,
    LeadSource,
    LeadStatus,
    RouteAction,
)
from lead_automation.domain.models import (
    ActivityEvent,
    CanonicalLead,
    LeadExtraction,
    LeadRecord,
    OutboxItem,
    PolicyPrecheckResult,
    ScoreResult,
)
from lead_automation.domain.policies import run_policy_precheck
from lead_automation.domain.state_machine import transition_status
from lead_automation.ingestion.identity import IdentityResolution, resolve_identity
from lead_automation.ingestion.normalizer import (
    normalize_instagram_payload,
    normalize_website_payload,
)
from lead_automation.ingestion.schemas import (
    InstagramWebhookPayload,
    WebsiteWebhookPayload,
)
from lead_automation.persistence.repository import LeadRepository
from lead_automation.qualification.clarifier import generate_clarification_questions
from lead_automation.qualification.llm_adapter import LLMAdapter
from lead_automation.qualification.validator import ExtractionOutcome, extract_and_validate
from lead_automation.routing.router import build_outbound_payload, select_route
from lead_automation.scoring.rubric import score_lead

logger = logging.getLogger(__name__)


class WorkflowState(TypedDict, total=False):
    """Mutable state passed between LangGraph nodes."""

    source: LeadSource
    raw_payload: dict[str, Any]
    canonical: CanonicalLead
    idempotent_hit: bool
    stored_outcome: dict[str, Any] | None
    identity: IdentityResolution
    precheck: PolicyPrecheckResult
    extraction_outcome: ExtractionOutcome
    extraction: LeadExtraction | None
    clarification_questions: list[str]
    score_result: ScoreResult
    lead_record: LeadRecord
    route_action: RouteAction
    outbound_payload: dict[str, Any]
    outbox_item: OutboxItem | None
    trace_nodes: list[str]
    final_outcome: dict[str, Any]


class LeadWorkflowRunner:
    """Compiles and executes the 12-node Lead Automation LangGraph workflow."""

    def __init__(
        self,
        repo: LeadRepository,
        llm_adapter: LLMAdapter,
        outbox_processor: OutboxProcessor | None = None,
        prompt_variant: str = "qualification-v1",
        rubric_version: str = "v1",
        max_llm_retries: int = 1,
        process_outbox_immediately: bool = True,
    ) -> None:
        self.repo = repo
        self.llm_adapter = llm_adapter
        self.outbox_processor = outbox_processor or OutboxProcessor()
        self.prompt_variant = prompt_variant
        self.rubric_version = rubric_version
        self.max_llm_retries = max_llm_retries
        self.process_outbox_immediately = process_outbox_immediately
        self._graph = self._build_graph()

    def _trace(self, state: WorkflowState, node_name: str) -> list[str]:
        nodes = list(state.get("trace_nodes") or [])
        nodes.append(node_name)
        return nodes

    # 1. Receive lead
    def receive_lead(self, state: WorkflowState) -> dict[str, Any]:
        logger.info("workflow.receive_lead source=%s", state["source"].value)
        return {"trace_nodes": self._trace(state, "receive_lead")}

    # 2. Normalize payload
    def normalize_payload(self, state: WorkflowState) -> dict[str, Any]:
        source = state["source"]
        raw = state["raw_payload"]
        if source == LeadSource.WEBSITE:
            model = WebsiteWebhookPayload.model_validate(raw)
            canonical = normalize_website_payload(model)
        elif source == LeadSource.INSTAGRAM:
            model = InstagramWebhookPayload.model_validate(raw)
            canonical = normalize_instagram_payload(model)
        else:
            raise ValueError(f"Unsupported lead source: {source}")

        logger.info(
            "workflow.normalize_payload lead_id=%s source=%s email=%s phone=%s",
            canonical.lead_id,
            source.value,
            mask_email(canonical.email),
            mask_phone(canonical.phone),
        )
        return {
            "canonical": canonical,
            "trace_nodes": self._trace(state, "normalize_payload"),
        }

    # 3. Check idempotency
    def check_idempotency(self, state: WorkflowState) -> dict[str, Any]:
        canonical = state["canonical"]
        existing = self.repo.get_event_outcome(canonical.source, canonical.event_id)
        if existing is not None:
            logger.info(
                "workflow.check_idempotency hit=True source=%s event_id=%s",
                canonical.source.value,
                canonical.event_id,
            )
            return {
                "idempotent_hit": True,
                "stored_outcome": existing,
                "final_outcome": {**existing, "idempotent_replay": True},
                "trace_nodes": self._trace(state, "check_idempotency"),
            }
        return {
            "idempotent_hit": False,
            "stored_outcome": None,
            "trace_nodes": self._trace(state, "check_idempotency"),
        }

    def _route_after_idempotency(self, state: WorkflowState) -> str:
        return "end" if state.get("idempotent_hit") else "continue"

    # 4. Resolve duplicate identity
    def resolve_duplicate_identity(self, state: WorkflowState) -> dict[str, Any]:
        canonical = state["canonical"]
        identity = resolve_identity(canonical, self.repo)
        if identity.matched_existing:
            canonical = canonical.model_copy(update={"lead_id": identity.lead_id})
        logger.info(
            "workflow.resolve_duplicate_identity lead_id=%s matched=%s ambiguous=%s",
            canonical.lead_id,
            identity.matched_existing,
            identity.ambiguous,
        )
        return {
            "canonical": canonical,
            "identity": identity,
            "trace_nodes": self._trace(state, "resolve_duplicate_identity"),
        }

    # 5. Apply safety prechecks
    def apply_safety_prechecks(self, state: WorkflowState) -> dict[str, Any]:
        canonical = state["canonical"]
        precheck = run_policy_precheck(canonical, self.repo)
        logger.info(
            "workflow.apply_safety_prechecks lead_id=%s opted_out=%s human_review=%s injection=%s",
            canonical.lead_id,
            precheck.opted_out,
            precheck.human_review_required,
            precheck.injection_detected,
        )
        return {
            "precheck": precheck,
            "trace_nodes": self._trace(state, "apply_safety_prechecks"),
        }

    def _route_after_precheck(self, state: WorkflowState) -> str:
        precheck = state["precheck"]
        identity = state["identity"]
        if precheck.opted_out or precheck.human_review_required or identity.ambiguous:
            return "skip_llm"
        return "extract"

    # 6. Extract qualification data
    def extract_qualification_data(self, state: WorkflowState) -> dict[str, Any]:
        canonical = state["canonical"]
        outcome = extract_and_validate(
            canonical=canonical,
            adapter=self.llm_adapter,
            prompt_variant=self.prompt_variant,
            max_retries=self.max_llm_retries,
        )
        return {
            "extraction_outcome": outcome,
            "extraction": outcome.extraction,
            "trace_nodes": self._trace(state, "extract_qualification_data"),
        }

    # 7. Validate extraction
    def validate_extraction(self, state: WorkflowState) -> dict[str, Any]:
        outcome = state["extraction_outcome"]
        logger.info(
            "workflow.validate_extraction valid=%s attempts=%s repaired=%s",
            outcome.valid,
            outcome.attempts,
            outcome.repaired,
        )
        return {"trace_nodes": self._trace(state, "validate_extraction")}

    def _route_after_validation(self, state: WorkflowState) -> str:
        extraction = state.get("extraction")
        if extraction is not None and (
            extraction.missing_critical_fields
            or extraction.need is None
            or extraction.budget is None
            or extraction.timeline is None
            or extraction.decision_maker is None
        ):
            return "clarify"
        return "score"

    # 8. Generate clarification if needed
    def generate_clarification(self, state: WorkflowState) -> dict[str, Any]:
        extraction = state.get("extraction")
        questions = (
            generate_clarification_questions(extraction, max_questions=2)
            if extraction is not None
            else []
        )
        return {
            "clarification_questions": questions,
            "trace_nodes": self._trace(state, "generate_clarification"),
        }

    # 9. Calculate deterministic score
    def calculate_deterministic_score(self, state: WorkflowState) -> dict[str, Any]:
        canonical = state["canonical"]
        precheck = state["precheck"]
        identity = state["identity"]
        extraction = state.get("extraction")
        score_res = score_lead(
            canonical=canonical,
            precheck=precheck,
            extraction=extraction,
            ambiguous_identity=identity.ambiguous,
            rubric_version=self.rubric_version,
        )
        logger.info(
            "workflow.calculate_deterministic_score lead_id=%s score=%s class=%s",
            canonical.lead_id,
            score_res.score,
            score_res.classification.value,
        )
        return {
            "score_result": score_res,
            "trace_nodes": self._trace(state, "calculate_deterministic_score"),
        }

    # 10. Persist lead
    def persist_lead(self, state: WorkflowState) -> dict[str, Any]:
        now = datetime.now(UTC)
        canonical = state["canonical"]
        identity = state["identity"]
        precheck = state["precheck"]
        score_res = state["score_result"]
        extraction = state.get("extraction")
        questions = list(state.get("clarification_questions") or [])

        existing = identity.existing_lead
        if existing is not None:
            merged_canonical = existing.canonical.model_copy(
                update={
                    "name": canonical.name or existing.canonical.name,
                    "email": canonical.email or existing.canonical.email,
                    "phone": canonical.phone or existing.canonical.phone,
                    "instagram_handle": canonical.instagram_handle or existing.canonical.instagram_handle,
                    "company": canonical.company or existing.canonical.company,
                    "location": canonical.location or existing.canonical.location,
                    "raw_message": canonical.raw_message,
                    "event_id": canonical.event_id,
                    "source": canonical.source,
                    "received_at": canonical.received_at,
                }
            )
            current_status = existing.status
            if current_status == LeadStatus.FOLLOW_UP_SENT:
                current_status = transition_status(current_status, LeadStatus.QUALIFYING)
            elif current_status == LeadStatus.NEW:
                current_status = transition_status(current_status, LeadStatus.QUALIFYING)
            created_at = existing.created_at
            owner = existing.owner
        else:
            merged_canonical = canonical
            current_status = transition_status(LeadStatus.NEW, LeadStatus.QUALIFYING)
            created_at = now
            owner = "unassigned"

        if score_res.classification == LeadClassification.OPTED_OUT:
            next_status = transition_status(current_status, LeadStatus.OPTED_OUT)
            self.repo.record_opt_out(
                lead_id=canonical.lead_id,
                email=merged_canonical.email,
                phone=merged_canonical.phone,
                instagram_handle=merged_canonical.instagram_handle,
                reason=precheck.reason,
            )
        elif score_res.classification == LeadClassification.HUMAN_REVIEW:
            next_status = transition_status(current_status, LeadStatus.HANDED_OVER)
            owner = "human_review_queue"
        else:
            next_status = transition_status(current_status, LeadStatus.SCORED)

        record = LeadRecord(
            lead_id=canonical.lead_id,
            source=canonical.source,
            status=next_status,
            owner=owner,
            canonical=merged_canonical,
            extraction=extraction,
            clarification_questions=questions,
            score_result=score_res,
            opted_out=precheck.opted_out or (existing.opted_out if existing else False),
            ambiguous_identity=identity.ambiguous,
            created_at=created_at,
            updated_at=now,
        )
        self.repo.upsert_lead(record)
        return {
            "lead_record": record,
            "trace_nodes": self._trace(state, "persist_lead"),
        }

    # 11. Route lead
    def route_lead(self, state: WorkflowState) -> dict[str, Any]:
        record = state["lead_record"]
        score_res = state["score_result"]
        questions = list(state.get("clarification_questions") or [])

        route_action = select_route(score_res, record.canonical)
        outbound_payload = build_outbound_payload(
            route_action=route_action,
            canonical=record.canonical,
            clarification_questions=questions,
            score_result=score_res,
        )

        record.route_action = route_action
        outbox_item: OutboxItem | None = None

        if route_action in (
            RouteAction.CONSULTATION_BOOKING,
            RouteAction.PERSONALIZED_FOLLOW_UP,
            RouteAction.NURTURE_PARK,
        ):
            idem_key = f"{record.canonical.source.value}:{record.canonical.event_id}:{route_action.value}"
            candidate = OutboxItem(
                outbox_id=f"obx_{uuid.uuid4().hex[:12]}",
                idempotency_key=idem_key,
                lead_id=record.lead_id,
                channel=str(outbound_payload.get("channel", "email")),
                action_type=route_action,
                payload=outbound_payload,
            )
            outbox_item = self.repo.enqueue_outbox(candidate)
            if self.process_outbox_immediately:
                outbox_item = self.outbox_processor.deliver_one(outbox_item, self.repo)
            if record.status == LeadStatus.SCORED:
                record.status = transition_status(record.status, LeadStatus.FOLLOW_UP_SENT)
                record.updated_at = datetime.now(UTC)
                self.repo.upsert_lead(record)
        else:
            record.updated_at = datetime.now(UTC)
            self.repo.upsert_lead(record)

        return {
            "lead_record": record,
            "route_action": route_action,
            "outbound_payload": outbound_payload,
            "outbox_item": outbox_item,
            "trace_nodes": self._trace(state, "route_lead"),
        }

    # 12. Record action and audit history
    def record_action_and_audit(self, state: WorkflowState) -> dict[str, Any]:
        record = state["lead_record"]
        score_res = state["score_result"]
        route_action = state["route_action"]
        ext_outcome: ExtractionOutcome | None = state.get("extraction_outcome")
        precheck = state["precheck"]
        outbox_item = state.get("outbox_item")
        trace_nodes = self._trace(state, "record_action_and_audit")

        model_name = ext_outcome.model_name if ext_outcome else "policy_bypass"
        audit_event = ActivityEvent(
            event_id=f"act_{uuid.uuid4().hex[:12]}",
            lead_id=record.lead_id,
            event_type="lead_processed",
            actor="workflow",
            prompt_version=self.prompt_variant,
            model_name=model_name,
            rubric_version=self.rubric_version,
            details={
                "source": record.canonical.source.value,
                "inbound_event_id": record.canonical.event_id,
                "matched_existing": state["identity"].matched_existing,
                "ambiguous_identity": state["identity"].ambiguous,
                "precheck_triggers": precheck.triggers,
                "injection_detected": precheck.injection_detected,
                "extraction_valid": ext_outcome.valid if ext_outcome else None,
                "extraction_error": ext_outcome.error if ext_outcome else None,
                "score": score_res.score,
                "classification": score_res.classification.value,
                "status": record.status.value,
                "route_action": route_action.value,
                "outbox_status": outbox_item.status.value if outbox_item else None,
                "trace_nodes": trace_nodes,
            },
        )
        self.repo.append_activity(audit_event)

        final_outcome = {
            "lead_id": record.lead_id,
            "source": record.canonical.source.value,
            "event_id": record.canonical.event_id,
            "status": record.status.value,
            "classification": score_res.classification.value,
            "score": score_res.score,
            "confidence": score_res.confidence,
            "reason": score_res.reason,
            "route_action": route_action.value,
            "clarification_questions": record.clarification_questions,
            "matched_existing": state["identity"].matched_existing,
            "ambiguous_identity": state["identity"].ambiguous,
            "idempotent_replay": False,
            "outbox_status": outbox_item.status.value if outbox_item else None,
            "trace_nodes": trace_nodes,
        }
        self.repo.save_event_outcome(
            source=record.canonical.source,
            event_id=record.canonical.event_id,
            lead_id=record.lead_id,
            outcome=final_outcome,
        )
        return {
            "trace_nodes": trace_nodes,
            "final_outcome": final_outcome,
        }

    def _build_graph(self):
        builder = StateGraph(WorkflowState)
        builder.add_node("receive_lead", self.receive_lead)
        builder.add_node("normalize_payload", self.normalize_payload)
        builder.add_node("check_idempotency", self.check_idempotency)
        builder.add_node("resolve_duplicate_identity", self.resolve_duplicate_identity)
        builder.add_node("apply_safety_prechecks", self.apply_safety_prechecks)
        builder.add_node("extract_qualification_data", self.extract_qualification_data)
        builder.add_node("validate_extraction", self.validate_extraction)
        builder.add_node("generate_clarification", self.generate_clarification)
        builder.add_node("calculate_deterministic_score", self.calculate_deterministic_score)
        builder.add_node("persist_lead", self.persist_lead)
        builder.add_node("route_lead", self.route_lead)
        builder.add_node("record_action_and_audit", self.record_action_and_audit)

        builder.add_edge(START, "receive_lead")
        builder.add_edge("receive_lead", "normalize_payload")
        builder.add_edge("normalize_payload", "check_idempotency")
        builder.add_conditional_edges(
            "check_idempotency",
            self._route_after_idempotency,
            {"end": END, "continue": "resolve_duplicate_identity"},
        )
        builder.add_edge("resolve_duplicate_identity", "apply_safety_prechecks")
        builder.add_conditional_edges(
            "apply_safety_prechecks",
            self._route_after_precheck,
            {"skip_llm": "calculate_deterministic_score", "extract": "extract_qualification_data"},
        )
        builder.add_edge("extract_qualification_data", "validate_extraction")
        builder.add_conditional_edges(
            "validate_extraction",
            self._route_after_validation,
            {"clarify": "generate_clarification", "score": "calculate_deterministic_score"},
        )
        builder.add_edge("generate_clarification", "calculate_deterministic_score")
        builder.add_edge("calculate_deterministic_score", "persist_lead")
        builder.add_edge("persist_lead", "route_lead")
        builder.add_edge("route_lead", "record_action_and_audit")
        builder.add_edge("record_action_and_audit", END)

        return builder.compile()

    def run(self, source: LeadSource, raw_payload: dict[str, Any]) -> WorkflowState:
        """Execute the compiled LangGraph workflow for one inbound webhook payload."""
        initial_state: WorkflowState = {
            "source": source,
            "raw_payload": raw_payload,
            "trace_nodes": [],
        }
        return self._graph.invoke(initial_state)
