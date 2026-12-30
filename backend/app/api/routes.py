from fastapi import APIRouter, Request, Response
import base64
import json
from app.agent.graph import agent
from app.agent.state import AgentState
from app.schemas.agent import AskRequest, AskResponse, Source, Step

router = APIRouter()
MAX_CONTEXT = 5
COOKIE_HISTORY = "jdih_history"

def _load_history(request: Request) -> list[dict]:
    raw = request.cookies.get(COOKIE_HISTORY)
    if not raw:
        return []
    try:
        history = json.loads(raw)
        return history[-MAX_CONTEXT:] if isinstance(history, list) else []
    except Exception:
        return []

def _save_history(response: Response, history: list[dict]) -> None:
    payload = json.dumps(history[-MAX_CONTEXT:])
    response.set_cookie(
        key=COOKIE_HISTORY,
        value=payload,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24,
    )

@router.post("/ask", response_model=AskResponse)
async def ask(req: AskRequest, request:Request, response: Response) -> AskResponse:
    history = _load_history(request)

    initial_state: AgentState = {
        "question": req.question,
        "entities": {},
        "intent": "",
        "regulations": [],
        "relations": [],
        "answer": "",
        "sources": [],
        "steps": [],
        "iteration": 0,
        "enough": False,
        "history": history
    }
    state = await agent.ainvoke(initial_state)
    answer = state.get("answer", "Tidak dapat menemukan jawaban")

    history = (history + [
        {
            "question": req.question[:200],
            "answer": answer[:200]
        }
    ])[-MAX_CONTEXT:]
    _save_history(response, history)
    return AskResponse(
        answer=state.get("answer", "not found"),
        sources=[Source.model_validate(s) for s in state.get("sources", [])],
        steps=[Step.model_validate(step) for step in state.get("steps", [])],
    )

@router.delete("/history")
def clear_history(request:Request, response: Response) -> dict:
    response.delete_cookie(COOKIE_HISTORY)
    return {"status": "ok"}