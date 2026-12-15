import re
from typing import Literal, NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph

from app.api.chat_schemas import QuestionRequest
from app.chat.context import followup_documents
from app.documents import repository
from app.documents.clarification import pending_request, remember_selection, save_clarification
from app.documents.conversation import clear_state, read_state
from app.documents.resolver import resolve_documents, resolve_qa, selected
from app.documents.sections import section_range
from app.documents.summary_scope import whole_document_summary
from app.orchestration.decision import RoutingDecision
from app.query.analyzer import analyze_query
from app.query.schemas import QueryAnalysis
from app.services.verification.routing import route_verification


GREETING = r"(?:hi|hello|hey)(?: there)?|good (?:morning|afternoon|evening)"
THANKS = r"(?:thank you|thanks)(?: so much| very much| a lot| again| for (?:your|the) help)?|many thanks"
HOW_ARE_YOU = r"how (?:are you|is it going)|how['’]s it going"
CASUAL_MESSAGE = re.compile(
    rf"(?:{GREETING})(?:[,!. ]+(?:{HOW_ARE_YOU}))?|{HOW_ARE_YOU}|{THANKS}"
    r"|bye|goodbye|good night|see you(?: later)?|take care|you['’]re welcome",
    re.IGNORECASE,
)
CASUAL_PREFIX = re.compile(
    rf"^\s*(?:{GREETING}|{THANKS})[ \t]*(?:[,.!?:]+\s+|\n\s*)(?=\S)", re.IGNORECASE,
)


class RoutingState(TypedDict):
    request: QuestionRequest
    decision: NotRequired[RoutingDecision]


def _choose_route(state: RoutingState) -> Literal["casual_chat", "resolve_document_request"]:
    request = state["request"]
    message = " ".join(request.question.split()).rstrip(".!? ")
    if request.selection_id is None and CASUAL_MESSAGE.fullmatch(message):
        return "casual_chat"
    return "resolve_document_request"


def _casual_chat(state: RoutingState):
    return {"decision": RoutingDecision("casual_chat", state["request"].question, QueryAnalysis(intent="casual_chat"))}


def _resolve_document_request(state: RoutingState):
    return {"decision": _route_document_request(state["request"])}


def _route_document_request(request: QuestionRequest):
    documents = repository.list_documents(request.knowledge_base_id, request.document_order)
    # A greeting before a request should not hide an anchored command like "Summarize".
    prefix = CASUAL_PREFIX.match(request.question) if request.selection_id is None else None
    if prefix:
        original = request.question.lstrip().casefold()
        if not any(original.startswith(doc.filename.casefold()) for doc in documents):
            request = request.model_copy(update={"question": request.question[prefix.end():]})
    current_analysis = analyze_query(request.question, has_documents=bool(documents))
    if current_analysis.intent == "verify_answer":
        return route_verification(request, current_analysis, documents)
    resumed = pending_request(request, documents)
    analysis = resumed[0] if resumed else current_analysis
    question = resumed[1] if resumed else request.question
    selection_id = resumed[2] if resumed else request.selection_id
    scope = request.scope.model_dump() if request.scope else None
    context = read_state(request.knowledge_base_id, request.conversation_id, "context") or {}
    is_summary = analysis.intent.startswith("summarize")
    if request.selection_id and not resumed:
        return RoutingDecision("clarification_required", question, analysis, message="That selection has expired. Ask your question again.")
    if is_summary and scope and not analysis.document_reference and analysis.document_scope != "all":
        selection_id = selection_id or scope.get("documentId")
    if is_summary and not analysis.chapter_reference and whole_document_summary(question):
        scope = None
    if not is_summary and not resumed:
        clear_state(request.knowledge_base_id, request.conversation_id)
    if analysis.intent == "create_study_material":
        return RoutingDecision("unsupported_task", question, analysis, message="Study material is a separate task. Ask for a PDF summary or a specific question.")
    previous = followup_documents(request, documents) if not resumed else None
    if previous and analysis.intent in {"document_qa", "summarize_document"}:
        resolution = selected(previous)
    elif is_summary or resumed or analysis.intent == "cross_document_qa":
        resolution = resolve_documents(analysis, documents, message=request.question,
                                       context_ids=context.get("document_ids", []), selection_id=selection_id,
                                       pending=resumed is not None)
    else:
        resolution = resolve_qa(analysis, documents, request.question,
                                (scope or {}).get("documentId") or request.document_id)
    chosen = [doc for doc in documents if doc.document_id in resolution.document_ids]
    if resolution.status not in ("resolved", "all_documents"):
        if analysis.intent != "cross_document_qa" and resolution.status in ("clarification_required", "not_found"):
            save_clarification(request, analysis, resolution, question)
        choices = [doc for doc in documents if doc.document_id in resolution.candidate_document_ids]
        return RoutingDecision(resolution.status, question, analysis, choices, resolution.clarification_message)
    bounds = None
    if scope and (len(chosen) != 1 or scope.get("documentId") != chosen[0].document_id or analysis.document_reference):
        scope = None
    if is_summary and len(chosen) == 1 and (analysis.chapter_reference or scope):
        try:
            bounds = section_range(chosen[0], analysis.chapter_reference, scope)
        except ValueError as error:
            return RoutingDecision("clarification_required", question, analysis, message=str(error))
    remember_selection(request, resolution.document_ids)
    action = "summary" if is_summary else "cross_document_qa" if len(chosen) > 1 else "document_qa"
    if analysis.intent == "document_structure":
        action = "document_structure"
    return RoutingDecision(action, question, analysis, chosen, page_range=bounds, scope=scope,
                           knowledge_base_wide=not is_summary and resolution.status == "all_documents")


def _build_routing_graph():
    graph = StateGraph(RoutingState)
    graph.add_node("casual_chat", _casual_chat)
    graph.add_node("resolve_document_request", _resolve_document_request)
    graph.add_conditional_edges(START, _choose_route)
    graph.add_edge("casual_chat", END)
    graph.add_edge("resolve_document_request", END)
    return graph.compile()


routing_graph = _build_routing_graph()


def route_request(request: QuestionRequest) -> RoutingDecision:
    return routing_graph.invoke({"request": request})["decision"]
