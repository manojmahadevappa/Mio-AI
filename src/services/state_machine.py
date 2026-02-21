"""
State Machine — Layer 2
Manages conversation turn states for the voice pipeline.
States: IDLE → LISTENING → TRANSCRIBING → PROCESSING → RESPONDING → IDLE
"""
from enum import Enum, auto
from typing import Callable, Dict, List, Optional
import time


class State(Enum):
    IDLE = auto()           # Waiting for session to start
    LISTENING = auto()      # Receiving audio from user
    TRANSCRIBING = auto()   # STT processing audio
    PROCESSING = auto()     # LLM generating response
    RESPONDING = auto()     # TTS synthesizing + playing response
    ERROR = auto()          # Error state — requires reset


# Valid state transitions
VALID_TRANSITIONS: Dict[State, List[State]] = {
    State.IDLE:         [State.LISTENING],
    State.LISTENING:    [State.TRANSCRIBING, State.IDLE],
    State.TRANSCRIBING: [State.PROCESSING, State.LISTENING, State.ERROR],
    State.PROCESSING:   [State.RESPONDING, State.LISTENING, State.ERROR],
    State.RESPONDING:   [State.LISTENING, State.IDLE, State.ERROR],
    State.ERROR:        [State.IDLE],
}


class ConversationStateMachine:
    """
    Finite state machine for managing conversation turn-taking.
    Supports on_enter and on_exit callbacks per state.
    Supports interruption (barge-in) during RESPONDING state.
    """

    def __init__(self, initial_state: State = State.IDLE):
        self._state = initial_state
        self._previous_state: Optional[State] = None
        self._state_entered_at: float = time.time()

        self._on_enter_callbacks: Dict[State, List[Callable]] = {s: [] for s in State}
        self._on_exit_callbacks: Dict[State, List[Callable]] = {s: [] for s in State}

    @property
    def state(self) -> State:
        return self._state

    @property
    def previous_state(self) -> Optional[State]:
        return self._previous_state

    @property
    def time_in_state(self) -> float:
        """Seconds spent in the current state."""
        return time.time() - self._state_entered_at

    def can_transition_to(self, new_state: State) -> bool:
        """Check if a transition from current state to new_state is valid."""
        return new_state in VALID_TRANSITIONS.get(self._state, [])

    def transition_to(self, new_state: State) -> bool:
        """
        Transition to a new state. Fires on_exit for current state
        and on_enter for new state.
        Returns True if transition was successful, False if invalid.
        """
        if not self.can_transition_to(new_state):
            return False

        # Fire on_exit callbacks for current state
        for cb in self._on_exit_callbacks[self._state]:
            cb(self._state, new_state)

        self._previous_state = self._state
        self._state = new_state
        self._state_entered_at = time.time()

        # Fire on_enter callbacks for new state
        for cb in self._on_enter_callbacks[new_state]:
            cb(self._previous_state, new_state)

        return True

    def interrupt(self) -> bool:
        """
        Handle user barge-in during RESPONDING state.
        Transitions back to LISTENING immediately.
        Returns True if interruption was possible.
        """
        if self._state == State.RESPONDING:
            return self.transition_to(State.LISTENING)
        return False

    def reset(self) -> None:
        """Reset to IDLE from any state (e.g., on session end or error)."""
        self._previous_state = self._state
        self._state = State.IDLE
        self._state_entered_at = time.time()

    def on_enter(self, state: State, callback: Callable) -> None:
        """Register a callback to fire when entering a state."""
        self._on_enter_callbacks[state].append(callback)

    def on_exit(self, state: State, callback: Callable) -> None:
        """Register a callback to fire when exiting a state."""
        self._on_exit_callbacks[state].append(callback)

    def __repr__(self) -> str:
        return f"ConversationStateMachine(state={self._state.name})"
