from aiogram.fsm.state import State, StatesGroup


class OrderCreation(StatesGroup):
    works_count = State()
    deadline_days = State()
    comment = State()
    method_files = State()
    estimated_price = State()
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
