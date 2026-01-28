from aiogram.fsm.state import State, StatesGroup


class ChatMode(StatesGroup):
    """
    Состояние анонимного чата по конкретному заказу.

    В FSM храним order_id и роль пользователя (customer/executor),
    чтобы маршрутизировать сообщения между сторонами.
    """

    active = State()


