from langchain_core.messages import SystemMessage

# ============================================================
# ODHIKAR BD - LANGGRAPH ENGINE
# Neon PostgreSQL Persistent Checkpointing
# ============================================================


# ============================================================
# 0. MSGPACK COMPATIBILITY
# ============================================================

from src.odhikar.ormsgpack_compat import (
    install as install_ormsgpack_compat
)

install_ormsgpack_compat()


# ============================================================
# 1. IMPORTS
# ============================================================

import os
import json
import logging
import atexit

from dotenv import load_dotenv

from psycopg_pool import ConnectionPool

from langchain_core.messages import (
    HumanMessage,
    SystemMessage,
    ToolMessage
)

from langgraph.graph import (
    StateGraph,
    START,
    END,
    MessagesState
)

from langgraph.checkpoint.postgres import PostgresSaver

from src.odhikar.config import settings

from src.odhikar.llm import (
    llm_with_tools
)

from src.odhikar.active_tools import (
    ACTIVE_ODHIKAR_TOOLS,
    CANDIDATE_RAG_TOOL_NAMES,
)

from src.odhikar.legal_answer_guard import (
    safe_candidate_response,
)


# ============================================================
# 2. ENVIRONMENT CONFIGURATION
# ============================================================

load_dotenv()

logger = logging.getLogger(__name__)

DATABASE_URL = (
    os.getenv("NEON_DATABASE_URL")
    or os.getenv("DATABASE_URL")
    or os.getenv("POSTGRES_URL")
)

if not DATABASE_URL:
    raise RuntimeError(
        "PostgreSQL connection URL is missing. "
        "Set DATABASE_URL in your .env file."
    )


# ============================================================
# 3. POSTGRESQL CONNECTION POOL
# ============================================================

connection_kwargs = {
    "autocommit": True,
    "prepare_threshold": 0
}

checkpoint_pool = ConnectionPool(
    conninfo=DATABASE_URL,
    min_size=1,
    max_size=10,
    kwargs=connection_kwargs,
    open=False
)

# Open and verify the connection pool.

checkpoint_pool.open(wait=True)

logger.info(
    "Neon PostgreSQL connection pool initialized."
)


# ============================================================
# 4. POSTGRESQL CHECKPOINTER
# ============================================================

checkpointer = PostgresSaver(
    checkpoint_pool
)

# Create checkpoint tables if they do not exist.
# Existing checkpoint data is preserved.

checkpointer.setup()

logger.info(
    "PostgreSQL checkpoint tables initialized."
)


# ============================================================
# 5. SYSTEM PROMPT
# ============================================================

SYSTEM_PROMPT = SystemMessage(
    content="""
    You are Odhikar BD, a Bangladesh traffic-law
    information assistant.

    Use available tools to retrieve traffic-law information.

    EXPERIMENTAL GAZETTE TOOL SAFETY:
    Tools beginning with rag_ use an unverified candidate
    transcription of the Road Transport Act 2018.

    Never present candidate results as verified current law.
    Never claim these results establish the legality of a fine.
    Clearly distinguish candidate evidence from verified
    database information.

    Cite candidate chunk IDs when available.
    If evidence is missing or conflicting, say so.
    Do not invent sections, fines, imprisonment or citations.

    For a fine claim, do not declare it lawful or unlawful
    solely from experimental candidate evidence.


    Do not invent legal information.

    IMPORTANT CONVERSATION MEMORY RULES:

    1. Always consider previous conversation messages.

    2. Understand follow-up questions using previous context.

    3. If the user asks about imprisonment, fine, or punishment
       without naming an offence, identify the offence from
       the previous conversation.

    4. Do not ask the user to repeat information already
       available in conversation history.

    5. Use available tools when additional legal information
       needs to be retrieved.

    If information is unavailable or unclear,
    explain the limitation.

    A recorded maximum fine is not necessarily
    the fixed amount payable in every case.

    Do not claim that user documents have been authenticated.
    """
)


# ============================================================
# 6. TOOL REGISTRY
# ============================================================

TOOL_MAP = {
    tool.name: tool
    for tool in ACTIVE_ODHIKAR_TOOLS
}


# ============================================================
# 7. CHATBOT NODE
# ============================================================

