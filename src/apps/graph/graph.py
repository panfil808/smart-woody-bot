import logging
from typing import Literal

from langgraph.graph import END, START, StateGraph

from apps.graph.nodes.classification import classification_node
from apps.graph.nodes.data_collection import data_collection_node
from apps.graph.state import GraphState

logger = logging.getLogger(__name__)


def _route_after_classification(
    state: GraphState,
) -> Literal["data_collection", "__end__"]:
    """
    После классификации:
    - rejected → завершаем граф (ответ уже записан в state)
    - collecting → переходим к сбору данных
    """
    if state["status"] == "rejected":
        return END
    return "data_collection"


def _route_after_collection(
    state: GraphState,
) -> Literal["__end__"]:
    """
    После узла сбора данных всегда завершаем граф.
    Граф прерывается через interrupt_before, поэтому при следующем
    сообщении пользователя выполнение возобновится с data_collection_node.
    """
    return END


def build_graph() -> StateGraph:
    """Собирает и компилирует граф без checkpointer"""
    builder = StateGraph(GraphState)

    builder.add_node("classification", classification_node)
    builder.add_node("data_collection", data_collection_node)

    builder.add_edge(START, "classification")
    builder.add_conditional_edges("classification", _route_after_classification)
    builder.add_conditional_edges("data_collection", _route_after_collection)

    return builder


def compile_graph(checkpointer=None):
    """
    Компилирует граф с переданным checkpointer
    """
    builder = build_graph()
    return builder.compile(checkpointer=checkpointer)
