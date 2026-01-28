from aiogram.fsm.state import State, StatesGroup


class OrderCreation(StatesGroup):
    works_count = State()
    deadline_days = State()
    comment = State()
    method_files = State()
    # Ввод желаемой цены или диапазона от заказчика
    price_input = State()
    confirm = State()


class ExecutorPrice(StatesGroup):
    price = State()
    price_comment = State()


class UploadResult(StatesGroup):
    result_file = State()


class OrderProgress(StatesGroup):
    completed_works = State()


class OrderCompletion(StatesGroup):
    completion_comment = State()
    completion_location = State()
    payment_details = State()


class BidForm(StatesGroup):
    """FSM для оформления отклика исполнителя на заказ."""

    price = State()
    deadline = State()
    comment = State()
