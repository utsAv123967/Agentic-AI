from pydantic import BaseModel, Field
from typing import Dict, List, Optional
from datetime import datetime


class ToolSelection(BaseModel):
    """LLM-structured output for intent extraction."""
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


class ToolDefinition(BaseModel):
    """Declarative tool schema used by the registry."""
    name: str
    description: str
    required_fields: List[str] = Field(default_factory=list)
    optional_fields: List[str] = Field(default_factory=list)
    endpoint_template: str
    is_collection: bool = Field(default=False, description="True if this queries a collection (supports $filter, $top, etc.)")
    filterable_by: List[str] = Field(default_factory=list, description="Fields that can be used in $filter for collection endpoints")


class ConversationMessage(BaseModel):
    """A single message in the conversation history."""
    role: str = Field(description="'user' or 'assistant'")
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class SessionState(BaseModel):
    """Server-side session state for a single user session."""
    session_id: str
    conversation_history: List[ConversationMessage] = Field(default_factory=list)
    current_tool: Optional[str] = None
    extracted_fields: Dict[str, str] = Field(default_factory=dict)
    verbosity: str = "concise"
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_active: datetime = Field(default_factory=datetime.utcnow)


class ChatRequest(BaseModel):
    """Typed API contract for POST /chat."""
    message: str
    session_id: Optional[str] = None
    verbosity: str = "concise"


class ChatResponse(BaseModel):
    """Typed API contract for chat responses."""
    session_id: str
    status: str  # "pending_fields" | "completed" | "error"
    tool_selected: Optional[str] = None
    reasoning: Optional[str] = None
    confidence: Optional[float] = None
    missing_fields: List[str] = Field(default_factory=list)
    extracted_fields: Dict[str, str] = Field(default_factory=dict)
    response: Optional[str] = None
    summary: Optional[str] = None
    endpoint_called: Optional[str] = None
    raw_response: Optional[dict] = None
