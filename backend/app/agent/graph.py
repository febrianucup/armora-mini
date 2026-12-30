import json
from typing import Literal

from langgraph.graph import END, START, StateGraph

from app.agent.promts import PROMPT_ANSWER, PROMPT_UNDERSTAND
from app.agent.state import AgentState
from app.clients.graph import get_graph_client
from app.clients.llm import build_model
from app.config import settings
from app.tools.tools_search import normalize


def understand_question(state: AgentState) -> dict:
    text = state["question"]
    history = state.get("history", [])[-5:]
    language = "id"
    _WRITE_KEYWORDS = (
        "hapus", "remove", "drop", "delete", "ubah status", "update status", "update", "insert", "tambahkan ke database", "ubah ke database"
    )

    if history:
        history_text = "\n".join(
            f"User: {h['question']}\nAssistant: {h['answer']}" 
            for h in history
        )
        human_promt = (
            f"Riwayat percakapan: \n{history_text}\n\n"
            f"New question: {text}"
        )
    else:
        human_promt = text

    entities = normalize(text)
    lowered = text.lower()
    if any(k in lowered for k in ("status", "masih berlaku", "dicabut", "diubah")):
        intent = "status"
    elif any(k in lowered for k in ("didasarkan", "dasar hukum", "berdasarkan")):
        intent = "legal_basis"
    elif any(k in lowered for k in ("dampak", "turunan", "terpengaruh")):
        intent = "impact"
    elif "pasal" in lowered and entities.get("number"):
        intent = "article_detail"
    elif any(k in lowered for k in ("isi aturan", "isi pasal", "bunyi", "ketentuan")):
        intent = "article_search"
    else:
        intent = "search"

    try:
        llm = build_model()
        raw = str(llm.invoke([
            ("system", PROMPT_UNDERSTAND),
            ("human", human_promt),
        ]).content).strip()

        raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            if parsed.get("language"):
                language = str(parsed["language"]).lower()
            entities = {
                "reg_type": parsed.get("type"),
                "number": parsed.get("number"),
                "year": parsed.get("year"),
                "q": parsed.get("q"),
            }
            if parsed.get("article"):
                entities["article"] = parsed.get("article")
            if parsed.get("intent") in ("search", "status", "legal_basis", "impact", "article_search", "article_detail"):
                intent = parsed["intent"]
    except Exception:
        pass
    denied = any(k in lowered for k in _WRITE_KEYWORDS)
    return {
        "entities": entities,
        "intent": intent,
        "regulations": [],
        "relations": [],
        "sources": [],
        "steps": [],
        "iteration": 0,
        "enough": False,
        "answer": "",
        "language": language,
        "denied": denied,
    }


def _add_source(sources: list[dict], item: dict) -> None:
    if not isinstance(item, dict):
        return
    key = item.get("_key") or item.get("doc_key")
    if key and key not in {s["_key"] for s in sources}:
        sources.append({
            "_key": key,
            "title": item.get("judul") or item.get("peraturan_judul", ""),
            "source_url": item.get("url_sumber"),
        })


def call_tool(state: AgentState) -> dict:
    gc = get_graph_client()
    regulations = list(state.get("regulations", []))
    relations = list(state.get("relations", []))
    sources = list(state.get("sources", []))
    steps = list(state.get("steps", []))
    iteration = state.get("iteration", 0) + 1

    if not regulations:
        entities = state["entities"]
        intent = state["intent"]
        if intent == "article_search":
            query = entities.get("q") or state["question"]
            chunk_results = gc.search_article_content(q=query, limit=5)
            steps.append({
                "tool": "search_article_content",
                "args": {"q": query, "limit": 5},
                "result_count": len(chunk_results),
            })
            relations.extend(chunk_results)
            regulations.extend(chunk_results)
            for item in chunk_results:
                _add_source(sources, item)
        else:
            results = gc.search_regulations(
                q=entities.get("q"),
                reg_type=entities.get("reg_type"),
                number=entities.get("number"),
                year=entities.get("year"),
                limit=5,
            )
            steps.append({"tool": "search_regulations", "args": entities, "result_count": len(results)})
            regulations.extend(results)
            for item in results:
                _add_source(sources, item)
    else:
        key = regulations[0]["_key"]
        intent = state["intent"]
        if intent == "status":
            status_res = gc.check_status(key)
            relations.append({"key": key, "status": status_res})
            steps.append({
                "tool": "check_status",
                "args": {"regulation_key": key},
                "result_count": 1 if status_res else 0,
            })
            for item in (status_res.get("dicabut_oleh", []) + status_res.get("diubah_oleh", [])):
                _add_source(sources, item)
        elif intent == "legal_basis":
            basis_results = gc.search_legal_basis(key, max_depth=2)
            relations.extend(basis_results)
            steps.append({
                "tool": "search_legal_basis",
                "args": {"regulation_key": key, "max_depth": 2},
                "result_count": len(basis_results),
            })
            for item in basis_results:
                _add_source(sources, item)
        elif intent == "impact":
            impact_results = gc.search_impact(key, max_depth=2)
            relations.extend(impact_results)
            steps.append({
                "tool": "search_impact",
                "args": {"regulation_key": key, "max_depth": 2},
                "result_count": len(impact_results),
            })
            for item in impact_results:
                _add_source(sources, item)
        elif intent == "article_search":
            query = state["entities"].get("q") or state["question"]
            article_results = gc.search_article_content(q=query, limit=5, doc_key=key)
            relations.extend(article_results)
            steps.append({
                "tool": "search_article_content",
                "args": {"q": query, "limit": 5, "doc_key": key},
                "result_count": len(article_results),
            })
            for item in article_results:
                _add_source(sources, item)
        elif intent == "article_detail":
            article = state["entities"].get("article") or ""
            article_detail_results = gc.get_regulation_articles(key=key, article=article)
            relations.extend(article_detail_results)
            steps.append({
                "tool": "get_regulation_articles",
                "args": {"regulation_key": key, "article": article},
                "result_count": len(article_detail_results),
            })
            for item in article_detail_results:
                _add_source(sources, item)

    return {
        "regulations": regulations,
        "relations": relations,
        "sources": sources,
        "steps": steps,
        "iteration": iteration,
    }


