from __future__ import annotations

import re

_COUNT_RE = re.compile(
    r"\b(?:how many|number of|total|count(?: the| of)?|quantity of)\b",
    re.IGNORECASE,
)
_GROUP_RE = re.compile(r"\bgroups?\b", re.IGNORECASE)
_GROUP_TYPE_RE = re.compile(
    r"\b(?:item|customer|supplier|account|tax withholding|cost center|company)"
    r"\s+groups?\b",
    re.IGNORECASE,
)
_GROUP_COUNT_FILLER_WORDS = {
    "a", "are", "all", "check", "company", "erp", "erpnext", "group", "groups",
    "how", "in", "item", "listed", "live", "many", "of", "number", "once",
    "present", "the", "there", "total", "what",
}
_COUNT_FILLER_WORDS = {
    "a", "all", "are", "available", "can", "count", "current", "currently", "do",
    "does", "erp", "erpnext", "for", "have", "has", "how", "i", "in", "is",
    "many", "me", "my", "number", "of", "our", "please", "records", "see", "the",
    "there", "to", "total", "visible", "we", "what", "you", "your",
}
_GROUP_LOOKUP_RE = re.compile(
    r"\b(?:check|fetch|get|list|show|find|search|display|retrieve|look up|lookup|recent|latest|open|pending)\b",
    re.IGNORECASE,
)
_DEFINITION_RE = re.compile(
    r"\b(?:what is|define|definition(?: of)?|meaning of|explain)\b",
    re.IGNORECASE,
)
_PROCEDURE_RE = re.compile(
    r"\b(?:how\s+(?:to|do|can i)|create|add|configure|set up|procedure|steps)\b",
    re.IGNORECASE,
)
_TROUBLESHOOT_RE = re.compile(
    r"\b(?:not\s+able\s+to|unable\s+to|can'?t|cannot|can\s+not|"
    r"why\s+(?:is|are|am|do|does|did|can'?t|cannot|not)|"
    r"not\s+(?:showing|appearing|coming|visible|listed|available|working|found|getting)|"
    r"get\s+items?\s+from|error|issue|problem|troubleshoot|fix|solve|resolve)\b",
    re.IGNORECASE,
)
_WRITE_ACTION_RE = re.compile(
    r"^\s*(?:please\s+)?(?:can\s+you\s+|could\s+you\s+|help\s+me\s+)?"
    r"(?:create|make|raise|submit|approve|cancel|delete|update|modify|edit|issue)\b",
    re.IGNORECASE,
)
_MATERIAL_REQUEST_SHORT_PROCEDURE_RE = re.compile(
    r"\b(?:"
    r"how\s+to\s+(?:do|create|make|raise|submit|fill|open)\s+(?:a\s+|an\s+|the\s+)?mr\b|"
    r"how\s+do\s+i\s+(?:do|create|make|raise|submit|fill|open)\s+(?:a\s+|an\s+|the\s+)?mr\b|"
    r"(?:create|make|raise|submit|fill|open)\s+(?:a\s+|an\s+|the\s+)?mr\b|"
    r"mr\s+(?:process|procedure|workflow|form)\b"
    r")",
    re.IGNORECASE,
)
_MATERIAL_REQUEST_ID_RE = re.compile(
    r"\b(?:[A-Z]{2,5}-)?MR[-/]\d+(?:-\d+)*\b",
    re.IGNORECASE,
)
_PURCHASE_ORDER_ID_RE = re.compile(
    r"\b(?:MMPO\d+|(?:[A-Z]{2,5}-)?PO[-/]\d+(?:-\d+)*)\b",
    re.IGNORECASE,
)
_PURCHASE_ORDER_RE = re.compile(r"\bpurchase\s+orders?\b", re.IGNORECASE)
_STOCK_QUERY_RE = re.compile(
    r"\b(?:current\s+stock|stock\s+(?:qty|quantity|level|balance|available)|"
    r"available\s+(?:stock|qty|quantity)|bin\s+qty|in\s+stock|how\s+much\s+stock|"
    r"(?:check|show|get|fetch|find|live)\s+stock)\b",
    re.IGNORECASE,
)
_MY_RECORDS_RE = re.compile(r"\b(?:my|mine)\b", re.IGNORECASE)
_STATUS_FILTER_WORDS = {
    "pending": "Pending",
    "draft": "Draft",
    "submitted": "Submitted",
    "ordered": "Ordered",
    "stopped": "Stopped",
    "cancelled": "Cancelled",
    "closed": "Closed",
    "completed": "Completed",
    "open": "To Receive and Bill",
}
_ITEM_LOOKUP_RE = re.compile(
    r"\b(?:item code|item name|stock item|item record|product|sku)\b|"
    r"\b(?:find|search|show|look up|details for)(?:\s+(?:for|an?|the|live|all|matching)){0,3}\s+items?\b",
    re.IGNORECASE,
)
_ITEM_CODE_TARGET_RE = re.compile(
    r"\b(?:item\s+code|sku)\s+(?:(?:for|of)\s+)?"
    r"(?!the\b|an?\b)[A-Za-z0-9][A-Za-z0-9._/-]*",
    re.IGNORECASE,
)
_ITEM_LIST_RE = re.compile(
    r"\b(?:list|show|display|give|fetch|retrieve)\b.*"
    r"\b(?:all\s+)?items?\b",
    re.IGNORECASE,
)
_ALL_RECORDS_RE = re.compile(r"\ball\b", re.IGNORECASE)
_LIVE_ERP_REQUEST_RE = re.compile(
    r"\b(?:check|look|search|query|verify|fetch|retrieve)\b.*"
    r"\b(?:live|current|real[- ]time)\s+(?:erpnext|erp|system|data)\b|"
    r"\b(?:live|current|real[- ]time)\s+(?:erpnext|erp)\b.*"
    r"\b(?:check|look|search|query|verify|fetch|retrieve)\b",
    re.IGNORECASE,
)
_MATERIAL_REQUEST_RE = re.compile(r"\bmaterial\s+requests?\b", re.IGNORECASE)

