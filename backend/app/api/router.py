from fastapi import APIRouter

from app.api.routers import admin, auth, catalog, finance, inventory, parties, payments, purchasing, reports, selling, staff, warranty

api_router = APIRouter(prefix="/api")
for module in (auth, admin, catalog, inventory, parties, purchasing, selling, payments, finance, staff, warranty, reports):
    api_router.include_router(module.router)
