from typing import TypedDict


class GraphState(TypedDict):
    """Состояние LangGraph-графа на протяжении всего диалога"""

    # Идентификатор пользователя — используется как ключ потока checkpointer
    telegram_id: str

    # Последнее сообщение пользователя, переданное в граф при текущем вызове
    user_message: str

    # Первое сообщение пользователя — сохраняется при классификации,
    # передаётся LLM на каждом шаге сбора для извлечения данных из исходного запроса
    first_message: str

    # ID темы, определённой классификатором (None до классификации)
    topic_id: int | None

    # Данные, уже собранные у пользователя: {"field_name": "значение", ...}
    collected_data: dict

    # Текст ответа, который бот отправит пользователю
    response: str

    # Текущее состояние диалога — зеркалируется в Dialog.state
    status: str  # classifying | collecting | done | rejected