GROUP_COUNT_CLARIFICATION = (
    "I can't safely calculate that count yet. Live counting currently supports "
    "the total Item Group records visible to your ERPNext account; other group "
    "types and filtered counts are not configured."
)
LIVE_ERP_CLARIFICATION = (
    "Which Item, Item Group, Department, or Material Request should I look up?"
)


def mentions_material_request(question: str) -> bool:
    return bool(
        _MATERIAL_REQUEST_RE.search(question)
        or _MATERIAL_REQUEST_SHORT_PROCEDURE_RE.search(question)
        or _MATERIAL_REQUEST_ID_RE.search(question)
    )


def mentions_purchase_order(question: str) -> bool:
    return bool(
        _PURCHASE_ORDER_RE.search(question)
        or _PURCHASE_ORDER_ID_RE.search(question)
    )


def expand_material_request_abbreviation(question: str) -> str:
    if not _MATERIAL_REQUEST_SHORT_PROCEDURE_RE.search(question):
        return question
    return re.sub(r"\bmr\b", "Material Request", question, flags=re.IGNORECASE)


def is_write_action_request(question: str) -> bool:
    return bool(
        _WRITE_ACTION_RE.search(question)
        and (
            mentions_material_request(question)
            or mentions_purchase_order(question)
            or re.search(r"\b(?:item|purchase\s+receipt|purchase\s+invoice|stock\s+entry|sales\s+order)\b", question, re.IGNORECASE)
        )
    )


def requests_personal_records(question: str) -> bool:
    return bool(_MY_RECORDS_RE.search(question))


def requested_status_filter(question: str) -> str | None:
    lowered = question.casefold()
    for word, erp_status in _STATUS_FILTER_WORDS.items():
        if re.search(rf"\b{word}\b", lowered):
            return erp_status
    return None


def live_status_count_target(question: str) -> tuple[str, str] | None:
    """Resolve status-filtered counts like 'How many Material Requests are pending?'."""
    if not _COUNT_RE.search(question):
        return None
    status_value = requested_status_filter(question)
    if not status_value:
        return None
    if mentions_material_request(question):
        if status_value == "To Receive and Bill":
            status_value = "Pending"
        return ("Material Request", status_value)
    if mentions_purchase_order(question):
        return ("Purchase Order", status_value)
    return None


def group_count_scope(question: str) -> str | None:
    """Resolve the configured Item Group default without miscounting other group types."""
    if not (_COUNT_RE.search(question) and _GROUP_RE.search(question)):
        return None
    explicit_type = _GROUP_TYPE_RE.search(question)
    if explicit_type and not explicit_type.group(0).casefold().startswith("item"):
        return "unsupported"
    extra_terms = [
        term.casefold()
        for term in re.findall(r"[A-Za-z]+", question)
        if term.casefold() not in _GROUP_COUNT_FILLER_WORDS
    ]
    if extra_terms:
        return "unsupported"
    return "Item Group"


def live_count_scope(question: str) -> str | None:
    """Resolve complete counts supported by the configured live DocTypes."""
    group_scope = group_count_scope(question)
    if group_scope is not None:
        return group_scope
    if not _COUNT_RE.search(question):
        return None

    lowered = question.casefold()
    if mentions_material_request(question):
        return "unsupported"
    if re.search(r"\bdepartments?\b", lowered):
        doctype, terms = "Department", {"department", "departments"}
    elif re.search(r"\bitems?\b", lowered):
        doctype, terms = "Item", {"item", "items"}
    else:
        return None

    extra_terms = [
        term.casefold()
        for term in re.findall(r"[A-Za-z]+", question)
        if term.casefold() not in _COUNT_FILLER_WORDS | terms
    ]
    return doctype if not extra_terms else "unsupported"


