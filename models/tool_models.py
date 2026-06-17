from pydantic import BaseModel, Field
from typing import Dict, List, Optional, Any
from datetime import datetime


# ═══════════════════════════════════════════════════════════════════════
# Tool Definition (unchanged)
# ═══════════════════════════════════════════════════════════════════════

class ToolDefinition(BaseModel):
    """Declarative tool schema used by the registry."""
    name: str
    description: str
    required_fields: List[str] = Field(default_factory=list)
    optional_fields: List[str] = Field(default_factory=list)
    endpoint_template: str
    is_collection: bool = Field(default=False, description="True if this queries a collection (supports $filter, $top, etc.)")
    filterable_by: List[str] = Field(default_factory=list, description="Fields that can be used in $filter for collection endpoints")


# ═══════════════════════════════════════════════════════════════════════
# Rich Intent Extraction Models
# ═══════════════════════════════════════════════════════════════════════

class UserConstraints(BaseModel):
    """All constraints dynamically extracted from the user's prompt."""
    result_count: Optional[int] = Field(
        default=None,
        description="Number of results requested: 'top 5' → 5, 'only 3' → 3. None if unspecified."
    )
    output_format: Optional[str] = Field(
        default=None,
        description="Requested output format: 'table', 'bullet_points', 'json', 'concise', 'detailed', 'markdown'. None if unspecified."
    )
    filters: Dict[str, str] = Field(
        default_factory=dict,
        description="Domain/category filters: {'domain': 'AI', 'budget': 'low', 'difficulty': 'beginner'}"
    )
    sort_by: Optional[str] = Field(
        default=None,
        description="Sorting criterion: 'highest ROI', 'easiest implementation', 'latest start date'"
    )
    sort_order: str = Field(
        default="desc",
        description="Sort direction: 'asc' or 'desc'"
    )


class ReasoningClassification(BaseModel):
    """Classifies the type of reasoning required to answer the query."""
    reasoning_type: str = Field(
        description="Primary reasoning type: 'retrieval' | 'comparison' | 'inferential' | 'strategic' | 'hypothetical'"
    )
    requires_retrieval: bool = Field(
        default=True,
        description="Whether tool/database retrieval is needed"
    )
    requires_comparison: bool = Field(
        default=False,
        description="Whether structured comparison between entities is needed"
    )
    requires_inference: bool = Field(
        default=False,
        description="Whether inference beyond explicit data is needed"
    )
    requires_memory: bool = Field(
        default=False,
        description="Whether session context / previous results are needed"
    )
    explanation: str = Field(
        default="",
        description="Brief explanation of why this reasoning type was classified"
    )


class IntentExtraction(BaseModel):
    """
    Full intent extraction — the primary model for understanding user queries.
    Replaces the old flat ToolSelection with deep constraint/reasoning extraction.
    """
    core_intent: str = Field(
        description="High-level intent: 'retrieve' | 'compare' | 'summarize' | 'analyze' | 'recommend' | 'report' | 'list'"
    )
    tool_name: Optional[str] = Field(
        default=None,
        description="The SAP tool to invoke, if retrieval is needed. None for pure reasoning queries."
    )
    confidence: float = Field(
        description="Confidence score between 0.0 and 1.0"
    )
    extracted_fields: Dict[str, str] = Field(
        default_factory=dict,
        description="Tool-specific fields extracted from the prompt (e.g. UUIDs)"
    )
    constraints: UserConstraints = Field(
        default_factory=UserConstraints,
        description="All quantitative, formatting, filtering, and sorting constraints"
    )
    reasoning_classification: ReasoningClassification = Field(
        default_factory=lambda: ReasoningClassification(reasoning_type="retrieval"),
        description="Classification of what reasoning this query requires"
    )
    comparison_targets: List[str] = Field(
        default_factory=list,
        description="References to entities being compared: 'first two', 'project A vs B', etc."
    )
    evaluation_criteria: List[str] = Field(
        default_factory=list,
        description="Dynamically inferred evaluation metrics: 'scalability', 'implementation complexity', etc."
    )
    reasoning: str = Field(
        default="",
        description="Brief explanation of intent extraction decisions"
    )


# ═══════════════════════════════════════════════════════════════════════
# Legacy ToolSelection (kept for backward compatibility during migration)
# ═══════════════════════════════════════════════════════════════════════

class ToolSelection(BaseModel):
    """LLM-structured output for intent extraction (legacy)."""
    tool_name: str = Field(description="The exact name of the tool selected.")
    confidence: float = Field(description="Confidence score between 0.0 and 1.0.")
    extracted_fields: Dict[str, str] = Field(
        default_factory=dict,
        description="Dictionary of required fields extracted from the prompt."
    )
    reasoning: str = Field(
        default="",
        description="Brief explanation of why this tool was selected and what fields were found."
    )


# ═══════════════════════════════════════════════════════════════════════
# Conversation & Session Models
# ═══════════════════════════════════════════════════════════════════════

class ConversationMessage(BaseModel):
    """A single message in the conversation history."""
    role: str = Field(description="'user' or 'assistant'")
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class SessionState(BaseModel):
    """
    Server-side session state for a single user session.
    Extended with entity tracking, preferences, and active constraints.
    """
    session_id: str
    conversation_history: List[ConversationMessage] = Field(default_factory=list)
    current_tool: Optional[str] = None
    extracted_fields: Dict[str, str] = Field(default_factory=dict)
    verbosity: str = "concise"
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_active: datetime = Field(default_factory=datetime.utcnow)

    # ── Entity Tracking (new) ────────────────────────────────────────
    active_entities: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Entities from the last tool result, indexed for reference resolution"
    )
    last_results: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Raw results from the last tool execution"
    )
    active_filters: Dict[str, str] = Field(
        default_factory=dict,
        description="Currently active domain/category filters"
    )
    comparison_targets: List[Any] = Field(
        default_factory=list,
        description="Entities selected for active comparison"
    )
    user_preferences: Dict[str, str] = Field(
        default_factory=dict,
        description="Remembered formatting and verbosity preferences"
    )
    active_constraints: Dict[str, Any] = Field(
        default_factory=dict,
        description="Currently active quantitative/sorting constraints"
    )


# ═══════════════════════════════════════════════════════════════════════
# API Contracts
# ═══════════════════════════════════════════════════════════════════════

class ChatRequest(BaseModel):
    """Typed API contract for POST /chat."""
    message: str
    session_id: Optional[str] = None
    verbosity: str = "concise"


class ChatResponse(BaseModel):
    """Typed API contract for chat responses."""
    session_id: str
    status: str  # "pending_fields" | "completed" | "error"
    response: Optional[str] = None


class InspectorData(BaseModel):
    """Debug/inspector data — separated from user-facing response."""
    tool_selected: Optional[str] = None
    reasoning: Optional[str] = None
    confidence: Optional[float] = None
    reasoning_type: Optional[str] = None
    core_intent: Optional[str] = None
    missing_fields: List[str] = Field(default_factory=list)
    extracted_fields: Dict[str, str] = Field(default_factory=dict)
    constraints: Optional[Dict[str, Any]] = None
    evaluation_criteria: List[str] = Field(default_factory=list)
    endpoint_called: Optional[str] = None
    raw_response: Optional[Any] = None
