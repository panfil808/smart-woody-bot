from typing import Literal

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from apps.graph.nodes.classification import classification_node
from apps.graph.nodes.data_collection import data_collection_node
from apps.graph.state import GraphState

# Синглтон скомпилированного графа. Инициализируется при старте ASGI-сервера
# через graph_lifespan_manager и живёт всё время работы процесса
_compiled_graph: CompiledStateGraph | None = None


def get_graph() -> CompiledStateGraph:
    if _compiled_graph is None:
        raise RuntimeError("Граф не инициализирован. Запущен ли ASGI lifespan?")
    return _compiled_graph


def set_graph(graph: CompiledStateGraph | None) -> None:
    global _compiled_graph
    _compiled_graph = graph


def _route_after_classification(
    state: GraphState,
) -> Literal["data_collection", "__end__"]:
    """
    После классификации:
    - rejected → завершаем граф (ответ уже записан в state)
    - иначе → переходим к сбору данных
    """
    if state["status"] == "rejected":
        return END
    return "data_collection"


def _route_after_collection(
    state: GraphState,
) -> Literal["__end__"]:
    """
    После data_collection_node всегда завершаем граф.
    Если данные собраны не полностью, нода вызывает interrupt() до выхода —
    граф приостанавливается и при следующем сообщении возобновляется
    с того же места через Command(resume=text).
    """
    return END


def build_graph() -> StateGraph:
    builder = StateGraph(GraphState)

    builder.add_node("classification", classification_node)
    builder.add_node("data_collection", data_collection_node)

    builder.add_edge(START, "classification")
    builder.add_conditional_edges("classification", _route_after_classification)
    builder.add_conditional_edges("data_collection", _route_after_collection)

    return builder


def compile_graph(checkpointer=None) -> CompiledStateGraph:
    builder = build_graph()
    return builder.compile(checkpointer=checkpointer)
