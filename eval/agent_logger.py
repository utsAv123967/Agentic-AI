import json
import os
import time
import threading
from datetime import datetime, timezone
from typing import Optional

from config.settings import settings


class AgentLogger:
    """
    Structured event logger for agentic behaviour monitoring.

    Captures every agent interaction as a JSON-lines event including:
    - Intent extraction (tool selection, confidence, reasoning)
    - Tool execution (endpoint, latency, success/failure)
    - Summarization (verbosity, latency)

    Events are appended to logs/agent_events.jsonl for later analysis.
    """

    def __init__(self):
        self._log_dir = settings.LOG_DIR
        os.makedirs(self._log_dir, exist_ok=True)
        self._log_file = os.path.join(self._log_dir, "agent_events.jsonl")
        self._lock = threading.Lock()

    def log_event(
        self,
        event_type: str,
        session_id: str,
        input_data: Optional[dict] = None,
        output_data: Optional[dict] = None,
        latency_ms: Optional[float] = None,
        tool_selected: Optional[str] = None,
        confidence: Optional[float] = None,
        error: Optional[str] = None,
        metadata: Optional[dict] = None,
    ):
        """
        Append a structured event to the log file.

        Args:
            event_type: One of "intent_extraction", "tool_execution", "summarization", "error"
            session_id: Session identifier
            input_data: What was sent to the agent/tool
            output_data: What came back
            latency_ms: How long the operation took
            tool_selected: Which tool was selected/executed
            confidence: LLM confidence score (for intent extraction)
            error: Error message if something failed
            metadata: Any additional context
        """
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "session_id": session_id,
            "event_type": event_type,
            "tool_selected": tool_selected,
            "confidence": confidence,
            "latency_ms": latency_ms,
            "input": input_data,
            "output": output_data,
            "error": error,
            "model": settings.OLLAMA_MODEL,
            "metadata": metadata,
        }

        # Remove None values for cleaner logs
        event = {k: v for k, v in event.items() if v is not None}

        with self._lock:
            with open(self._log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(event, default=str) + "\n")

    @staticmethod
    def measure_latency():
        """
        Context manager / helper to measure operation latency.

        Usage:
            start = AgentLogger.measure_latency()
            # ... do work ...
            elapsed_ms = (time.perf_counter() - start) * 1000
        """
        return time.perf_counter()


# Singleton instance
agent_logger = AgentLogger()
