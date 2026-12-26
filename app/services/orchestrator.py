import json
import time
from typing import Any, Literal, TypedDict
from langfuse import propagate_attributes
from langgraph.graph import END, START, StateGraph

from app.schemas.query import RouteDecision
from app.services.doc_retriever import search_policy_docs
from app.services.llm import chat_json, chat_text
from app.services.sql_agent import run_safe_sql
from app.services.telemetry import get_langfuse_client, get_langfuse_handler


class AgentState(TypedDict):
    question: str
    route: Literal["sql_only", "doc_only", "hybrid"]
    policy_citations: list[dict[str, Any]]
    sql_query: str | None
    sql_rows: list[dict[str, Any]]
    sql_error: str | None
    answer: str


ROUTER_PROMPT = """
Classify the user's question into one of three routes and return JSON:
{"route": "sql_only" | "doc_only" | "hybrid", "reasoning": "<1 sentence>"}

Guidelines:
- "sql_only": Purely quantitative queries over employee/expense records (totals, counts, averages, dates, departments) with NO policy rule lookup needed.
- "doc_only": Purely asking about written company expense policies, spending limits, approval rules, or receipt rules.
- "hybrid": Requires BOTH checking company policy rules AND querying expense records (e.g., finding policy violations, over-limit claims, missing required receipts).
"""


def route_node(state: AgentState) -> dict:
    t0 = time.perf_counter()
    raw = chat_json(ROUTER_PROMPT, state["question"])
    decision = RouteDecision(**raw)
    print(f"[TIMER] route_node ({decision.route}): {time.perf_counter() - t0:.2f}s")
    return {"route": decision.route}


def doc_node(state: AgentState) -> dict:
    t0 = time.perf_counter()
    citations = search_policy_docs(state["question"], top_k=4)
    print(f"[TIMER] doc_node: {time.perf_counter() - t0:.2f}s")
    return {"policy_citations": citations}


def sql_node(state: AgentState) -> dict:
    t0 = time.perf_counter()
    citations = state.get("policy_citations", [])
    policy_context = "\n\n".join(
        f"[{c['source_file']} p.{c['page_number']}]: {c['excerpt']}" for c in citations
    )
    result = run_safe_sql(state["question"], policy_context=policy_context)
    print(f"[TIMER] sql_node: {time.perf_counter() - t0:.2f}s")
    return {
        "sql_query": result["sql_query"],
        "sql_rows": result["sql_rows"],
        "sql_error": result["sql_error"],
    }


def synthesize_node(state: AgentState) -> dict:
    t0 = time.perf_counter()
    if state.get("sql_error") and not state.get("policy_citations"):
        return {
            "answer": f"I could not execute that database query safely: {state['sql_error']}"
        }

    system_prompt = (
        "You are an Expense & Policy Auditor assistant. Answer concisely and accurately "
        "using ONLY the provided SQL results and policy excerpts. Cite policy rules by "
        "filename and page number. Never invent numbers or rows."
    )

    payload = {
        "question": state["question"],
        "route": state["route"],
        "policy_excerpts": state.get("policy_citations", []),
        "executed_sql": state.get("sql_query"),
        "sql_rows": state.get("sql_rows", [])[:30],
        "sql_error": state.get("sql_error"),
    }
    answer = chat_text(system_prompt, json.dumps(payload, indent=2))
    print(f"[TIMER] synthesize_node: {time.perf_counter() - t0:.2f}s")
    return {"answer": answer}


def _after_route(state: AgentState) -> str:
    return "sql_node" if state["route"] == "sql_only" else "doc_node"


def _after_doc(state: AgentState) -> str:
    return "sql_node" if state["route"] == "hybrid" else "synthesize_node"


def build_graph():
    builder = StateGraph(AgentState)
    builder.add_node("route_node", route_node)
    builder.add_node("doc_node", doc_node)
    builder.add_node("sql_node", sql_node)
    builder.add_node("synthesize_node", synthesize_node)

    builder.add_edge(START, "route_node")
    builder.add_conditional_edges(
        "route_node",
        _after_route,
        {"sql_node": "sql_node", "doc_node": "doc_node"},
    )
    builder.add_conditional_edges(
        "doc_node",
        _after_doc,
        {"sql_node": "sql_node", "synthesize_node": "synthesize_node"},
    )
    builder.add_edge("sql_node", "synthesize_node")
    builder.add_edge("synthesize_node", END)
    return builder.compile()


graph = build_graph()


def run_hybrid_query(question: str) -> dict:
    initial_state: AgentState = {
        "question": question,
        "route": "hybrid",
        "policy_citations": [],
        "sql_query": None,
        "sql_rows": [],
        "sql_error": None,
        "answer": "",
    }

    client = get_langfuse_client()
    handler = get_langfuse_handler()
    config = {"callbacks": [handler]} if handler else {}

    if client is None:
        return graph.invoke(initial_state, config=config)

    with client.start_as_current_observation(
        as_type="span",
        name="hybrid-sql-rag-query",
        input={"question": question},
    ) as root:
        with propagate_attributes(tags=["hybrid-sql-rag"]):
            result = graph.invoke(initial_state, config=config)
        root.update(
            output={
                "route": result.get("route"),
                "sql_query": result.get("sql_query"),
                "sql_error": result.get("sql_error"),
                "citation_count": len(result.get("policy_citations", [])),
                "answer": result.get("answer"),
            }
        )
        return result