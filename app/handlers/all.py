from aiogram import Router
from app.handlers.common import router as common_router
from app.handlers.student import router as student_router
from app.handlers.admin import router as admin_router
from app.handlers.review import router as review_router

router = Router()
router.include_routers(common_router, student_router, admin_router, review_router)
