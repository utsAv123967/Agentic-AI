from services.llm_service import get_llm
from models.tool_models import ToolSelection


class IntentAgent:
    """
    Agent 1 — Intent Understanding & Tool Selection.

    Receives the full conversation history for context-aware understanding.
    Uses structured LLM output to deterministically select tools and extract fields.
    """

    def __init__(self, tool_registry):
        self.llm = get_llm()
        self.tool_registry = tool_registry

    def extract_intent(
        self,
        user_message: str,
        conversation_history: str = "",
        current_tool: str = None,
    ) -> ToolSelection:
        """
        Analyze the user's message (with full conversation context) and determine:
        1. Which SAP tool to invoke
        2. What fields were provided
        3. Reasoning for the decision
        """
        tool_descriptions = self.tool_registry.get_all_tool_descriptions()

        # Build context-aware prompt
        context_section = ""
        if conversation_history:
            context_section = f"""
## Conversation History (for context — understand references like "it", "that project", etc.)
{conversation_history}
"""

        pending_section = ""
        if current_tool:
            pending_section = f"""
## Active Context
The user is currently providing information for the tool: '{current_tool}'.
If the user's message contains a UUID or field value, assume it's for this tool's required fields.
Prioritize filling this tool's requirements before switching to a different tool.
"""

        system_prompt = f"""You are an Intent Extraction Agent for an SAP Project Management System.

## Your Job
1. Analyze the user's latest message and determine which SAP tool they need.
2. Extract any field values (especially UUIDs) mentioned in the message.
3. Provide brief reasoning for your decision.

## Available Tools
{tool_descriptions}

{context_section}
{pending_section}

## Rules
- If the user provides just a UUID without other context, and a tool is currently pending, assign the UUID to that tool's required field.
- If the user asks about "the project" and provides a TeamMemberUUID, select get_project_from_team_member.
- If the user mentions "roles" and provides a ProjectUUID, select get_project_roles.
- UUIDs look like: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx (8-4-4-4-12 hex characters).
- Be precise with field names — they must match exactly (e.g., TeamMemberUUID, ProjectUUID, ProjectRoleUUID, ProjectElementUUID, BusinessPartnerUUID).

## Collection Tools Rules
- Tools marked as "Collection query" (list_team_members, list_project_elements, list_project_roles) do NOT require any fields — they can list ALL records.
- If the user says "list all team members" or "show all roles", select the collection tool with empty extracted_fields.
- If the user says "list team members for project X", select the collection tool AND extract the filter field (e.g., ProjectUUID).
- Use collection tools (list_*) when the user wants to browse/search/list multiple records.
- Use single-entity tools (get_*) when the user wants details about ONE specific entity by its UUID.

## Current User Message
{user_message}
"""

        structured_llm = self.llm.with_structured_output(ToolSelection)
        return structured_llm.invoke(system_prompt)
