"""
Session Manager — Layer 2
Manages multiple concurrent conversation sessions, each with its own LLMContext.
"""
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Session:
    """Represents a single conversation session."""
    session_id: str
    messages: List[Dict] = field(default_factory=list)
    metadata: Dict = field(default_factory=dict)

    def add_message(self, role: str, content: str):
        """Add a message to the session's conversation history."""
        self.messages.append({"role": role, "content": content})

    def get_history(self) -> List[Dict]:
        """Return a copy of the conversation history."""
        return list(self.messages)

    def clear_history(self, keep_system: bool = True):
        """Clear history, optionally keeping the system prompt."""
        if keep_system:
            self.messages = [m for m in self.messages if m["role"] == "system"]
        else:
            self.messages = []


class SessionManager:
    """
    Manages multiple concurrent conversation sessions.
    Thread-safe for use in async environments via asyncio primitives if needed.
    """

    def __init__(self, system_prompt: Optional[str] = None):
        self._sessions: Dict[str, Session] = {}
        self._system_prompt = system_prompt

        if self._system_prompt is None:
            from config.prompts import SYSTEM_PROMPT
            self._system_prompt = SYSTEM_PROMPT

    def create_session(self, session_id: Optional[str] = None) -> Session:
        """
        Create a new session with a unique ID.
        Optionally provide a custom session_id (e.g., Twilio CallSid).
        Returns the new Session object.
        """
        if session_id is None:
            session_id = str(uuid.uuid4())

        if session_id in self._sessions:
            raise ValueError(f"Session '{session_id}' already exists")

        session = Session(session_id=session_id)
        # Initialize with system prompt
        if self._system_prompt:
            session.add_message("system", self._system_prompt)

        self._sessions[session_id] = session
        return session

    def get_session(self, session_id: str) -> Optional[Session]:
        """Return a session by ID, or None if not found."""
        return self._sessions.get(session_id)

    def get_or_create_session(self, session_id: str) -> Session:
        """Return existing session or create a new one."""
        session = self.get_session(session_id)
        if session is None:
            session = self.create_session(session_id)
        return session

    def destroy_session(self, session_id: str) -> bool:
        """Remove a session. Returns True if it existed."""
        if session_id in self._sessions:
            del self._sessions[session_id]
            return True
        return False

    def active_session_count(self) -> int:
        """Return number of active sessions."""
        return len(self._sessions)

    def list_session_ids(self) -> List[str]:
        """Return all active session IDs."""
        return list(self._sessions.keys())

    def destroy_all(self):
        """Clear all sessions (e.g., on shutdown)."""
        self._sessions.clear()
