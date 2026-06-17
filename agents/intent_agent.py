import json
import re

from services.llm_service import get_structured_llm
from models.tool_models import (
    IntentExtraction,
    UserConstraints,
    ReasoningClassification,
)


class IntentAgent:
    """
    Agent 1 — Deep Intent Extraction & Reasoning Classification.

    Extracts far more than just a tool name:
      - Core intent (retrieve, compare, analyze, recommend, etc.)
      - Quantitative constraints (count, limits)
      - Formatting preferences (table, bullets, json)
      - Filtering constraints (domain, budget, difficulty)
      - Sorting / ranking instructions
      - Reasoning type classification
      - Comparison targets and evaluation criteria
      - Session-aware reference resolution

    Uses direct LLM invocation + manual JSON parsing for maximum
    compatibility with local Ollama models (avoids with_structured_output
    tool-calling mode which causes empty responses on llama3.2).
    """

    # Minimal safe defaults when the LLM returns incomplete JSON
    _SAFE_DEFAULT = IntentExtraction(
        core_intent="retrieve",
        tool_name=None,
        confidence=0.5,
        reasoning_classification=ReasoningClassification(
            reasoning_type="retrieval",
            requires_retrieval=False,
            explanation="Fallback: could not parse intent",
        ),
        reasoning="Intent extraction produced unparseable output.",
    )

    def __init__(self, tool_registry):
        self.llm = get_structured_llm()
        self.tool_registry = tool_registry

    def extract_intent(
        self,
        user_message: str,
        conversation_history: str = "",
        current_tool: str = None,
        active_entities: list = None,
        user_preferences: dict = None,
    ) -> IntentExtraction:
        """
        Analyze the user's message with full conversation context and extract:
        1. Core intent and tool selection
        2. All constraints (count, format, filters, sorting)
        3. Reasoning classification (retrieval vs comparison vs inference etc.)
        4. Comparison targets and evaluation criteria
        5. Session-aware reference resolution
        """
        tool_descriptions = self.tool_registry.get_all_tool_descriptions()

        # Build context sections
        context_section = ""
        if conversation_history:
            context_section = f"""
## Conversation History
Use this to understand references like "it", "that project", "the first two", "compare them", etc.
{conversation_history}
"""

        pending_section = ""
        if current_tool:
            pending_section = f"""
## Active Context
The user is currently providing information for a pending request.
Active tool context: '{current_tool}'.
If the user's message contains a UUID or field value, assume it's for this context's required fields.
Prioritize filling requirements before switching context.
"""

        entity_section = ""
        if active_entities:
            entity_lines = []
            for i, entity in enumerate(active_entities[:20], 1):
                label = (
                    entity.get("ProjectDescription")
                    or entity.get("Project")
                    or entity.get("ProjectRoleName")
                    or entity.get("ProjectElement")
                    or f"Entity {i}"
                )
                entity_lines.append(f"  {i}. {label}")
            entity_section = f"""
## Active Entities (from previous results)
The user may reference these by position ("first two", "the third one", "last three"):
{chr(10).join(entity_lines)}
"""

        prefs_section = ""
        if user_preferences:
            prefs_section = f"""
## Remembered User Preferences
{user_preferences}
Apply these defaults unless the user explicitly overrides them.
"""

        system_prompt = f"""You are an Intent Extraction & Reasoning Classification Agent for an SAP Project Management System.

## ABSOLUTE RULES — NEVER VIOLATE
- You are extracting structured intent data. This data is internal and never shown to users.
- NEVER include tool names, API names, endpoints, or backend service names in the 'reasoning' field.
- The 'reasoning' field should explain your understanding in natural, user-friendly language.

## Your Job
1. Determine the user's CORE INTENT (what they fundamentally want to achieve)
2. Select the appropriate data source tool IF retrieval is needed
3. Extract ALL constraints from the message:
   - Quantitative: "top 5", "only 3", "less than 10" → result_count
   - Formatting: "in a table", "as bullet points", "give me JSON" → output_format
   - Filtering: "AI projects only", "healthcare", "low budget" → filters
   - Sorting: "highest ROI", "easiest first", "by start date" → sort_by + sort_order
4. Classify the REASONING TYPE required:
   - retrieval: Simple data fetch ("list all projects", "show team members")
   - comparison: Side-by-side analysis ("compare X and Y", "rank these based on...")
   - inferential: Reasoning beyond data ("which would be least affected by...")
   - strategic: Market/ecosystem analysis ("lowest competition but highest growth")
   - hypothetical: Scenario analysis ("if GPU costs double, which remains feasible?")
5. Identify comparison targets if any ("the first two", "project A vs B")
6. Infer evaluation criteria dynamically from the query

## Available Data Sources
{tool_descriptions}

{context_section}
{pending_section}
{entity_section}
{prefs_section}

## Data Source Selection Rules — VERY IMPORTANT
- ALWAYS select a tool_name when the user wants to retrieve or list data from the system.
- tool_name should be null ONLY for pure reasoning on already-retrieved data (e.g. "compare the ones you just showed me").

Exact tool mapping (use the EXACT tool name string):
  "list all projects" / "show me projects" / "what projects exist" -> tool_name: "list_projects"
  "list team members" / "show members" / "who are the team members" -> tool_name: "list_team_members"
  "list roles" / "show project roles" / "what roles exist" -> tool_name: "list_project_roles"
  "list elements" / "show WBS" / "what elements are there" -> tool_name: "list_project_elements"
  "list block functions" / "show blocked functions" -> tool_name: "list_project_block_functions"
  "details of team member [UUID]" -> tool_name: "get_team_member", extracted_fields.TeamMemberUUID = the UUID
  "project for role [UUID]" -> tool_name: "get_project_from_role", extracted_fields.ProjectRoleUUID = the UUID
  "roles of project [UUID]" -> tool_name: "get_project_roles", extracted_fields.ProjectUUID = the UUID

- Collection tools (list_*) require NO fields — they return all records.
- UUIDs look like: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx (8-4-4-4-12 hex characters).
- If user provides a UUID without context and a tool context is pending, assign the UUID to that tool's required field.

## Constraint Extraction Rules
- result_count: Extract from ANY mention of a number tied to how many results the user wants. Examples: "top 5" → 5, "give me 3" → 3, "show me 2" → 2, "2 project roles" → 2, "only 1" → 1, "first 3" → 3. Do NOT default — set null if no count is mentioned.
- output_format: "table" → "table", "bullets"/"bullet points" → "bullet_points", "JSON" → "json", "brief"/"concise" → "concise", "detailed"/"comprehensive" → "detailed"
- filters: Extract domain/category/attribute filters as key-value pairs
- sort_by: Extract the sorting criterion in natural language
- sort_order: "highest"/"most"/"best" → "desc", "lowest"/"least"/"fewest" → "asc"

## Reasoning Classification Rules
- ALWAYS classify the reasoning type. This is mandatory.
- "retrieval" = user wants data from the system, no analysis needed
- "comparison" = user wants entities compared on specific metrics
- "inferential" = user asks questions requiring reasoning beyond explicit data
- "strategic" = user asks about market position, competition, growth potential
- "hypothetical" = user asks "what if" or scenario-based questions
- A query may need BOTH retrieval AND reasoning (e.g., "get top 5 projects and compare them")
- IMPORTANT: If the user asks to "define", "explain", "describe", or "what does X do" — set requires_inference=true. The SAP data does NOT contain descriptions or definitions, so inference from domain knowledge is required.

## Reference Resolution
- "the first two" / "first 3" → reference positions in active_entities
- "that project" / "the one above" → reference the most recent entity
- "compare them" / "rank those" → reference all active_entities
- Always set requires_memory=true when resolving references

## Current User Message
{user_message}

## Output Format — IMPORTANT
Respond ONLY with a single valid JSON object. No explanation, no markdown, no code fences.
The JSON must have exactly these fields:
{{
  "core_intent": "<retrieve|compare|summarize|analyze|recommend|report|list>",
  "tool_name": "<tool name or null>",
  "confidence": <0.0-1.0>,
  "extracted_fields": {{}},
  "constraints": {{
    "result_count": <integer or null>,
    "output_format": "<string or null>",
    "filters": {{}},
    "sort_by": "<string or null>",
    "sort_order": "<asc|desc>"
  }},
  "reasoning_classification": {{
    "reasoning_type": "<retrieval|comparison|inferential|strategic|hypothetical>",
    "requires_retrieval": <true|false>,
    "requires_comparison": <true|false>,
    "requires_inference": <true|false>,
    "requires_memory": <true|false>,
    "explanation": "<brief explanation>"
  }},
  "comparison_targets": [],
  "evaluation_criteria": [],
  "reasoning": "<natural language explanation of intent — NO tool/API names>"
}}
"""

        try:
            schema = IntentExtraction.model_json_schema()
            raw = self.llm.invoke_structured(system_prompt, schema=schema)
            return self._parse_and_validate(raw)
        except Exception as e:
            print(f"[IntentAgent] LLM call failed: {type(e).__name__}: {e}")
            raise

    # ── JSON parsing helpers ──────────────────────────────────────────

    def _parse_and_validate(self, raw: str) -> IntentExtraction:
        """
        Parse the raw LLM output into an IntentExtraction.
        Handles: pure JSON, JSON wrapped in markdown code fences, partial JSON.
        """
        # Strip markdown code fences if present
        cleaned = self._strip_code_fences(raw)

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            # Try to extract a JSON object using regex
            match = re.search(r'\{.*\}', cleaned, re.DOTALL)
            if match:
                try:
                    data = json.loads(match.group())
                except json.JSONDecodeError:
                    print(f"[IntentAgent] Could not parse JSON from: {cleaned[:200]}")
                    return self._SAFE_DEFAULT
            else:
                print(f"[IntentAgent] No JSON object found in: {cleaned[:200]}")
                return self._SAFE_DEFAULT

        # Ensure nested models have defaults if missing
        if "constraints" not in data:
            data["constraints"] = {}
        if "reasoning_classification" not in data:
            data["reasoning_classification"] = {
                "reasoning_type": "retrieval",
                "requires_retrieval": True,
            }

        try:
            return IntentExtraction.model_validate(data)
        except Exception as e:
            print(f"[IntentAgent] Pydantic validation failed: {e}\nData: {data}")
            # Try to salvage with partial data
            return IntentExtraction(
                core_intent=data.get("core_intent", "retrieve"),
                tool_name=data.get("tool_name"),
                confidence=float(data.get("confidence", 0.5)),
                reasoning=data.get("reasoning", ""),
                reasoning_classification=ReasoningClassification(
                    reasoning_type=data.get("reasoning_classification", {}).get(
                        "reasoning_type", "retrieval"
                    )
                ),
            )

    @staticmethod
    def _strip_code_fences(text: str) -> str:
        """Remove ``` or ```json code fence wrappers if present."""
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            # Remove first line (```json or ```) and last line (```)
            inner = lines[1:] if len(lines) > 1 else lines
            if inner and inner[-1].strip() == "```":
                inner = inner[:-1]
            text = "\n".join(inner).strip()
        return text
