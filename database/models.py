from typing import Optional
from dataclasses import dataclass
from datetime import datetime


@dataclass
class User:
    id: int
    telegram_id: int
    role: str
    nickname: str
    rating: float
    total_orders: int
    completed_orders: int
    created_at: datetime


@dataclass
class Order:
    id: int
    unique_id: str
    customer_id: int
    executor_id: Optional[int]
    status: str
    works_count: int
    deadline_days: int
    comment: Optional[str]
    method_files: Optional[str]
    extras: Optional[str]
    estimated_price: Optional[str]
    executor_price: Optional[int]
    price_comment: Optional[str]
    result_file_id: Optional[str]
    refusal_reason: Optional[str]
    deadline: Optional[datetime]
    completed_works: Optional[int]
    completion_comment: Optional[str]
    completion_location: Optional[str]
    payment_details: Optional[str]
    cancellation_requested: Optional[int]
    ready_for_review: Optional[int]
    created_at: datetime
    updated_at: datetime


@dataclass
class Review:
    id: int
    order_id: int
    customer_id: int
    executor_id: int
    rating: int
    comment: Optional[str]
    created_at: datetime
