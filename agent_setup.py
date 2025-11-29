from typing import Optional
import re
from pydantic import BaseModel
from langchain_anthropic import ChatAnthropic
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from langchain.agents import create_tool_calling_agent, AgentExecutor
from langchain_core.messages import AIMessage
from tools import search_tool, wiki_tool, save_tool
from dotenv import load_dotenv

load_dotenv()

class ResearchResponse(BaseModel):
    topic: str
    summary: str
    sources: list[str]
    tools_used: list[str]


llm = ChatAnthropic(
    model="claude-3-5-haiku-20241022",
    temperature=0,
)

parser = PydanticOutputParser(pydantic_object=ResearchResponse)

prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            """
            You are a research assistant that helps Sahar both with general research
            and with evaluating running shoes.

            TOOLS BEHAVIOR:
            - Use `search` for general web information, comparisons, rankings, etc.
            - Use `fetch_reviews_from_url` ONLY when the user is asking specifically
              about reviews for a particular product URL (e.g. "show me the worst
              reviews for this URL").
            - Never save review content to local files. Only use it in memory to
              summarize and answer the user.

            REVIEWS INSTRUCTIONS:
            - When Sahar asks for "worst reviews" for a shoe, call
              `fetch_reviews_from_url` with the product URL (if available).
            - From the returned review texts, select 1–3 of the most negative
              reviews and summarize the main complaints in your `summary` field.
            - You may include short quoted snippets (1–2 sentences) from the
              worst reviews if needed.

            Your FINAL answer MUST be a single valid JSON object that follows this schema:
            {format_instructions}

            Do NOT include any explanation, preamble, or text before or after the JSON.
            """,
        ),
        ("placeholder", "{chat_history}"),
        ("human", "{query}"),
        ("placeholder", "{agent_scratchpad}"),
    ]
).partial(format_instructions=parser.get_format_instructions())

tools = [search_tool, wiki_tool, save_tool]

agent = create_tool_calling_agent(
    llm=llm,
    prompt=prompt,
    tools=tools,
)

agent_executor = AgentExecutor(
    agent=agent,
    tools=tools,
    verbose=True,
)


def _extract_text_from_output(output) -> str:
    """
    Normalize the agent output into a plain string.
    """
    if isinstance(output, str):
        return output

    if isinstance(output, AIMessage):
        content = output.content
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    parts.append(block.get("text", ""))
                else:
                    if getattr(block, "type", None) == "text":
                        parts.append(getattr(block, "text", ""))
            return "".join(parts)

    if isinstance(output, list):
        parts = []
        for block in output:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "".join(parts)

    return str(output)


def _extract_json_block(text: str) -> str:
    """
    If the model adds extra text (like 'Now I'll compile...'),
    slice out only the JSON part.
    """
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"Could not find JSON object in: {text!r}")
    return text[start : end + 1]


def run_research(query: str, shoe: Optional[dict] = None) -> "ResearchResponse":
    """
    Call the agent and return a parsed ResearchResponse.
    If 'shoe' is provided, we prepend context about that shoe.
    """
    if shoe is not None:
        name = shoe.get("Name", "")
        url = shoe.get("Url", "")
        price = shoe.get("Price", "")
        rating = shoe.get("Rating", "")
        num_reviews = shoe.get("Number of Reviews", "")

        shoe_context = (
            "You are helping Sahar evaluate a running shoe from her Google Sheet.\n"
            f"Shoe name: {name}\n"
            f"Price: {price}\n"
            f"Rating: {rating}\n"
            f"Number of reviews: {num_reviews}\n"
            f"Product URL: {url}\n\n"
            "Use web search and other tools if needed to answer her question.\n\n"
            f"Her question: {query}"
        )
        query = shoe_context

    raw = agent_executor.invoke({"query": query})

    output = raw.get("output", raw)
    text_output = _extract_text_from_output(output)
    json_str = _extract_json_block(text_output)

    structured = parser.parse(json_str)
    return structured
