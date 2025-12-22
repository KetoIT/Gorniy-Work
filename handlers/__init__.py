from .common import router as common_router
from .customer import router as customer_router
from .executor import router as executor_router
from .admin import router as admin_router
from .order_management import router as order_management_router

routers = [common_router, customer_router, executor_router, admin_router, order_management_router]

__all__ = ["routers"]

