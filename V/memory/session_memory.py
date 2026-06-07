import uuid
import threading
from datetime import datetime, timedelta
from typing import Optional, Dict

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
      - timestamps for TTL eviction

    Thread-safe via a reentrant lock.
    """

    def __init__(self):
        self._sessions: Dict[str, SessionState] = {}
        self._lock = threading.RLock()
        self._ttl = timedelta(minutes=settings.SESSION_TTL_MINUTES)

    # ── Public API ───────────────────────────────────────────────────────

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