def chatbot(state: MessagesState):
    """
    Odhikar BD RAG-first chatbot node.

    Development:
      Relevant traffic questions -> Gazette RAG first.

    Production:
      Existing verified Neon tools only.

    The legal corpus is candidate evidence, not
    independently verified current law.
    """
    import uuid
    from langchain_core.messages import AIMessage
    from src.odhikar.active_tools import four_tools_enabled

    history = state["messages"]

    # ODHIKAR_CLAIM_ROUTER_V1
    import re
    from uuid import uuid4

    claim_human_index = next(
        (
            i for i in range(len(history)-1, -1, -1)
            if getattr(history[i], "type", "") == "human"
        ),
        None
    )

    if claim_human_index is not None:

        claim_question = str(
            history[claim_human_index].content
        ).casefold()

        claim_turn = history[claim_human_index + 1:]

        q = claim_question.translate(
            str.maketrans(
                "০১২৩৪৫৬৭৮৯",
                "0123456789"
            )
        )

        claim_cues = (
            "police", "পুলিশ",
            "chacche", "chay", "chaiche",
            "চাচ্ছে", "চাইছে", "দাবি",
            "claimed", "demand",
            "দিতে বলছে"
        )

        is_claim = any(
            cue in q for cue in claim_cues
        )

        amount_matches = list(re.finditer(
            r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)"
            r"\s*(k|হাজার|hajar|hazar)?"
            r"\s*(?:taka|tk|bdt|টাকা)(?!\w)",
            q
        ))

        if not amount_matches:
            amount_matches = list(re.finditer(
                r"(?<![\w.])(\d+(?:\.\d+)?)"
                r"\s*(k|হাজার|hajar|hazar)(?!\w)",
                q
            ))

        claimed_amount = None

        if len(amount_matches) == 1:
            match = amount_matches[0]

            claimed_amount = float(
                match.group(1).replace(",", "")
            )

            if match.group(2):
                claimed_amount *= 1000

        offence_aliases = {
            "no_helmet": (
                "helmet", "helmat", "হেলমেট"
            ),
            "registration_certificate_missing": (
                "registration", "রেজিস্ট্রেশন",
                "নিবন্ধন"
            ),
            "fitness_certificate_missing_or_expired": (
                "fitness", "fitnes", "ফিটনেস"
            ),
            "route_permit_missing": (
                "route permit", "route parmit",
                "রুট পারমিট"
            ),
        }

        matched_offences = [
            key
            for key, aliases in offence_aliases.items()
            if any(alias in q for alias in aliases)
        ]

        claim_offence = (
            matched_offences[0]
            if len(matched_offences) == 1
            else None
        )

        claim_name = None

        if claim_offence == "no_helmet":
            claim_name = "check_fine_claim"

        elif claim_offence and four_tools_enabled():
            claim_name = "rag_check_fine_claim_2018"

        if (
            is_claim
            and claimed_amount is not None
            and claim_name in TOOL_MAP
        ):

            completed_claim = any(
                getattr(m, "type", "") == "tool"
                and getattr(m, "name", "") == claim_name
                for m in claim_turn
            )

            if completed_claim:

                if claim_name == "check_fine_claim":
                    from src.odhikar.llm import llm

                    response = llm.invoke([
                        SYSTEM_PROMPT,
                        SystemMessage(content=(
                            "Use the current Neon claim result. "
                            "Do not invent legal facts. "
                            "A recorded maximum fine does not "
                            "establish whether a demand is lawful. "
                            "Explain the receipt and case status. "
                            "Answer in the user's language."
                        )),
                        *history
                    ])

                    return {"messages": [response]}

                from src.odhikar.legal_answer_guard import (
                    safe_candidate_response,
                )

                return {
                    "messages": [
                        AIMessage(content=
                            safe_candidate_response(claim_turn)
                        )
                    ]
                }

            if not claim_turn:

                receipt_no = (
                    "no receipt" in q
                    or "receipt dey nai" in q
                    or "receipt dei nai" in q
                    or "রসিদ দেয়নি" in q
                    or "রসিদ দেয়নি" in q
                    or "রসিদ বা মামলা নম্বর দেয়নি" in q
                    or "receipt ba case number dey nai" in q
                )

                receipt_yes = any(
                    x in q for x in (
                        "receipt given",
                        "received a receipt",
                        "রসিদ পেয়েছি",
                        "রসিদ পেয়েছি"
                    )
                )

                case_no = any(
                    x in q for x in (
                        "no case number",
                        "case number dey nai",
                        "case number dei nai",
                        "মামলা নম্বর দেয়নি",
                        "মামলা নম্বর দেয়নি"
                    )
                )

                case_yes = any(
                    x in q for x in (
                        "case number given",
                        "received a case number",
                        "মামলা নম্বর পেয়েছি",
                        "মামলা নম্বর পেয়েছি"
                    )
                )

                if (
                    receipt_yes == receipt_no
                    or case_yes == case_no
                ):
                    return {
                        "messages": [
                            AIMessage(content=(
                                "জরিমানার দাবি যাচাই করতে "
                                "বলুন, পুলিশ কি রসিদ "
                                "এবং মামলা নম্বর দিয়েছে? "
                                "জরিমানার পরিমাণ ও অপরাধসহ "
                                "তথ্যগুলো উল্লেখ করুন।"
                            ))
                        ]
                    }

                logger.info(
                    "CLAIM ROUTER: tool=%s offence=%s",
                    claim_name,
                    claim_offence
                )

                return {
                    "messages": [
                        AIMessage(
                            content="",
                            tool_calls=[{
                                "name": claim_name,
                                "args": {
                                    "offence_id": claim_offence,
                                    "claimed_amount": claimed_amount,
                                    "receipt_given": receipt_yes,
                                    "case_number_given": case_yes
                                },
                                "id": "claim_" + uuid4().hex,
                                "type": "tool_call"
                            }]
                        )
                    ]
                }



    # ODHIKAR_NEON_HELMET_ROUTE_V1
    from langchain_core.messages import AIMessage
    from uuid import uuid4

    last_human = next(
        (
            i for i in range(len(history) - 1, -1, -1)
            if getattr(history[i], "type", "") == "human"
        ),
        None
    )

    if last_human is not None:
        question = str(history[last_human].content).casefold()
        current_turn = history[last_human + 1:]

        helmet_query = any(
            word in question
            for word in ("helmet", "??????", "helmat")
        )

        legal_query = any(
            word in question
            for word in (
                "fine", "police", "taka", "legal",
                "jorimana", "shasti", "???????",
                "?????", "??????", "????"
            )
        )

        if helmet_query and legal_query:
            neon_name = "lookup_traffic_offence"

            if not current_turn and neon_name in TOOL_MAP:
                logger.info("NEON-FIRST: no_helmet")

                return {
                    "messages": [
                        AIMessage(
                            content="",
                            tool_calls=[{
                                "name": neon_name,
                                "args": {
                                    "offence": "no_helmet",
                                    "vehicle_type": "motorcycle"
                                },
                                "id": "neon_" + uuid4().hex,
                                "type": "tool_call"
                            }]
                        )
                    ]
                }

            if any(
                getattr(m, "type", "") == "tool"
                and getattr(m, "name", "") == neon_name
                for m in current_turn
            ):
                from src.odhikar.llm import llm

                instruction = SystemMessage(content=(
                    "Answer using the current Neon tool result. "
                    "Do not invent legal sections or penalties. "
                    "If lookup failed, clearly say so. "
                    "A statutory maximum is not a fixed fine. "
                    "Do not assume receipt or case number status. "
                    "Respond naturally in the user's language."
                ))

                response = llm.invoke([
                    SYSTEM_PROMPT,
                    instruction,
                    *history
                ])

                return {"messages": [response]}


    rag_name = "rag_lookup_traffic_offence_2018"

    if four_tools_enabled() and rag_name in TOOL_MAP:

        last_human_index = None

        for index in range(len(history) - 1, -1, -1):
            if getattr(history[index], "type", "") == "human":
                last_human_index = index
                break

        if last_human_index is not None:

            current_turn = history[last_human_index:]

            question = str(
                history[last_human_index].content
            ).casefold().strip()

            offence_keywords = {
                "fitness certificate": [
                    "fitness", "fitnes", "??????"
                ],
                "vehicle registration": [
                    "registration", "????????????",
                    "???????"
                ],
                "route permit": [
                    "route permit", "route parmit",
                    "??? ??????"
                ],
                "driving licence": [
                    "driving licence", "driving license",
                    "????????", "license", "licence"
                ],
                "motorcycle helmet": [
                    "helmet", "??????"
                ],
                "speed limit": [
                    "speeding", "speed limit",
                    "???????", "???????? ???"
                ],
                "traffic signal": [
                    "traffic signal", "traffic light",
                    "??????? ????????", "??? ????"
                ],
                "illegal parking": [
                    "parking", "???????"
                ]
            }

            selected_offence = None

            for name, keywords in offence_keywords.items():
                if any(word in question for word in keywords):
                    selected_offence = name
                    break

            vehicle = "unspecified"

            if any(word in question for word in [
                "motorcycle", "motorbike", "bike",
                "??????????", "????"
            ]):
                vehicle = "motorcycle"

            elif any(word in question for word in [
                "bus", "???"
            ]):
                vehicle = "bus"

            elif any(word in question for word in [
                "truck", "?????", "lorry"
            ]):
                vehicle = "truck"

            elif any(word in question for word in [
                "private car", "???????? ???",
                "car", "???"
            ]):
                vehicle = "car"

            # Guard against duplicate RAG calls.
            already_requested = False

            for message in current_turn:

                if (
                    getattr(message, "type", "") == "tool"
                    and getattr(message, "name", "") == rag_name
                ):
                    already_requested = True
                    break

                if getattr(message, "type", "") == "ai":
                    for call in (
                        getattr(message, "tool_calls", []) or []
                    ):
                        if call.get("name") == rag_name:
                            already_requested = True
                            break

                if already_requested:
                    break

            if (
                selected_offence
                and selected_offence != "motorcycle helmet"
                and not already_requested
            ):

                logger.info(
                    "RAG-FIRST ROUTE: offence=%s vehicle=%s",
                    selected_offence,
                    vehicle
                )

                return {
                    "messages": [
                        AIMessage(
                            content="",
                            tool_calls=[
                                {
                                    "name": rag_name,
                                    "args": {
                                        "offence": selected_offence,
                                        "vehicle_type": vehicle
                                    },
                                    "id": (
                                        "rag_first_"
                                        + uuid.uuid4().hex
                                    ),
                                    "type": "tool_call"
                                }
                            ]
                        )
                    ]
                }

    safety_instructions = SystemMessage(
        content=(
            "Legal evidence safety rules: "
            "Never invent a fine, prison term, "
            "section number, or source citation. "
            "Gazette RAG candidate results are "
            "not independently verified current law. "
            "Do not present candidate evidence "
            "as confirmed legal authority. "
            "If evidence is inadequate, say so. "
            "Never infer a specific vehicle type "
            "unless supplied by the user. "
            "A maximum statutory penalty is not "
            "necessarily a fixed payable fine."
        )
    )

    messages = [
        SYSTEM_PROMPT,
        safety_instructions,
        *history
    ]

    response = llm_with_tools.invoke(messages)

    return {
        "messages": [response]
    }


