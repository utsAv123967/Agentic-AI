import json
from typing import Any, Dict, List, Optional

from services.llm_service import get_llm
from models.tool_models import IntentExtraction


class ReasoningAgent:
    """
    Agent 3 — Reasoning & Synthesis Engine.

    Handles all non-trivial reasoning that goes beyond simple data retrieval:
      - Comparison: Structured side-by-side analysis with dynamic metrics
      - Inferential: World-knowledge reasoning beyond explicit project metadata
      - Strategic: Market analysis, competition, growth potential assessment
      - Hypothetical: Scenario analysis and simulation-style reasoning

    The agent receives:
      - The extracted intent with constraints and evaluation criteria
      - Raw tool output (evidence) if retrieval was performed
      - Session context (active entities, conversation history)

    It produces a REASONED SYNTHESIS — not a pass-through of data.
    """

    def __init__(self):
        self.llm = get_llm()

    def reason(
        self,
        intent: IntentExtraction,
        tool_data: Optional[Any] = None,
        active_entities: Optional[List[Dict]] = None,
        conversation_context: str = "",
    ) -> str:
        """
        Perform reasoning based on the classified reasoning type.

        Args:
            intent: The full extracted intent with constraints and classification.
            tool_data: Raw data from tool execution (evidence), if any.
            active_entities: Entities from session for reference resolution.
            conversation_context: Recent conversation history for context.

        Returns:
            Markdown-formatted reasoning result.
        """
        reasoning_type = intent.reasoning_classification.reasoning_type

        if reasoning_type == "comparison":
            return self._compare(intent, tool_data, active_entities, conversation_context)
        elif reasoning_type == "inferential":
            return self._infer(intent, tool_data, active_entities, conversation_context)
        elif reasoning_type == "strategic":
            return self._strategize(intent, tool_data, active_entities, conversation_context)
        elif reasoning_type == "hypothetical":
            return self._hypothesize(intent, tool_data, active_entities, conversation_context)
        else:
            # Fallback — general synthesis
            return self._synthesize(intent, tool_data, active_entities, conversation_context)

    # ── Comparison Mode ──────────────────────────────────────────────

    def _compare(
        self,
        intent: IntentExtraction,
        tool_data: Optional[Any],
        active_entities: Optional[List[Dict]],
        conversation_context: str,
    ) -> str:
        """Structured comparison of entities on dynamically extracted criteria."""

        entities_to_compare = self._resolve_comparison_targets(
            intent.comparison_targets, tool_data, active_entities
        )

        criteria = intent.evaluation_criteria or ["overall characteristics"]
        constraints = intent.constraints

        prompt = f"""You are an analytical comparison expert. Perform a structured comparison.

## ABSOLUTE RULES
- NEVER mention internal system details, tool names, APIs, or backend services.
- Present your analysis as if you are a knowledgeable business analyst.
- If data is insufficient for comparison, reason using your general knowledge about the domain.

## Comparison Request
The user wants to compare entities on these criteria: {', '.join(criteria)}

## Entities to Compare
{json.dumps(entities_to_compare, indent=2, default=str)}

## Conversation Context
{conversation_context}

## Constraints
- Output format: {constraints.output_format or 'auto-select best format for comparison'}
- Sort/rank by: {constraints.sort_by or 'not specified'}

## Instructions
1. Compare the entities on EACH specified criterion
2. If criteria are abstract (e.g., "scalability", "implementation complexity"), INFER reasonable assessments from the available data and your domain knowledge
3. Provide a clear recommendation or ranking if the user asked for one
4. Use the requested output format (default to a comparison table for structured comparisons)
5. Be specific and analytical — don't just list features, provide actionable insights
"""
        response = self.llm.invoke(prompt)
        return response.content

    # ── Inferential Mode ─────────────────────────────────────────────

    def _infer(
        self,
        intent: IntentExtraction,
        tool_data: Optional[Any],
        active_entities: Optional[List[Dict]],
        conversation_context: str,
    ) -> str:
        """Inference beyond explicit data using world knowledge."""

        data_context = self._format_data_context(tool_data, active_entities)
        criteria = intent.evaluation_criteria or []

        prompt = f"""You are an expert analyst performing inference that goes beyond explicit data.

## ABSOLUTE RULES
- NEVER mention internal system details, tool names, APIs, or backend services.
- Present your analysis as if you are a knowledgeable domain expert.

## User's Question (requires inference)
The user is asking about: {intent.reasoning}

## Available Data
{data_context}

## Inferred Evaluation Criteria
The following criteria are relevant but may NOT exist in the data — you must infer them:
{json.dumps(criteria, default=str)}

## Conversation Context
{conversation_context}

## Instructions
1. Analyze the available data
2. Apply your world knowledge to infer answers to criteria that aren't in the data
3. Consider factors like:
   - Supply chain dependencies
   - Technology maturity and adoption curves
   - Regulatory landscape
   - Market dynamics
   - Infrastructure requirements
   - Geopolitical risk exposure
4. Present your reasoning transparently — explain WHAT you're inferring and WHY
5. Distinguish between data-backed conclusions and inferred assessments
6. Be specific and actionable
"""
        response = self.llm.invoke(prompt)
        return response.content

    # ── Strategic Mode ───────────────────────────────────────────────

    def _strategize(
        self,
        intent: IntentExtraction,
        tool_data: Optional[Any],
        active_entities: Optional[List[Dict]],
        conversation_context: str,
    ) -> str:
        """Market analysis, competition assessment, growth potential reasoning."""

        data_context = self._format_data_context(tool_data, active_entities)
        criteria = intent.evaluation_criteria or []

        prompt = f"""You are a strategic business analyst providing market-aware project analysis.

## ABSOLUTE RULES
- NEVER mention internal system details, tool names, APIs, or backend services.
- Present your analysis as if you are a senior strategy consultant.

## Strategic Analysis Request
The user is asking about: {intent.reasoning}

## Available Project Data
{data_context}

## Evaluation Criteria
{json.dumps(criteria, default=str)}

## Conversation Context
{conversation_context}

## Instructions
1. Analyze the projects/entities from a STRATEGIC perspective
2. Consider:
   - Market positioning and competitive landscape
   - Growth potential and market size
   - Barriers to entry and moat potential
   - Technology trends and adoption lifecycle
   - Resource requirements vs. expected returns
   - Risk-reward profile
3. Provide actionable strategic recommendations
4. Rank or assess based on the user's criteria
5. Be specific — reference actual data points where available
"""
        response = self.llm.invoke(prompt)
        return response.content

    # ── Hypothetical Mode ────────────────────────────────────────────

    def _hypothesize(
        self,
        intent: IntentExtraction,
        tool_data: Optional[Any],
        active_entities: Optional[List[Dict]],
        conversation_context: str,
    ) -> str:
        """Scenario analysis and simulation-style reasoning."""

        data_context = self._format_data_context(tool_data, active_entities)
        criteria = intent.evaluation_criteria or []

        prompt = f"""You are a scenario analysis expert performing hypothetical reasoning.

## ABSOLUTE RULES
- NEVER mention internal system details, tool names, APIs, or backend services.
- Present your analysis as if you are a risk analyst.

## Hypothetical Scenario
The user is exploring: {intent.reasoning}

## Available Project Data
{data_context}

## Evaluation Criteria
{json.dumps(criteria, default=str)}

## Conversation Context
{conversation_context}

## Instructions
1. Clearly define the hypothetical scenario being analyzed
2. For EACH project/entity, assess:
   - Direct impact of the scenario
   - Indirect/cascading effects
   - Resilience factors
   - Mitigation options
3. Rank entities by their resilience to the scenario
4. Provide a clear conclusion with actionable insights
5. Distinguish between high-confidence and speculative assessments
6. Consider second-order effects and dependencies
"""
        response = self.llm.invoke(prompt)
        return response.content

    # ── General Synthesis (fallback) ─────────────────────────────────

    def _synthesize(
        self,
        intent: IntentExtraction,
        tool_data: Optional[Any],
        active_entities: Optional[List[Dict]],
        conversation_context: str,
    ) -> str:
        """General synthesis for queries that need reasoning but don't fit a specific type."""

        data_context = self._format_data_context(tool_data, active_entities)

        prompt = f"""You are an intelligent analyst providing synthesized insights.

## ABSOLUTE RULES
- NEVER mention internal system details, tool names, APIs, or backend services.
- Present your analysis naturally and professionally.

## User's Request
{intent.reasoning}

## Available Data
{data_context}

## Conversation Context
{conversation_context}

## Instructions
1. Analyze the available data in the context of the user's request
2. Provide reasoned insights — don't just repeat data
3. Add value through synthesis, pattern recognition, and domain knowledge
4. Be specific and actionable
"""
        response = self.llm.invoke(prompt)
        return response.content

    # ── Helpers ──────────────────────────────────────────────────────

    def _resolve_comparison_targets(
        self,
        targets: List[str],
        tool_data: Optional[Any],
        active_entities: Optional[List[Dict]],
    ) -> List[Dict]:
        """Resolve comparison target references to actual entity data."""

        # Determine the entity pool
        entities = []
        if tool_data:
            if isinstance(tool_data, dict) and "d" in tool_data:
                d = tool_data["d"]
                if "results" in d:
                    entities = d["results"]
                else:
                    entities = [d]
            elif isinstance(tool_data, list):
                entities = tool_data
        if not entities and active_entities:
            entities = active_entities

        if not entities:
            return []

        if not targets:
            return entities[:10]  # Default: compare first 10

        # Resolve references
        resolved = []
        for target in targets:
            target_lower = target.lower()
            if "first" in target_lower:
                n = self._extract_number(target_lower) or 2
                resolved.extend(entities[:n])
            elif "last" in target_lower:
                n = self._extract_number(target_lower) or 2
                resolved.extend(entities[-n:])
            elif "all" in target_lower:
                resolved.extend(entities)
            else:
                # Try to match by name/description
                for e in entities:
                    for v in e.values():
                        if isinstance(v, str) and target_lower in v.lower():
                            resolved.append(e)
                            break

        return resolved if resolved else entities[:5]

    def _format_data_context(
        self,
        tool_data: Optional[Any],
        active_entities: Optional[List[Dict]],
    ) -> str:
        """Format available data as context string for the LLM."""
        if tool_data:
            try:
                return json.dumps(tool_data, indent=2, default=str)[:8000]
            except (TypeError, ValueError):
                return str(tool_data)[:8000]
        if active_entities:
            try:
                return json.dumps(active_entities, indent=2, default=str)[:8000]
            except (TypeError, ValueError):
                return str(active_entities)[:8000]
        return "No data available. Use general knowledge to answer."

    @staticmethod
    def _extract_number(text: str) -> Optional[int]:
        """Extract a number from text like 'first two', 'first 3'."""
        word_to_num = {
            "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        }
        for word, num in word_to_num.items():
            if word in text:
                return num
        import re
        nums = re.findall(r'\d+', text)
        return int(nums[0]) if nums else None