def evaluate_results(state: AgentState) -> dict:
    has_data = bool(state.get("regulations"))
    is_enough = has_data and (state.get("intent") == "search" or bool(state.get("relations")))
    return {"enough": is_enough}


def route_evaluation(state: AgentState) -> Literal["call_tool", "not_found", "compose_answer"]:
    if not state.get("regulations") and state.get("iteration", 0) >= 1:
        return "not_found"
    if state.get("enough") or state.get("iteration", 0) >= settings.agent_max_tool_rounds:
        return "compose_answer" if state.get("regulations") else "not_found"
    return "call_tool"


def _not_found_message(state: AgentState) -> str:
    if state.get("language", "id").startswith("en"):
        return "Unable to find the answer"
    return "Tidak dapat menemukan jawaban"

def _denied_message(state: AgentState) -> str:
    if state.get("language", "id").startswith("en"):
        return "I'm only model for searching JDIH data"
    return "Saya hanya model untuk mencari data JDIH"

def not_found(state: AgentState) -> dict:
    if state.get("denied"):
        return {"answer": _denied_message(state), "sources": []}
    return {"answer": _not_found_message(state), "sources": []}

def compose_answer(state: AgentState) -> dict:
    llm = build_model()
    language = state.get("language", "id")
    data = {"regulations": state.get("regulations", []), "relations": state.get("relations", [])}
    result = llm.invoke([
        ("system", PROMPT_ANSWER),
        ("human", f"Response language: {language}\nPertanyaan: {state['question']}\n\nDATA GRAPH:\n{json.dumps(data, ensure_ascii=False)}"),
    ])
    return {"answer": str(result.content).strip()}

_NOT_FOUND_PHRASES = (
    "tidak ditemukan",
    "tidak ada dalam data graph",
    "tidak terdapat dalam data graph",
    "tidak dapat menemukan jawaban",
    "not found",
    "unable to find",
    "not available in the data graph",
)

def validate_answer(state: AgentState) -> dict:
    sources = state.get("sources", [])
    if not sources:
        return {"answer": _not_found_message(state), "sources": []}
    answer = state.get("answer") or _not_found_message(state)
    lowered =  answer.lower()
    if any(phrase in lowered for phrase in _NOT_FOUND_PHRASES):
        return {
            "answer": _not_found_message(state),
            "sources": []
        }
    return {"answer": answer}

def route_after_understand(state: AgentState) -> Literal["not_found", "call_tool"]:
    if state.get("denied"):
        return "not_found"
    return "call_tool"
    

def build_agent():
    graph = StateGraph(AgentState)
    graph.add_node("understand_question", understand_question)
    graph.add_node("call_tool", call_tool)
    graph.add_node("evaluate_results", evaluate_results)
    graph.add_node("not_found", not_found)
    graph.add_node("compose_answer", compose_answer)
    graph.add_node("validate_answer", validate_answer)
    graph.add_edge(START, "understand_question")
    graph.add_conditional_edges("understand_question", route_after_understand, {
        "not_found": "not_found",
        "call_tool": "call_tool",
    })
    graph.add_edge("call_tool", "evaluate_results")
    graph.add_conditional_edges("evaluate_results", route_evaluation, {
        "call_tool": "call_tool",
        "not_found": "not_found",
        "compose_answer": "compose_answer",
    })
    graph.add_edge("not_found", END)
    graph.add_edge("compose_answer", "validate_answer")
    graph.add_edge("validate_answer", END)
    return graph.compile()


agent = build_agent()
