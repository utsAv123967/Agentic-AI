import re
from typing import Optional, Dict, Any

from services.llm_service import get_llm
from models.tool_models import UserConstraints


class OutputAgent:
    """
    Agent 4 — Output Enforcement & Safety Guard.

    Final-stage agent that ensures every response:
      1. Contains NO internal system details (tool names, APIs, endpoints, UUIDs, traces)
      2. Respects result count limits from user constraints
      3. Respects formatting preferences (table, bullets, JSON, concise, detailed)
      4. Replaces technical errors with natural language
      5. Is clear, professional, and user-facing

    This agent acts as the last safety gate before a response reaches the user.
    """

    # Patterns that should NEVER appear in user-facing output
    LEAK_PATTERNS = [
        r"A_Enterprise\w+",                        # SAP entity set names
        r"API_ENTERPRISE_PROJECT_SRV",              # SAP service name
        r"\$top=\d+",                               # OData query params
        r"\$filter=",                               # OData filter
        r"\$select=",                               # OData select
        r"\$format=",                               # OData format
        r"guid'[a-f0-9\-]+'",                       # OData GUID wrapper
        r"get_\w+|list_\w+",                        # Internal tool names
        r"tool_name|tool_selected|endpoint_template", # Schema field names
        r"ToolSelection|IntentExtraction|ToolDefinition", # Model class names
        r"SAPService|ToolRegistry|OrchestrationEngine",   # Service class names
        r"IntentAgent|SummarizationAgent|ReasoningAgent",  # Agent class names
        r"flask|langchain|pydantic",                # Framework names
        r"traceback|Traceback|stack trace",         # Error traces
        r"\.py\b",                                  # Python file references
        r"localhost:\d+",                            # Local server
        r"sandbox\.api\.sap\.com",                  # SAP sandbox URL
    ]

    def __init__(self):
        self.llm = get_llm()
        self._leak_regex = re.compile(
            "|".join(f"({p})" for p in self.LEAK_PATTERNS),
            re.IGNORECASE
        )

    def enforce(
        self,
        raw_response: str,
        constraints: Optional[UserConstraints] = None,
        is_error: bool = False,
    ) -> str:
        """
        Apply output enforcement to the response.

        Args:
            raw_response: The raw response from summarization or reasoning agents.
            constraints: User constraints to enforce (count, format, etc.).
            is_error: Whether this is an error response that needs sanitization.

        Returns:
            Clean, enforced, user-facing response string.
        """
        if is_error:
            return self._sanitize_error(raw_response)

        # Step 1: Check for and remove any internal leakage
        cleaned = self._strip_leaks(raw_response)

        # Step 2: If significant leaks were found, re-generate via LLM
        if cleaned != raw_response:
            cleaned = self._regenerate_clean(raw_response, constraints)

        # Step 3: Final regex pass to catch anything remaining
        cleaned = self._strip_leaks(cleaned)

        return cleaned

    def _strip_leaks(self, text: str) -> str:
        """Remove any patterns that indicate internal system detail leakage."""
        return self._leak_regex.sub("", text)

    def _sanitize_error(self, error_message: str) -> str:
        """Convert a technical error into a user-friendly message."""
        error_lower = error_message.lower()

        if "timeout" in error_lower:
            return "I'm having trouble retrieving that information right now. Could you try a more specific request, or try again in a moment?"
        elif "404" in error_lower or "not found" in error_lower:
            return "I couldn't find the information you're looking for. Could you double-check the details and try again?"
        elif "401" in error_lower or "403" in error_lower or "unauthorized" in error_lower:
            return "I don't have access to that information right now. Please check your permissions or try again later."
        elif "connection" in error_lower or "network" in error_lower:
            return "I'm having trouble connecting to the data source. Please try again in a moment."
        elif "sap" in error_lower or "api" in error_lower:
            return "I encountered an issue retrieving your data. Could you try rephrasing your request or try again shortly?"
        else:
            # Generic safe error
            return "I ran into an issue processing your request. Could you try rephrasing it?"

    def _regenerate_clean(
        self,
        raw_response: str,
        constraints: Optional[UserConstraints],
    ) -> str:
        """Use LLM to regenerate a clean version that removes any leaked details."""
        format_instruction = ""
        if constraints:
            if constraints.result_count:
                format_instruction += f"\n- Show EXACTLY {constraints.result_count} results"
            if constraints.output_format:
                format_instruction += f"\n- Format as: {constraints.output_format}"

        prompt = f"""Rewrite the following response to remove ANY references to internal systems, tools, APIs, 
endpoints, database schemas, service names, or technical implementation details.

Keep the informational content intact but present it as if you are a knowledgeable analyst 
speaking directly to a business user.

{format_instruction}

## Original Response
{raw_response}

## Rules
- Remove all tool names (e.g., get_project_roles, list_team_members)
- Remove all API references (e.g., A_EnterpriseProject, API_ENTERPRISE_PROJECT_SRV)
- Remove all endpoint URLs
- Remove all OData query parameters ($top, $filter, $select)
- Remove all framework/library references (flask, langchain, pydantic)
- Keep the actual business information and insights
- Maintain the same general structure and formatting
"""
        response = self.llm.invoke(prompt)
        return response.content