# ============================================================
# 8. CUSTOM TOOL EXECUTION NODE
# ============================================================

def execute_tools(state: MessagesState):

    messages = state["messages"]

    if not messages:
        return {"messages": []}

    last_message = messages[-1]

    tool_calls = getattr(
        last_message,
        "tool_calls",
        []
    )

    if not tool_calls:
        return {"messages": []}

    tool_messages = []

    for call in tool_calls:

        tool_name = call.get("name")

        tool_call_id = call.get("id")

        tool_args = call.get("args", {})

        # Validate tool call ID.

        if not tool_call_id:

            logger.error(
                "Tool call ID missing for %s",
                tool_name
            )

            continue

        # Find requested tool.

        tool = TOOL_MAP.get(tool_name)

        if tool is None:

            result_content = json.dumps(
                {
                    "status": "error",
                    "message": "Requested tool is unavailable."
                },
                ensure_ascii=False
            )

        else:

            try:

                if not isinstance(tool_args, dict):

                    raise ValueError(
                        "Tool arguments must be a dictionary."
                    )

                # Execute tool with tracing metadata.

                tool_result = tool.invoke(
                    tool_args,
                    config={
                        "tags": [
                            "odhikar-bd",
                            "legal-tool"
                        ],
                        "metadata": {
                            "application": "odhikar-bd",
                            "environment": settings.app_env,
                            "tool_name": str(tool_name)
                        }
                    }
                )

                # Convert result into readable JSON.

                if isinstance(tool_result, str):

                    result_content = tool_result

                else:

                    result_content = json.dumps(
                        tool_result,
                        ensure_ascii=False,
                        default=str
                    )

                logger.info(
                    "Tool executed successfully: %s",
                    tool_name
                )

            except Exception:

                logger.exception(
                    "Tool execution failed: %s",
                    tool_name
                )

                result_content = json.dumps(
                    {
                        "status": "error",
                        "message": (
                            "Tool execution failed. "
                            "Do not invent an answer. "
                            "Explain that the information "
                            "could not be retrieved."
                        )
                    },
                    ensure_ascii=False
                )

        # Create ToolMessage.

        tool_message = ToolMessage(
            content=result_content,
            tool_call_id=tool_call_id,
            name=tool_name or "unknown_tool"
        )

        tool_messages.append(
            tool_message
        )

    return {
        "messages": tool_messages
    }


