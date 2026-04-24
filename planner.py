"""planner.py — Interactive multi-turn task planner for JARVIS BUILD actions."""

from __future__ import annotations
from dataclasses import dataclass, field


BYPASS_PHRASES = (
    "just do it", "figure it out", "just go", "skip planning",
    "don't ask", "stop asking", "wing it", "surprise me",
    "do your thing", "just build it", "just start",
)

QUESTION_MAPS: dict[str, list[tuple[str, str, str]]] = {
    "build": [
        ("project", "What should I name this project?", "my-project"),
        ("tech_stack", "What tech stack — React + Tailwind, Vue, FastAPI, or something else?", "React + Tailwind"),
        ("details", "Any specific features or requirements I should know?", ""),
    ],
    "fix": [
        ("project", "Which project or file needs fixing?", ""),
        ("error", "What error or problem are you seeing?", ""),
        ("expected", "What should happen instead?", ""),
    ],
    "research": [
        ("depth", "How deep should I go — quick overview or comprehensive?", "quick overview"),
        ("sources", "Any specific sources to check?", ""),
        ("output", "How would you like the findings presented?", "summary"),
    ],
    "refactor": [
        ("project", "Which project?", ""),
        ("target", "Which file or area to refactor?", ""),
        ("goal", "What's the goal — readability, performance, or something else?", "readability"),
    ],
}

_BUILD_KEYWORDS = ("build", "create", "make", "scaffold", "generate", "set up", "new app", "new project")
_FIX_KEYWORDS = ("fix", "debug", "error", "bug", "broken", "issue", "problem", "failing", "crash")
_RESEARCH_KEYWORDS = ("research", "find out", "look up", "investigate", "explore", "search for", "how does")
_REFACTOR_KEYWORDS = ("refactor", "clean up", "reorganize", "restructure", "improve", "simplify")


def has_bypass_phrase(text: str) -> bool:
    """Return True if the user wants to skip planning questions."""
    t = text.lower().strip()
    return any(phrase in t for phrase in BYPASS_PHRASES)


def classify_task_keyword(text: str) -> str:
    """Keyword-based classification: build | fix | research | refactor."""
    t = text.lower()
    if any(k in t for k in _FIX_KEYWORDS):
        return "fix"
    if any(k in t for k in _RESEARCH_KEYWORDS):
        return "research"
    if any(k in t for k in _REFACTOR_KEYWORDS):
        return "refactor"
    return "build"


@dataclass
class TaskPlanner:
    """State machine for gathering project details through voice questions."""

    original_request: str = ""
    task_type: str = "build"
    answers: dict[str, str] = field(default_factory=dict)
    _questions: list[tuple[str, str, str]] = field(default_factory=list)
    _question_index: int = 0
    _done: bool = False

    def start_planning(self, request: str) -> str:
        """Begin planning. Returns first question, or '' if bypassed."""
        self.original_request = request
        if has_bypass_phrase(request):
            self._done = True
            return ""
        self.task_type = classify_task_keyword(request)
        self._questions = list(QUESTION_MAPS.get(self.task_type, QUESTION_MAPS["build"]))
        self._question_index = 0
        self.answers = {}
        return self._questions[0][1] if self._questions else ""

    def process_answer(self, answer: str) -> str:
        """Record this answer, return next question or '' when done."""
        if self._done or self._question_index >= len(self._questions):
            return ""
        if has_bypass_phrase(answer):
            # Fill remaining questions with their defaults
            for key, _, default in self._questions[self._question_index:]:
                self.answers.setdefault(key, default)
            self._done = True
            return ""
        key, _, default = self._questions[self._question_index]
        self.answers[key] = answer.strip() or default
        self._question_index += 1
        if self._question_index >= len(self._questions):
            self._done = True
            return ""
        return self._questions[self._question_index][1]

    def is_done(self) -> bool:
        return self._done

    def build_prompt(self) -> str:
        """Assemble a structured prompt for Claude Code from collected answers."""
        lines = [
            f"Task type: {self.task_type.upper()}",
            f"Original request: {self.original_request}",
        ]
        if self.answers:
            lines.append("\nDetails:")
            for key, val in self.answers.items():
                if val:
                    lines.append(f"- {key.replace('_', ' ').title()}: {val}")
        lines.append(
            "\nImplement this step by step. Write tests as you go. Commit frequently."
        )
        return "\n".join(lines)
