from langchain_core.tools import tool

from src.services.web_research import research_finance_web


@tool(response_format="content_and_artifact")
async def research_web(query: str, force_live: bool = False) -> tuple[str, dict]:
    """Research the public web with Tavily search for general financial advice
    or facts that can change over time. Use this before answering about regulations,
    tax, interest rates, financial products, current events, or general advice.

    Never use this for a user's transaction, budget, or goal data; use the internal
    database tools instead. Do not include personal data in the query. If the tool
    reports insufficient evidence, retry once with a more precise query or say that
    there is not enough reliable source material to answer.

    The returned content includes a "Nguon co the trich dan" source list for internal
    grounding only — the frontend already renders sources in its own sidebar, so the
    final answer to the user must NOT repeat those titles/URLs, and must end with a
    `suggest_replies` next-step suggestion instead of a generic open-ended question.

    Args:
        query: A general research topic without personal or transaction data.
        force_live: True for latest information, rates, tax, regulations, or other
            questions that must bypass a still-valid cache entry.
    """
    result = await research_finance_web(query, force_live=force_live)
    artifact = result.as_artifact()
    artifact["query"] = query
    artifact["result_count"] = len(result.citations)
    return result.as_tool_content(), artifact
