import re
import uuid
import threading
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Any

from models.tool_models import SessionState, ConversationMessage
from config.settings import settings


class SessionMemory:
    """
    In-process session store keyed by session_id.

    Each session holds:
      - conversation_history: list of user/assistant messages
      - current_tool: the tool currently pending field collection
      - extracted_fields: fields accumulated across turns
      - verbosity: user's preferred summary detail level
      - active_entities: entities from the last tool result (for reference resolution)
      - last_results: raw results from the last execution
      - active_filters: currently active domain/category filters
      - comparison_targets: entities selected for comparison
      - user_preferences: remembered formatting preferences
      - active_constraints: currently active quantitative/sorting constraints
      - timestamps for TTL eviction

    Thread-safe via a reentrant lock.
    """

    def __init__(self):
        self._sessions: Dict[str, SessionState] = {}
        self._lock = threading.RLock()
        self._ttl = timedelta(minutes=settings.SESSION_TTL_MINUTES)

    # ── Core Session API ─────────────────────────────────────────────

    def create_session(self) -> SessionState:
        """Create a new session and return it."""
        session_id = str(uuid.uuid4())
        session = SessionState(session_id=session_id, verbosity=settings.DEFAULT_VERBOSITY)
        with self._lock:
            self._sessions[session_id] = session
        return session

    def get_session(self, session_id: str) -> Optional[SessionState]:
        """Retrieve a session by ID. Returns None if expired or missing."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            # Lazy TTL check
            if datetime.utcnow() - session.last_active > self._ttl:
                del self._sessions[session_id]
                return None
            # Touch
            session.last_active = datetime.utcnow()
            return session

    def get_or_create_session(self, session_id: Optional[str] = None) -> SessionState:
        """Get existing session or create a new one."""
        if session_id:
            session = self.get_session(session_id)
            if session:
                return session
        return self.create_session()

    def add_message(self, session_id: str, role: str, content: str):
        """Append a message to the session's conversation history."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session:
                session.conversation_history.append(
                    ConversationMessage(role=role, content=content)
                )
                session.last_active = datetime.utcnow()

    def update_tool_state(self, session_id: str, tool_name: Optional[str], fields: dict):
        """Update the pending tool and accumulated fields."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session:
                session.current_tool = tool_name
                session.extracted_fields = fields
                session.last_active = datetime.utcnow()

    def clear_tool_state(self, session_id: str):
        """Clear pending tool state after successful execution."""
        self.update_tool_state(session_id, None, {})

    def reset_session(self, session_id: str) -> bool:
        """Delete a session entirely. Returns True if it existed."""
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def cleanup_expired(self):
        """Remove all expired sessions. Call periodically if needed."""
        now = datetime.utcnow()
        with self._lock:
            expired = [
                sid for sid, s in self._sessions.items()
                if now - s.last_active > self._ttl
            ]
            for sid in expired:
                del self._sessions[sid]
        return len(expired)

    def get_conversation_text(self, session_id: str, max_turns: int = 20) -> str:
        """
        Format recent conversation history as a text block for LLM context.
        Limits to the last `max_turns` messages to control prompt size.
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session or not session.conversation_history:
                return ""
            recent = session.conversation_history[-max_turns:]
            lines = []
            for msg in recent:
                prefix = "User" if msg.role == "user" else "Assistant"
                lines.append(f"{prefix}: {msg.content}")
            return "\n".join(lines)

    @property
    def active_session_count(self) -> int:
        with self._lock:
            return len(self._sessions)

    # ── Entity Tracking API (new) ────────────────────────────────────

    def store_result_entities(self, session_id: str, entities: List[Dict[str, Any]]):
        """
        Store entities from tool results for later reference resolution.
        This powers "the first two", "compare them", etc.
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if session:
                session.active_entities = entities
                session.last_results = entities
                session.last_active = datetime.utcnow()

    def get_active_entities(self, session_id: str) -> List[Dict[str, Any]]:
        """Retrieve the current active entities for reference resolution."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session:
                return session.active_entities
            return []

    def resolve_reference(self, session_id: str, reference: str) -> List[Dict[str, Any]]:
        """
        Resolve a natural language reference to entities.

        Supports:
          - "the first two" / "first 3" → first N entities
          - "the last one" / "last 3" → last N entities
          - "that project" / "the one" → most recent single entity
          - "all" / "them" / "these" → all active entities

        Args:
            session_id: The session to resolve against.
            reference: Natural language reference string.

        Returns:
            List of resolved entities.
        """
        entities = self.get_active_entities(session_id)
        if not entities:
            return []

        ref_lower = reference.lower().strip()

        # "all" / "them" / "these" / "those"
        if any(word in ref_lower for word in ["all", "them", "these", "those", "everything"]):
            return entities

        # "the first N" / "first N" / "top N"
        first_match = re.search(r'(?:first|top)\s+(\w+)', ref_lower)
        if first_match:
            n = self._word_to_number(first_match.group(1))
            return entities[:n] if n else entities[:2]

        # "the last N"
        last_match = re.search(r'last\s+(\w+)', ref_lower)
        if last_match:
            n = self._word_to_number(last_match.group(1))
            return entities[-n:] if n else entities[-1:]

        # "that project" / "the one" / "it"
        if any(word in ref_lower for word in ["that", "the one", "it", "this"]):
            return entities[:1]

        # Ordinal references: "the second one", "third"
        ordinal_map = {
            "first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4,
            "sixth": 5, "seventh": 6, "eighth": 7, "ninth": 8, "tenth": 9,
        }
        for word, idx in ordinal_map.items():
            if word in ref_lower and idx < len(entities):
                return [entities[idx]]

        # Default — return all
        return entities

    def update_user_preferences(self, session_id: str, preferences: Dict[str, str]):
        """
        Update remembered user preferences (formatting, verbosity, etc.).
        These persist across turns until the session expires.
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if session:
                session.user_preferences.update(preferences)
                session.last_active = datetime.utcnow()

    def get_user_preferences(self, session_id: str) -> Dict[str, str]:
        """Retrieve the user's stored preferences."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session:
                return session.user_preferences
            return {}

    def store_active_constraints(self, session_id: str, constraints: Dict[str, Any]):
        """Store active constraints for carry-over across turns."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session:
                session.active_constraints = constraints
                session.last_active = datetime.utcnow()

    def get_active_constraints(self, session_id: str) -> Dict[str, Any]:
        """Retrieve active constraints."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session:
                return session.active_constraints
            return {}

    # ── Helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _word_to_number(word: str) -> Optional[int]:
        """Convert a word or digit string to a number."""
        word_map = {
            "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
            "1": 1, "2": 2, "3": 3, "4": 4, "5": 5,
            "6": 6, "7": 7, "8": 8, "9": 9, "10": 10,
        }
        return word_map.get(word.lower())