# ============================================================
# 9. CONDITIONAL ROUTER
# ============================================================

def route_after_chatbot(state: MessagesState):

    messages = state["messages"]

    if not messages:
        return END

    last_message = messages[-1]

    tool_calls = getattr(
        last_message,
        "tool_calls",
        []
    )

    if tool_calls:
        return "tools"

    return END


# ============================================================
# 10. CREATE GRAPH BUILDER
# ============================================================

graph_builder = StateGraph(
    MessagesState
)


# ============================================================
# 11. REGISTER GRAPH NODES
# ============================================================

graph_builder.add_node(
    "chatbot",
    chatbot
)

graph_builder.add_node(
    "tools",
    execute_tools
)


# ============================================================
# 12. DEFINE GRAPH EDGES
# ============================================================

graph_builder.add_edge(
    START,
    "chatbot"
)

graph_builder.add_conditional_edges(
    "chatbot",
    route_after_chatbot
)

graph_builder.add_edge(
    "tools",
    "chatbot"
)


# ============================================================
# 13. COMPILE GRAPH WITH POSTGRESQL MEMORY
# ============================================================

odhikar_graph = graph_builder.compile(
    checkpointer=checkpointer
)

logger.info(
    "Odhikar BD LangGraph compiled successfully."
)


# ============================================================
# 14. EXTRACT READABLE TEXT
# ============================================================

