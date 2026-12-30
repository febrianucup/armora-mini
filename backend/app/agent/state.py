from typing import NotRequired, TypedDict

class AgentState(TypedDict):
    question: str
    history: NotRequired[list[dict]]
    language: NotRequired[str]
    denied: NotRequired[bool]
    entities: NotRequired[dict]
    intent: NotRequired[str]
    regulations: NotRequired[list[dict]]
    relations: NotRequired[list[dict]]
    answer: NotRequired[str]
    sources: NotRequired[list[dict]]
    steps: NotRequired[list[dict]]
    iteration: NotRequired[int]
    enough: NotRequired[bool]