def needs_live_item_group_lookup(question: str) -> bool:
    return bool(
        _GROUP_RE.search(question)
        and _GROUP_LOOKUP_RE.search(question)
        and not _PROCEDURE_RE.search(question)
        and not _TROUBLESHOOT_RE.search(question)
        and not _DEFINITION_RE.search(question)
        and group_count_scope(question) is None
    )


def needs_live_item_lookup(question: str) -> bool:
    if _PROCEDURE_RE.search(question) or _TROUBLESHOOT_RE.search(question):
        return False
    if _DEFINITION_RE.search(question) and not _ITEM_CODE_TARGET_RE.search(question):
        return False
    if _STOCK_QUERY_RE.search(question):
        return False
    return bool(_ITEM_LOOKUP_RE.search(question) or _ITEM_LIST_RE.search(question))


def needs_live_bin_lookup(question: str) -> bool:
    return bool(
        _STOCK_QUERY_RE.search(question)
        and not _PROCEDURE_RE.search(question)
        and not _TROUBLESHOOT_RE.search(question)
    )


def item_code_requested(question: str) -> bool:
    return bool(re.search(r"\b(?:item\s+code|sku)\b", question, re.IGNORECASE))


def needs_live_material_request_lookup(question: str) -> bool:
    return bool(
        mentions_material_request(question)
        and (_GROUP_LOOKUP_RE.search(question) or _MATERIAL_REQUEST_ID_RE.search(question))
        and not _PROCEDURE_RE.search(question)
        and not _TROUBLESHOOT_RE.search(question)
        and not _DEFINITION_RE.search(question)
    )


def needs_live_purchase_order_lookup(question: str) -> bool:
    return bool(
        mentions_purchase_order(question)
        and (_GROUP_LOOKUP_RE.search(question) or _PURCHASE_ORDER_ID_RE.search(question))
        and not _PROCEDURE_RE.search(question)
        and not _TROUBLESHOOT_RE.search(question)
        and not _DEFINITION_RE.search(question)
    )


def needs_live_department_lookup(question: str) -> bool:
    return bool(
        re.search(r"\bdepartments?\b", question, re.IGNORECASE)
        and _GROUP_LOOKUP_RE.search(question)
        and not _PROCEDURE_RE.search(question)
        and not _TROUBLESHOOT_RE.search(question)
        and not _DEFINITION_RE.search(question)
    )


def live_list_scope(question: str) -> str | None:
    """Return a live DocType only for a clear, explicit record-list request."""
    if (
        _COUNT_RE.search(question)
        or _PROCEDURE_RE.search(question)
        or _TROUBLESHOOT_RE.search(question)
        or _DEFINITION_RE.search(question)
    ):
        return None

    explicit_list_verb = bool(
        re.search(r"\b(?:list|enumerate)\b", question, re.IGNORECASE)
    )
    if needs_live_item_group_lookup(question) and (
        _ALL_RECORDS_RE.search(question)
        or explicit_list_verb
        or re.search(r"\bitem\s+groups?\b", question, re.IGNORECASE)
    ):
        return "Item Group"
    if needs_live_department_lookup(question) and (
        _ALL_RECORDS_RE.search(question)
        or explicit_list_verb
        or re.search(r"\bdepartments\b", question, re.IGNORECASE)
    ):
        return "Department"
    if needs_live_item_lookup(question) and (
        _ALL_RECORDS_RE.search(question)
        or explicit_list_verb
        or re.search(r"\bitems\b|\bitem\s+codes\b|\bskus\b", question, re.IGNORECASE)
    ):
        return "Item"
    return None


def live_doctype_target(
    question: str,
    *,
    complete_count_doctype: str | None = None,
) -> str | None:
    if complete_count_doctype is not None:
        return complete_count_doctype
    if live_status_count_target(question) is not None:
        return live_status_count_target(question)[0]
    count_scope = live_count_scope(question)
    if count_scope is not None:
        return None if count_scope == "unsupported" else count_scope
    if needs_live_bin_lookup(question):
        return "Bin"
    if needs_live_item_group_lookup(question):
        return "Item Group"
    if needs_live_item_lookup(question):
        return "Item"
    if needs_live_department_lookup(question):
        return "Department"
    if needs_live_material_request_lookup(question):
        return "Material Request"
    if needs_live_purchase_order_lookup(question):
        return "Purchase Order"
    return None


def needs_live_erp_clarification(question: str) -> bool:
    return bool(
        _LIVE_ERP_REQUEST_RE.search(question)
        and live_count_scope(question) is None
        and live_status_count_target(question) is None
        and not needs_live_bin_lookup(question)
        and not needs_live_item_group_lookup(question)
        and not needs_live_item_lookup(question)
        and not needs_live_material_request_lookup(question)
        and not needs_live_purchase_order_lookup(question)
        and not needs_live_department_lookup(question)
    )