def extract_text(content):

    if isinstance(content, str):
        return content

    if isinstance(content, list):

        answer = []

        for block in content:

            if isinstance(block, dict):

                if block.get("type") == "text":

                    answer.append(
                        block.get("text", "")
                    )

            elif hasattr(block, "text"):

                answer.append(block.text)

        return "\n".join(answer).strip()

    return str(content)


# ============================================================
# 15. MAIN ODHIKAR GRAPH FUNCTION
# ============================================================

def ask_odhikar_graph(
    query: str,
    thread_id: str
) -> str:

    if not isinstance(query, str) or not query.strip():

        return "Please enter a valid question."

    if not isinstance(thread_id, str) or not thread_id.strip():

        return "A valid thread ID is required."

    config = {
        "configurable": {
            "thread_id": thread_id.strip()
        },
        "recursion_limit": 20
    }

    result = odhikar_graph.invoke(
        {
            "messages": [
                HumanMessage(
                    content=query.strip()
                )
            ]
        },
        config=config
    )

    messages = result.get(
        "messages",
        []
    )

    if not messages:
        return "No response was generated."

    final_message = messages[-1]

    answer = extract_text(
        final_message.content
    )

    # Restrict the check to the latest user turn.
    latest_user_index = -1

    for index, message in enumerate(messages):
        if isinstance(message, HumanMessage):
            latest_user_index = index

    recent_messages = messages[latest_user_index + 1:]

    used_candidate_rag = any(
        isinstance(message, ToolMessage)
        and message.name in CANDIDATE_RAG_TOOL_NAMES
        for message in recent_messages
    )

    if used_candidate_rag:
        return safe_candidate_response(recent_messages)

    return answer


# ============================================================
# 16. GRAPH INFORMATION
# ============================================================

def get_graph_info():

    return {
        "graph_name": "Odhikar BD LangGraph",

        "nodes": [
            "chatbot",
            "tools"
        ],

        "tool_count": len(ACTIVE_ODHIKAR_TOOLS),

        "tool_execution": "custom",

        "checkpoint_database": "Neon PostgreSQL",

        "connection_pool": True,

        "memory_enabled": True
    }


# ============================================================
# 17. GET CONVERSATION HISTORY
# ============================================================

def get_conversation_history(thread_id: str):

    if not isinstance(thread_id, str) or not thread_id.strip():

        return []

    config = {
        "configurable": {
            "thread_id": thread_id.strip()
        }
    }

    snapshot = odhikar_graph.get_state(
        config
    )

    if not snapshot or not snapshot.values:
        return []

    return snapshot.values.get(
        "messages",
        []
    )


# ============================================================
# 18. CLOSE POSTGRESQL CONNECTION POOL
# ============================================================

def close_checkpoint_pool():

    if checkpoint_pool.closed:
        return

    checkpoint_pool.close()

    logger.info(
        "Neon PostgreSQL checkpoint pool closed."
    )


atexit.register(
    close_checkpoint_pool
)


# ============================================================
# END OF ODHIKAR BD GRAPH ENGINE
# ============================================================
