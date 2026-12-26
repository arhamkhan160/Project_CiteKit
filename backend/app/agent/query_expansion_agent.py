from datetime import date

from langgraph.graph import END, StateGraph

from app.services.llm import ask

from .query_expansion_class import ExpandedQuery, QueryExpansionState

MAX_SEARCHES = 4
MAX_TITLES = 2
TIME_BUDGET = 12  # seconds

SYSTEM_PROMPT = """You turn a researcher's request into keyword searches for the OpenAlex paper index.

You get CURRENT_QUERY, and PREVIOUS_QUERIES from the same conversation, oldest first.
This year is {year}. Reply with JSON only, in this format:
{{"topic": "...", "searches": ["...", "..."], "titles": [], "year_from": null, "year_to": null}}

topic: CURRENT_QUERY in the user's own words, without dates and without filler such as "find me papers about". If CURRENT_QUERY only makes sense as a follow-up ("only for MRI", "newer ones"), combine it with the previous topic. Otherwise ignore PREVIOUS_QUERIES.
searches: {n} alternative searches for that topic, 3-6 keywords each, no quotes or operators. Vary synonyms and method names.
titles: exact titles of up to {titles} landmark papers on exactly this topic, only if you know them. Otherwise [].
year_from, year_to: publication years, inclusive, only when the user asks for a period ("since 2022", "before 2015", "last 5 years"). Otherwise null. Years that are part of the topic, such as "COVID-19 in 2020" or "ImageNet 2012", are not a publication period.
"""


def expand_query_node(state: QueryExpansionState) -> QueryExpansionState:
    """LangGraph node: understand the request and write the searches for it."""
    previous = "\n".join(state["previous_queries"]) or "(none)"
    expanded = ask(
        SYSTEM_PROMPT.format(year=date.today().year, n=MAX_SEARCHES, titles=MAX_TITLES),
        f"PREVIOUS_QUERIES:\n{previous}\n\nCURRENT_QUERY:\n{state['user_query']}",
        ExpandedQuery,
        budget=TIME_BUDGET,
    )
    return {**state, "expanded": expanded}


def create_query_expansion_agent():
    graph = StateGraph(QueryExpansionState)
    graph.add_node("expand", expand_query_node)
    graph.add_edge("expand", END)
    graph.set_entry_point("expand")
    return graph.compile()


query_expansion_agent = create_query_expansion_agent()


def expand_query(user_query: str, previous_queries: list[str]) -> ExpandedQuery:
    """Raises LLMUnavailable when no model answers."""
    return query_expansion_agent.invoke({
        "user_query": user_query,
        "previous_queries": previous_queries,
        "expanded": None,
    })["expanded"]
