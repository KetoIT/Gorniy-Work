from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from typing import List, Optional


def get_role_selection_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="👤 Заказчик", callback_data="role_customer"),
            InlineKeyboardButton(text="⚙️ Исполнитель", callback_data="role_executor")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_profile_keyboard(role: str) -> InlineKeyboardMarkup:
    """Клавиатура для профиля. Для исполнителей добавляет кнопку редактирования карты."""
    buttons = [
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_menu")]
    ]
    
    if role == "executor":
        buttons.insert(0, [InlineKeyboardButton(text="✏️ Изменить реквизиты", callback_data="profile_edit_payment")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_review_keyboard(order_id: int, executor_id: int) -> InlineKeyboardMarkup:
    """Клавиатура для предложения оставить отзыв после завершения заказа."""
    buttons = [
        [
            InlineKeyboardButton(text="⭐ Оставить отзыв", callback_data=f"review_order_{order_id}_{executor_id}"),
            InlineKeyboardButton(text="⏭️ Пропустить", callback_data=f"skip_review_{order_id}")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_payment_method_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для выбора способа вывода средств."""
    buttons = [
        [
            InlineKeyboardButton(text="📱 СБП", callback_data="payment_method_sbp"),
            InlineKeyboardButton(text="💳 Карта", callback_data="payment_method_card")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_rating_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для выбора оценки от 1 до 10."""
    buttons = []
    for i in range(1, 11):
        buttons.append([InlineKeyboardButton(text=f"{i}/10", callback_data=f"rating_{i}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_main_menu_keyboard(role: str) -> InlineKeyboardMarkup:
    if role == "customer":
        buttons = [
            [
                InlineKeyboardButton(text="📝 Создать заказ", callback_data="menu_create_order"),
                InlineKeyboardButton(text="📦 Мои заказы", callback_data="menu_my_orders")
            ],
            [
                InlineKeyboardButton(text="👤 Профиль", callback_data="menu_profile"),
                InlineKeyboardButton(text="🔄 Сменить роль", callback_data="menu_change_role")
            ],
            [
                InlineKeyboardButton(text="💬 Поддержка", url="https://t.me/m/CSlSCvHLZmNi")
            ]
        ]
    elif role == "executor":
        buttons = [
            [
                InlineKeyboardButton(text="📋 Доступные заказы", callback_data="menu_available_orders"),
                InlineKeyboardButton(text="📦 Мои заказы", callback_data="menu_my_orders")
            ],
            [
                InlineKeyboardButton(text="👤 Профиль", callback_data="menu_profile"),
                InlineKeyboardButton(text="🔄 Сменить роль", callback_data="menu_change_role")
            ],
            [
                InlineKeyboardButton(text="💬 Поддержка", url="https://t.me/m/CSlSCvHLZmNi")
            ]
        ]
    else:
        buttons = [
            [
                InlineKeyboardButton(text="📦 Все заказы", callback_data="menu_all_orders"),
                InlineKeyboardButton(text="📊 Статистика", callback_data="menu_statistics")
            ],
            [
                InlineKeyboardButton(text="📢 Рассылка", callback_data="admin_broadcast"),
                InlineKeyboardButton(text="🗑️ Удалить заказ", callback_data="admin_delete_orders")
            ],
            [
                InlineKeyboardButton(text="💾 Скачать БД", callback_data="admin_download_db"),
            ],
            [
                InlineKeyboardButton(text="🔄 Сменить роль", callback_data="menu_change_role")
            ],
            [
                InlineKeyboardButton(text="💬 Поддержка", url="https://t.me/m/CSlSCvHLZmNi")
            ]
        ]
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_chat_exit_inline_keyboard(order_id: int) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text="🚪 Выйти из чата", callback_data=f"exit_chat_{order_id}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_back_to_menu_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_order_confirm_keyboard(order_id: int) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"order_confirm_{order_id}"),
            InlineKeyboardButton(text="✏️ Изменить", callback_data=f"order_edit_{order_id}")
        ],
        [
            InlineKeyboardButton(text="🗑️ Удалить", callback_data=f"order_delete_{order_id}")
        ],
        [
            InlineKeyboardButton(text="➕ Дополнительные услуги", callback_data=f"order_extras_{order_id}")
        ],
        [
            InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_extras_keyboard(order_id: int, selected_extras: List[str] = None) -> InlineKeyboardMarkup:
    if selected_extras is None:
        selected_extras = []
    
    extras = [
        ("Заполнить штамп", "stamp"),
        ("Очень срочно", "urgent"),
        ("Дополнительная проверка", "check"),
        ("Оформление по ГОСТ", "gost")
    ]
    
    buttons = []
    for name, key in extras:
        prefix = "✅" if key in selected_extras else "☐"
        buttons.append([
            InlineKeyboardButton(
                text=f"{prefix} {name}",
                callback_data=f"extra_toggle_{order_id}_{key}"
            )
        ])
    
    buttons.append([
        InlineKeyboardButton(text="✅ Готово", callback_data=f"extras_done_{order_id}")
    ])
    buttons.append([
        InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
    ])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_available_order_keyboard(order_id: int) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="📋 Посмотреть задание", callback_data=f"view_order_{order_id}")
        ],
        [
            InlineKeyboardButton(text="💬 Откликнуться", callback_data=f"bid_start_{order_id}")
        ],
        [
            InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_order_view_keyboard(order_id: int) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="💬 Откликнуться", callback_data=f"bid_start_{order_id}"),
            InlineKeyboardButton(text="❌ Отказаться", callback_data=f"refuse_order_{order_id}")
        ],
        [
            InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_price_setup_keyboard(order_id: int) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="💰 Указать цену", callback_data=f"set_price_{order_id}"),
            InlineKeyboardButton(text="❌ Отказаться", callback_data=f"refuse_order_{order_id}")
        ],
        [
            InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_executor_order_actions_keyboard(order_id: int) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="📤 Загрузить результат", callback_data=f"upload_result_{order_id}"),
            InlineKeyboardButton(text="❌ Отказаться", callback_data=f"refuse_taken_order_{order_id}")
        ],
        [
            InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_refusal_reasons_keyboard(order_id: int) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="⏰ Не успеваю", callback_data=f"refuse_reason_{order_id}_time")
        ],
        [
            InlineKeyboardButton(text="🚫 Не могу выполнить", callback_data=f"refuse_reason_{order_id}_cant")
        ],
        [
            InlineKeyboardButton(text="🔄 Передумал", callback_data=f"refuse_reason_{order_id}_changed")
        ],
        [
            InlineKeyboardButton(text="⚠️ Форс-мажор", callback_data=f"refuse_reason_{order_id}_force")
        ],
        [
            InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_skip_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="⏭️ Пропустить", callback_data="skip_action")
        ],
        [
            InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_order_management_keyboard(
    order_id: int,
    role: str,
    status: str,
    payment_status: Optional[str] = None,
) -> InlineKeyboardMarkup:
    """
    Клавиатура управления заказом.

    Для заказчика в статусе ready_for_review добавляем кнопку оплаты,
    если заказ ещё не оплачен (payment_status != 'paid').
    """
    buttons: List[List[InlineKeyboardButton]] = []

    if role == "executor":
        if status == "in_progress":
            buttons.append(
                [
                    InlineKeyboardButton(
                        text="📊 Указать прогресс",
                        callback_data=f"set_progress_{order_id}",
                    )
                ]
            )
            buttons.append(
                [
                    InlineKeyboardButton(
                        text="✅ Завершить заказ",
                        callback_data=f"complete_order_{order_id}",
                    ),
                    InlineKeyboardButton(
                        text="❌ Отменить заказ",
                        callback_data=f"request_cancel_{order_id}",
                    ),
                ]
            )
        elif status == "pending":
            buttons.append(
                [
                    InlineKeyboardButton(
                        text="❌ Отменить заказ",
                        callback_data=f"cancel_order_{order_id}",
                    )
                ]
            )
    elif role == "customer":
        if status == "pending":
            # Для заказчика в статусе ожидания добавляем кнопку просмотра откликов
            buttons.append(
                [
                    InlineKeyboardButton(
                        text="💬 Посмотреть отклики",
                        callback_data=f"view_bids_{order_id}",
                    )
                ]
            )
        # Для активных заказов добавляем кнопку запроса отмены
        if status == "in_progress":
            buttons.append(
                [
                    InlineKeyboardButton(
                        text="❌ Отказаться от заказа",
                        callback_data=f"customer_request_cancel_{order_id}",
                    )
                ]
            )
        if status == "ready_for_review":
            # Кнопка оплаты доступна только если ещё не оплачен
            if payment_status != "paid":
                buttons.append(
                    [
                        InlineKeyboardButton(
                            text="💳 Оплатить заказ",
                            callback_data=f"pay_order_{order_id}",
                        )
                    ]
                )
            buttons.append(
                [
                    InlineKeyboardButton(
                        text="✅ Подтвердить завершение",
                        callback_data=f"confirm_completion_{order_id}",
                    ),
                    InlineKeyboardButton(
                        text="❌ Отклонить",
                        callback_data=f"reject_completion_{order_id}",
                    ),
                ]
            )
        elif status == "cancellation_requested":
            buttons.append(
                [
                    InlineKeyboardButton(
                        text="✅ Подтвердить отмену",
                        callback_data=f"confirm_cancel_{order_id}",
                    ),
                    InlineKeyboardButton(
                        text="❌ Отклонить отмену",
                        callback_data=f"reject_cancel_{order_id}",
                    ),
                ]
            )

    # В рабочих статусах добавляем кнопку открытия чата для обеих ролей
    if status in ("in_progress", "ready_for_review"):
        buttons.append(
            [
                InlineKeyboardButton(
                    text="💬 Открыть чат", callback_data=f"open_chat_{order_id}"
                )
            ]
        )

    buttons.append(
        [InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")]
    )

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_order_detail_keyboard(order_id: int, role: str, status: str) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="⚙️ Управление заказом", callback_data=f"manage_order_{order_id}")
        ],
        [
            InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_estimated_price_keyboard() -> InlineKeyboardMarkup:
    """
    Заглушка для старой клавиатуры с фиксированными диапазонами цены.

    Логика выбора диапазона теперь реализована через текстовый ввод,
    поэтому здесь оставляем только кнопку возврата в меню.
    """
    buttons = [
        [
            InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_to_menu")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)
