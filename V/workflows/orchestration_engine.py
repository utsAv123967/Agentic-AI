import time

from tools.tool_registry import ToolRegistry
from agents.intent_agent import IntentAgent
from agents.summarization_agent import SummarizationAgent
from services.sap_service import SAPService
from memory.session_memory import SessionMemory
from eval.agent_logger import agent_logger, AgentLogger


class OrchestrationEngine:
    """
    Central orchestrator that ties agents, tools, memory, and services together.

    Flow:
      1. Load/create session from memory
      2. Append user message to conversation history
      3. Pass full history to Intent Agent for context-aware tool selection
      4. If fields are missing → ask user, save state, return
      5. If all fields present → execute SAP call → summarize → return
      6. Log every step for evaluation
    """

    def __init__(self):
        self.registry = ToolRegistry()
        self.intent_agent = IntentAgent(self.registry)
        self.summarizer = SummarizationAgent()
        self.sap = SAPService()
        self.memory = SessionMemory()

    def handle_chat(self, user_message: str, session_id: str = None, verbosity: str = "concise"):
        """
        Main entry point for chat interactions. Handles the full lifecycle:
        intent → validation → execution → summarization.

        Args:
            user_message: The user's natural language message.
            session_id: Optional session ID for multi-turn context.
            verbosity: Summary detail level ("concise", "detailed", "all").

        Returns:
            dict with status, session_id, and either a follow-up question or a summary.
        """
        # ── 1. Session Management ────────────────────────────────────────
        session = self.memory.get_or_create_session(session_id)
        sid = session.session_id

        # Update verbosity if provided
        session.verbosity = verbosity

        # Store user message in history
        self.memory.add_message(sid, "user", user_message)

        # ── 2. Intent Extraction ─────────────────────────────────────────
        conversation_text = self.memory.get_conversation_text(sid)

        start = AgentLogger.measure_latency()
        try:
            selection = self.intent_agent.extract_intent(
                user_message=user_message,
                conversation_history=conversation_text,
                current_tool=session.current_tool,
            )
        except Exception as e:
            print(f"[ERROR] Intent extraction failed: {type(e).__name__}: {e}")
            agent_logger.log_event(
                event_type="intent_extraction",
                session_id=sid,
                input_data={"message": user_message},
                error=str(e),
            )
            error_msg = f"I had trouble understanding your request. Error: {type(e).__name__}: {e}"
            self.memory.add_message(sid, "assistant", error_msg)
            return {
                "session_id": sid,
                "status": "error",
                "response": error_msg,
            }

        intent_latency = (time.perf_counter() - start) * 1000

        tool_name = selection.tool_name
        tool_def = self.registry.get_tool(tool_name)

        agent_logger.log_event(
            event_type="intent_extraction",
            session_id=sid,
            input_data={"message": user_message, "current_tool": session.current_tool},
            output_data={
                "tool_name": tool_name,
                "confidence": selection.confidence,
                "extracted_fields": selection.extracted_fields,
                "reasoning": selection.reasoning,
            },
            latency_ms=round(intent_latency, 2),
            tool_selected=tool_name,
            confidence=selection.confidence,
        )

        if not tool_def:
            error_msg = "I couldn't determine which SAP tool to use. Could you be more specific about what information you need?"
            self.memory.add_message(sid, "assistant", error_msg)
            return {
                "session_id": sid,
                "status": "error",
                "response": error_msg,
            }

        # ── 3. Field Accumulation ────────────────────────────────────────
        # Merge existing session fields with newly extracted fields
        current_fields = {**session.extracted_fields, **selection.extracted_fields}

        # Check for missing required fields
        missing_fields = [f for f in tool_def.required_fields if f not in current_fields]

        if missing_fields:
            # Save state and ask for missing fields
            self.memory.update_tool_state(sid, tool_name, current_fields)

            response_msg = f"To use **{tool_name}**, I still need: **{', '.join(missing_fields)}**. Please provide the missing information."
            self.memory.add_message(sid, "assistant", response_msg)

            return {
                "session_id": sid,
                "status": "pending_fields",
                "tool_selected": tool_name,
                "reasoning": selection.reasoning,
                "confidence": selection.confidence,
                "extracted_fields": current_fields,
                "missing_fields": missing_fields,
                "response": response_msg,
            }

        # ── 4. All fields present → Execute ──────────────────────────────
        return self._execute_and_summarize(sid, tool_name, current_fields, verbosity)

    def execute_tool(self, tool_name: str, fields: dict, verbosity: str = "concise"):
        """
        Direct tool execution endpoint (for programmatic access).
        Does not require a session.
        """
        return self._execute_and_summarize(
            session_id="direct-call",
            tool_name=tool_name,
            fields=fields,
            verbosity=verbosity,
        )

    def _execute_and_summarize(self, session_id: str, tool_name: str, fields: dict, verbosity: str):
        """
        Internal: Execute SAP call + summarize response.
        """
        tool_def = self.registry.get_tool(tool_name)
        if not tool_def:
            return {
                "session_id": session_id,
                "status": "error",
                "response": "Invalid tool name provided for execution.",
            }

        # ── Build endpoint deterministically ─────────────────────────────
        endpoint = tool_def.endpoint_template

        if tool_def.is_collection:
            # Collection tools: append $filter from extracted fields
            if fields:
                filter_parts = []
                for field, value in fields.items():
                    if field in tool_def.filterable_by:
                        # UUIDs need guid'' wrapper, other values use quotes
                        if "UUID" in field:
                            filter_parts.append(f"{field} eq guid'{value}'")
                        else:
                            filter_parts.append(f"{field} eq '{value}'")

                if filter_parts:
                    filter_str = " and ".join(filter_parts)
                    # Template already has ? with $top/$select, so append with &
                    separator = "&" if "?" in endpoint else "?"
                    endpoint = f"{endpoint}{separator}$filter={filter_str}"
        else:
            # Single-entity tools: path-template substitution
            for field, value in fields.items():
                endpoint = endpoint.replace(f"{{{field}}}", str(value))

        # ── Execute SAP API call ─────────────────────────────────────────
        start = AgentLogger.measure_latency()
        raw_response = self.sap.execute_get(endpoint)
        exec_latency = (time.perf_counter() - start) * 1000

        has_error = "error" in raw_response

        agent_logger.log_event(
            event_type="tool_execution",
            session_id=session_id,
            input_data={"endpoint": endpoint, "fields": fields},
            output_data={"has_error": has_error},
            latency_ms=round(exec_latency, 2),
            tool_selected=tool_name,
            error=raw_response.get("error") if has_error else None,
        )

        if has_error:
            error_msg = f"The SAP API call failed: {raw_response['error']}"
            if session_id != "direct-call":
                self.memory.add_message(session_id, "assistant", error_msg)
                self.memory.clear_tool_state(session_id)
            return {
                "session_id": session_id,
                "status": "error",
                "tool_selected": tool_name,
                "endpoint_called": endpoint,
                "response": error_msg,
                "raw_response": raw_response,
            }

        # ── Summarize ────────────────────────────────────────────────────
        start = AgentLogger.measure_latency()
        summary = self.summarizer.summarize(raw_response, verbosity=verbosity)
        summ_latency = (time.perf_counter() - start) * 1000

        agent_logger.log_event(
            event_type="summarization",
            session_id=session_id,
            input_data={"verbosity": verbosity, "data_keys": list(raw_response.keys()) if isinstance(raw_response, dict) else []},
            latency_ms=round(summ_latency, 2),
            tool_selected=tool_name,
        )

        # ── Clean up session state ───────────────────────────────────────
        if session_id != "direct-call":
            self.memory.add_message(session_id, "assistant", summary)
            self.memory.clear_tool_state(session_id)

        return {
            "session_id": session_id,
            "status": "completed",
            "tool_selected": tool_name,
            "endpoint_called": endpoint,
            "raw_response": raw_response,
            "summary": summary,
        }
