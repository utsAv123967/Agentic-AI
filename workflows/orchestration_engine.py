import time
import json
from typing import Any, Dict, List, Optional

from tools.tool_registry import ToolRegistry
from agents.intent_agent import IntentAgent
from agents.summarization_agent import SummarizationAgent
from agents.reasoning_agent import ReasoningAgent
from agents.output_agent import OutputAgent
from services.sap_service import SAPService
from memory.session_memory import SessionMemory
from eval.agent_logger import agent_logger, AgentLogger
from models.tool_models import IntentExtraction, InspectorData


class OrchestrationEngine:
    """
    Central orchestrator implementing the full 11-step processing pipeline:

      1. User Query
      2. Intent + Constraint Extraction
      3. Reasoning Classification
      4. Missing Field Validation
      5. Session Context Retrieval
      6. Execution Planning
      7. Tool/Data Retrieval
      8. LLM Reasoning & Synthesis
      9. Formatter / Summarizer
     10. Output Enforcement
     11. Final User Response

    Key principles:
      - Tools provide FACTS; the LLM provides JUDGMENT and SYNTHESIS.
      - Tool output = evidence for reasoning, NOT the final answer.
      - All constraints (count, format, filters, sorting) resolve dynamically.
      - Internal details are NEVER exposed to the user.
      - Entity tracking enables multi-turn reference resolution.
    """

    DEFAULT_RESULT_LIMIT = 10

    # ── ANSI colour helpers (no extra deps) ──────────────────────────
    _C = {
        "reset": "\033[0m",  "bold": "\033[1m",
        "cyan":  "\033[96m", "green": "\033[92m",
        "yellow":"\033[93m", "red":   "\033[91m",
        "blue":  "\033[94m", "grey":  "\033[90m",
        "magenta": "\033[95m",
    }

    def __init__(self):
        self.registry = ToolRegistry()
        self.intent_agent = IntentAgent(self.registry)
        self.summarizer = SummarizationAgent()
        self.reasoning_agent = ReasoningAgent()
        self.output_agent = OutputAgent()
        self.sap = SAPService()
        self.memory = SessionMemory()

    # ── Console logger ────────────────────────────────────────────────
    @classmethod
    def _log(cls, step: int, emoji: str, title: str, data: dict = None, colour: str = "cyan"):
        """Print a formatted pipeline step to the terminal."""
        c = cls._C
        sep = c[colour] + "─" * 60 + c["reset"]
        header = f"{c['bold']}{c[colour]}[STEP {step}] {emoji}  {title}{c['reset']}"
        print(f"\n{sep}")
        print(header)
        if data:
            for k, v in data.items():
                if v is None or v == [] or v == {}:
                    continue
                val_str = json.dumps(v, default=str) if isinstance(v, (dict, list)) else str(v)
                # Truncate long values
                if len(val_str) > 200:
                    val_str = val_str[:200] + "…"
                print(f"  {c['grey']}{k:<22}{c['reset']}{val_str}")
        print(sep)

    def handle_chat(self, user_message: str, session_id: str = None, verbosity: str = "concise"):
        """
        Main entry point — implements the full 11-step pipeline.

        Returns:
            dict with 'session_id', 'status', 'response' (user-facing),
            and '_inspector' (debug data, separated from user response).
        """

        # ══════════════════════════════════════════════════════════════
        # STEP 1: Session Management
        # ══════════════════════════════════════════════════════════════
        session = self.memory.get_or_create_session(session_id)
        sid = session.session_id
        session.verbosity = verbosity
        self.memory.add_message(sid, "user", user_message)
        self._log(1, "💬", "USER MESSAGE", {
            "message": user_message,
            "session": sid[:8] + "…",
            "verbosity": verbosity,
        }, colour="blue")

        # ══════════════════════════════════════════════════════════════
        # STEP 2 & 3: Intent + Constraint Extraction + Reasoning Classification
        # ══════════════════════════════════════════════════════════════
        conversation_text = self.memory.get_conversation_text(sid)
        active_entities = self.memory.get_active_entities(sid)
        user_prefs = self.memory.get_user_preferences(sid)

        start = AgentLogger.measure_latency()
        try:
            intent = self.intent_agent.extract_intent(
                user_message=user_message,
                conversation_history=conversation_text,
                current_tool=session.current_tool,
                active_entities=active_entities,
                user_preferences=user_prefs if user_prefs else None,
            )
        except Exception as e:
            print(f"[ERROR] Intent extraction failed: {type(e).__name__}: {e}")
            agent_logger.log_event(
                event_type="intent_extraction",
                session_id=sid,
                input_data={"message": user_message},
                error=str(e),
            )
            error_msg = self.output_agent.enforce(str(e), is_error=True)
            self.memory.add_message(sid, "assistant", error_msg)
            return {
                "session_id": sid,
                "status": "error",
                "response": error_msg,
                "_inspector": InspectorData().model_dump(),
            }

        intent_latency = (time.perf_counter() - start) * 1000

        # ── Rich console log for intent extraction ────────────────────
        self._log(2, "🧠", "INTENT AGENT OUTPUT", {
            "core_intent":      intent.core_intent,
            "tool_selected":    intent.tool_name or "(none — pure reasoning)",
            "confidence":       f"{intent.confidence * 100:.0f}%",
            "reasoning_type":   intent.reasoning_classification.reasoning_type,
            "requires_retrieval": intent.reasoning_classification.requires_retrieval,
            "requires_comparison": intent.reasoning_classification.requires_comparison,
            "requires_inference":  intent.reasoning_classification.requires_inference,
            "extracted_fields": intent.extracted_fields or "(none)",
            "constraints":      {k: v for k, v in intent.constraints.model_dump().items() if v not in (None, [], {}, "desc")},
            "comparison_targets": intent.comparison_targets or "(none)",
            "evaluation_criteria": intent.evaluation_criteria or "(none)",
            "reasoning":        intent.reasoning,
            "latency":          f"{intent_latency:.0f} ms",
        }, colour="cyan")

        agent_logger.log_event(
            event_type="intent_extraction",
            session_id=sid,
            input_data={"message": user_message, "current_tool": session.current_tool},
            output_data={
                "core_intent": intent.core_intent,
                "tool_name": intent.tool_name,
                "confidence": intent.confidence,
                "extracted_fields": intent.extracted_fields,
                "reasoning_type": intent.reasoning_classification.reasoning_type,
                "constraints": intent.constraints.model_dump(),
                "comparison_targets": intent.comparison_targets,
                "evaluation_criteria": intent.evaluation_criteria,
                "reasoning": intent.reasoning,
            },
            latency_ms=round(intent_latency, 2),
            tool_selected=intent.tool_name,
            confidence=intent.confidence,
        )

        # ══════════════════════════════════════════════════════════════
        # STEP 4: Store user preferences if format was specified
        # ══════════════════════════════════════════════════════════════
        if intent.constraints.output_format:
            self.memory.update_user_preferences(sid, {
                "output_format": intent.constraints.output_format
            })

        # ══════════════════════════════════════════════════════════════
        # STEP 5: Execution Planning — decide what needs to happen
        # ══════════════════════════════════════════════════════════════
        rc = intent.reasoning_classification
        needs_retrieval = rc.requires_retrieval and intent.tool_name is not None
        needs_reasoning = (
            rc.requires_comparison or
            rc.requires_inference or
            rc.reasoning_type in ("comparison", "inferential", "strategic", "hypothetical")
        )
        needs_memory = rc.requires_memory

        # ══════════════════════════════════════════════════════════════
        # STEP 6: If retrieval is needed, validate fields
        # ══════════════════════════════════════════════════════════════
        tool_def = None
        if needs_retrieval:
            tool_def = self.registry.get_tool(intent.tool_name)

            if not tool_def:
                # Tool not found — try to handle gracefully
                if needs_reasoning and (active_entities or needs_memory):
                    # Can still reason over existing data
                    needs_retrieval = False
                else:
                    error_msg = "I couldn't determine what information you need. Could you be more specific about what you're looking for?"
                    self.memory.add_message(sid, "assistant", error_msg)
                    return {
                        "session_id": sid,
                        "status": "error",
                        "response": error_msg,
                        "_inspector": InspectorData(
                            tool_selected=intent.tool_name,
                            reasoning=intent.reasoning,
                            confidence=intent.confidence,
                            reasoning_type=rc.reasoning_type,
                            core_intent=intent.core_intent,
                        ).model_dump(),
                    }

            if tool_def:
                # Merge existing session fields with newly extracted fields
                current_fields = {**session.extracted_fields, **intent.extracted_fields}

                # Check for missing required fields
                missing_fields = [f for f in tool_def.required_fields if f not in current_fields]

                if missing_fields:
                    self.memory.update_tool_state(sid, intent.tool_name, current_fields)

                    # Natural language field request — NEVER mention tool names
                    response_msg = self._build_field_request(missing_fields)
                    self.memory.add_message(sid, "assistant", response_msg)

                    return {
                        "session_id": sid,
                        "status": "pending_fields",
                        "response": response_msg,
                        "_inspector": InspectorData(
                            tool_selected=intent.tool_name,
                            reasoning=intent.reasoning,
                            confidence=intent.confidence,
                            reasoning_type=rc.reasoning_type,
                            core_intent=intent.core_intent,
                            missing_fields=missing_fields,
                            extracted_fields=current_fields,
                        ).model_dump(),
                    }
        elif not needs_reasoning:
            # No retrieval and no reasoning — probably a conversational query
            # or the intent agent couldn't determine a tool
            if active_entities or needs_memory:
                needs_reasoning = True
            else:
                error_msg = "I'm not sure what you're looking for. Could you provide more details about what information you need?"
                self.memory.add_message(sid, "assistant", error_msg)
                return {
                    "session_id": sid,
                    "status": "error",
                    "response": error_msg,
                    "_inspector": InspectorData(
                        reasoning=intent.reasoning,
                        confidence=intent.confidence,
                        reasoning_type=rc.reasoning_type,
                        core_intent=intent.core_intent,
                    ).model_dump(),
                }

        # ══════════════════════════════════════════════════════════════
        # STEP 7: Tool/Data Retrieval (if needed)
        # ══════════════════════════════════════════════════════════════
        raw_response = None
        endpoint_called = None

        if needs_retrieval and tool_def:
            current_fields = {**session.extracted_fields, **intent.extracted_fields}
            endpoint = self._build_endpoint(tool_def, current_fields, intent.constraints)
            endpoint_called = endpoint

            self._log(7, "🔧", "SAP TOOL EXECUTION", {
                "tool":     intent.tool_name,
                "endpoint": endpoint,
                "fields":   current_fields or "(no filter)",
            }, colour="yellow")

            start = AgentLogger.measure_latency()
            raw_response = self.sap.execute_get(endpoint)
            exec_latency = (time.perf_counter() - start) * 1000

            has_error = "error" in raw_response

            # Log SAP result
            if has_error:
                self._log(7, "❌", "SAP TOOL ERROR", {
                    "error":   raw_response.get("error"),
                    "latency": f"{exec_latency:.0f} ms",
                }, colour="red")
            else:
                # Count results for display
                d = raw_response.get("d", {})
                results = d.get("results", [d]) if isinstance(d, dict) else []
                self._log(7, "✅", "SAP TOOL RESULT", {
                    "records_returned": len(results) if isinstance(results, list) else 1,
                    "latency":          f"{exec_latency:.0f} ms",
                }, colour="green")

            agent_logger.log_event(
                event_type="tool_execution",
                session_id=sid,
                input_data={"endpoint": endpoint, "fields": current_fields},
                output_data={"has_error": has_error},
                latency_ms=round(exec_latency, 2),
                tool_selected=intent.tool_name,
                error=raw_response.get("error") if has_error else None,
            )

            if has_error:
                error_msg = self.output_agent.enforce(
                    raw_response.get("error", "Unknown error"), is_error=True
                )
                self.memory.add_message(sid, "assistant", error_msg)
                self.memory.clear_tool_state(sid)
                return {
                    "session_id": sid,
                    "status": "error",
                    "response": error_msg,
                    "_inspector": InspectorData(
                        tool_selected=intent.tool_name,
                        endpoint_called=endpoint_called,
                        raw_response=raw_response,
                    ).model_dump(),
                }

            # Store entities for future reference resolution
            entities = self._extract_entities(raw_response)
            self.memory.store_result_entities(sid, entities)

        # ══════════════════════════════════════════════════════════════
        # STEP 8: LLM Reasoning & Synthesis (if needed)
        # ══════════════════════════════════════════════════════════════
        reasoning_result = None

        if needs_reasoning:
            start = AgentLogger.measure_latency()
            reasoning_result = self.reasoning_agent.reason(
                intent=intent,
                tool_data=raw_response,
                active_entities=active_entities if needs_memory else None,
                conversation_context=conversation_text,
            )
            reason_latency = (time.perf_counter() - start) * 1000

            self._log(8, "⚙️", "REASONING AGENT", {
                "reasoning_type":    rc.reasoning_type,
                "comparison_targets": intent.comparison_targets,
                "evaluation_criteria": intent.evaluation_criteria,
                "latency":           f"{reason_latency:.0f} ms",
            }, colour="magenta")

            agent_logger.log_event(
                event_type="reasoning",
                session_id=sid,
                input_data={
                    "reasoning_type": rc.reasoning_type,
                    "comparison_targets": intent.comparison_targets,
                    "evaluation_criteria": intent.evaluation_criteria,
                },
                latency_ms=round(reason_latency, 2),
                tool_selected=intent.tool_name,
            )

        # ══════════════════════════════════════════════════════════════
        # STEP 9: Formatter / Summarizer
        # ══════════════════════════════════════════════════════════════
        start = AgentLogger.measure_latency()

        if reasoning_result and not needs_retrieval:
            # Pure reasoning — the reasoning result IS the response
            summary = reasoning_result
        elif reasoning_result and raw_response:
            # Retrieval + reasoning — summarize with reasoning incorporated
            summary = self.summarizer.summarize(
                raw_json=raw_response,
                verbosity=verbosity,
                constraints=intent.constraints,
                reasoning_result=reasoning_result,
                user_query=user_message,
            )
        elif raw_response:
            # Pure retrieval — just summarize the data
            summary = self.summarizer.summarize(
                raw_json=raw_response,
                verbosity=verbosity,
                constraints=intent.constraints,
                user_query=user_message,
            )
        else:
            summary = "I couldn't find any relevant information for your request."

        summ_latency = (time.perf_counter() - start) * 1000

        self._log(9, "📝", "SUMMARIZATION", {
            "format":       verbosity,
            "response_len": f"{len(summary)} chars",
            "latency":      f"{summ_latency:.0f} ms",
            "preview":      summary[:200] if summary else "(empty)",
        }, colour="blue")

        agent_logger.log_event(
            event_type="summarization",
            session_id=sid,
            input_data={
                "verbosity": verbosity,
                "has_reasoning": reasoning_result is not None,
                "constraints": intent.constraints.model_dump(),
            },
            latency_ms=round(summ_latency, 2),
            tool_selected=intent.tool_name,
        )

        # ══════════════════════════════════════════════════════════════
        # STEP 10: Output Enforcement
        # ══════════════════════════════════════════════════════════════
        enforced_summary = self.output_agent.enforce(
            summary, constraints=intent.constraints
        )

        # Store active constraints for cross-turn carry-over
        self.memory.store_active_constraints(sid, intent.constraints.model_dump())

        # ══════════════════════════════════════════════════════════════
        # STEP 11: Final User Response
        # ══════════════════════════════════════════════════════════════
        self.memory.add_message(sid, "assistant", enforced_summary)
        self.memory.clear_tool_state(sid)
        total_ms = (time.perf_counter() - start) * 1000
        self._log(11, "✅", "FINAL RESPONSE SENT", {
            "status":      "completed",
            "response_len": f"{len(enforced_summary)} chars",
        }, colour="green")

        return {
            "session_id": sid,
            "status": "completed",
            "response": enforced_summary,
            "_inspector": InspectorData(
                tool_selected=intent.tool_name,
                reasoning=intent.reasoning,
                confidence=intent.confidence,
                reasoning_type=rc.reasoning_type,
                core_intent=intent.core_intent,
                extracted_fields=intent.extracted_fields,
                constraints=intent.constraints.model_dump(),
                evaluation_criteria=intent.evaluation_criteria,
                endpoint_called=endpoint_called,
                raw_response=raw_response,
            ).model_dump(),
        }

    def execute_tool(self, tool_name: str, fields: dict, verbosity: str = "concise"):
        """
        Direct tool execution endpoint (for programmatic access).
        Does not require a session.
        """
        tool_def = self.registry.get_tool(tool_name)
        if not tool_def:
            return {
                "session_id": "direct-call",
                "status": "error",
                "response": "The requested operation is not available.",
            }

        from models.tool_models import UserConstraints
        endpoint = self._build_endpoint(tool_def, fields, UserConstraints())

        raw_response = self.sap.execute_get(endpoint)
        if "error" in raw_response:
            return {
                "session_id": "direct-call",
                "status": "error",
                "response": self.output_agent.enforce(
                    raw_response.get("error", ""), is_error=True
                ),
            }

        summary = self.summarizer.summarize(raw_response, verbosity=verbosity)
        enforced = self.output_agent.enforce(summary)

        return {
            "session_id": "direct-call",
            "status": "completed",
            "response": enforced,
            "_inspector": InspectorData(
                tool_selected=tool_name,
                endpoint_called=endpoint,
                raw_response=raw_response,
            ).model_dump(),
        }

    # ── Internal Helpers ─────────────────────────────────────────────

    def _build_endpoint(self, tool_def, fields: dict, constraints) -> str:
        """
        Build the API endpoint dynamically.
        Injects $top based on user constraints instead of hardcoding.
        """
        endpoint = tool_def.endpoint_template

        if tool_def.is_collection:
            # Inject dynamic $top
            result_limit = (
                constraints.result_count
                if constraints and constraints.result_count
                else self.DEFAULT_RESULT_LIMIT
            )
            separator = "&" if "?" in endpoint else "?"
            endpoint = f"{endpoint}{separator}$top={result_limit}"

            # Apply filters from extracted fields
            if fields:
                filter_parts = []
                for field, value in fields.items():
                    if field in tool_def.filterable_by:
                        if "UUID" in field:
                            filter_parts.append(f"{field} eq guid'{value}'")
                        else:
                            filter_parts.append(f"{field} eq '{value}'")

                if filter_parts:
                    filter_str = " and ".join(filter_parts)
                    endpoint = f"{endpoint}&$filter={filter_str}"
        else:
            # Single-entity tools: path-template substitution
            for field, value in fields.items():
                endpoint = endpoint.replace(f"{{{field}}}", str(value))

        return endpoint

    def _build_field_request(self, missing_fields: List[str]) -> str:
        """
        Build a natural-language request for missing fields.
        NEVER mentions tool names or internal details.
        """
        # Map technical field names to user-friendly descriptions
        field_descriptions = {
            "TeamMemberUUID": "the team member's identifier",
            "ProjectUUID": "the project identifier",
            "ProjectRoleUUID": "the role identifier",
            "ProjectElementUUID": "the project element (WBS) identifier",
            "BusinessPartnerUUID": "the business partner identifier",
        }

        friendly_names = []
        for field in missing_fields:
            friendly = field_descriptions.get(field, field.replace("UUID", " ID").replace("_", " ").strip())
            friendly_names.append(f"**{friendly}**")

        if len(friendly_names) == 1:
            return f"I need {friendly_names[0]} to process your request. Could you provide it?"
        else:
            items = ", ".join(friendly_names[:-1]) + f" and {friendly_names[-1]}"
            return f"I need a few more details to process your request: {items}. Could you provide them?"

    def _extract_entities(self, raw_response: Any) -> List[Dict]:
        """
        Extract a list of entities from a raw SAP response for entity tracking.
        Handles both single-entity and collection responses.
        """
        if not isinstance(raw_response, dict):
            return []

        d = raw_response.get("d", raw_response)

        if isinstance(d, dict):
            if "results" in d:
                return d["results"] if isinstance(d["results"], list) else []
            else:
                # Single entity
                return [d]
        elif isinstance(d, list):
            return d

        return []
