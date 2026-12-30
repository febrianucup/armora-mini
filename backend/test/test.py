import json
from types import SimpleNamespace

import pytest

from app.agent import graph as agent_graph
from app.clients.graph import MockGraphClient
from app.tools import tools_search
from app.tools.tools_search import (
    check_status,
    search_impact,
    search_legal_basis,
    search_regulations,
)

class FakeLLM:
    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.calls: list = []

    def invoke(self, messages):
        self.calls.append(messages)
        content = self.replies.pop(0) if self.replies else "mock answer"
        return SimpleNamespace(content = content)

@pytest.fixture
def mock_graph(monkeypatch):
    client = MockGraphClient()
    monkeypatch.setattr(agent_graph, "get_graph_client", lambda: client)
    monkeypatch.setattr(tools_search, "get_graph_client", lambda: client)
    return client

def _initial_state(question: str, history: list[dict] |  None = None) -> dict:
    return {
        "question": question,
        "history": history or [],
        "language": "id",
        "entities": {},
        "intent": "",
        "regulations": [],
        "relations": [],
        "answer": "",
        "sources": [],
        "steps": [],
        "iteration": 0,
        "enough": False,
    }

# test 1 search regulations
def test_search_regulations(mock_graph):
    result_topic = json.loads(search_regulations.invoke("Peraturan apa saja tentang cipta kerja?"))
    assert [p["_key"] for p in result_topic] == ["uu-11-2020", "uu-6-2023"]

    results_num = json.loads(search_regulations.invoke("UU 13/2003"))
    assert [p["_key"] for p in results_num] == ["uu-13-2003"]

# test 2 check status, search legal basis, seach impact
def test_check_status_search_legal_basis_search_impact(mock_graph):
    status = json.loads(check_status.invoke("uu-25-1997"))
    assert status["status"] == "dicabut"
    assert [p["_key"] for p in status["dicabut_oleh"]] == ["uu-13-2003"]

    basis = json.loads(search_legal_basis.invoke({
        "regulation_key": "pp-35-2021",
        "max_depth": 2
    }))
    assert [p["_key"] for p in basis] == ["uu-13-2003"]

    impact = json.loads(search_impact.invoke({
        "regulation_key": "uu-13-2003",
        "max_depth": 2
    }))
    assert [p["_key"] for p in impact] == ["uu-11-2020", "uu-6-2023"]

#test 3 agent status
def test_agent_status(mock_graph, monkeypatch):
    fake_llm = FakeLLM([
        json.dumps({
            "intent": "status",
            "type": "UU",
            "number": "25",
            "year": "1997",
            "q": None,
            "language": "id",
        }),
        "UU 25/1997 dicabut oleh UU 13/2003 (uu-13-2003)",
    ])
    monkeypatch.setattr(agent_graph, "build_model", lambda: fake_llm)

    state = agent_graph.agent.invoke(_initial_state("Apakah UU 25/1997 masih berlaku?"))
    assert state["intent"] == "status"
    assert [s["_key"] for s in state["sources"]] == ["uu-25-1997", "uu-13-2003"]
    assert [step["tool"] for step in state["steps"]] == ["search_regulations", "check_status"]
    assert state["answer"] == "UU 25/1997 dicabut oleh UU 13/2003 (uu-13-2003)"
    assert len(fake_llm.calls) == 2

# test 4 agent flow not found
def test_agent_flow_not_found(mock_graph, monkeypatch):
    fake_llm = FakeLLM([
        json.dumps({
            "intent": "status",
            "type": "UU",
            "number": "99",
            "year": "9999",
            "q": None,
            "language": "id",
        }),
        "tidak perlu dipanggil"
    ])
    monkeypatch.setattr(agent_graph, "build_model", lambda: fake_llm)
    state = agent_graph.agent.invoke(_initial_state("Apakah UU 999/2025 masih berlaku?"))
    assert state["sources"] == []
    assert state["answer"] == "Tidak ada"
    assert len(fake_llm.calls) == 1
