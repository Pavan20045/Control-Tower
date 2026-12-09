from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.errors import register_error_handlers
from app.core.logging import RequestIdMiddleware
from app.routers import ai, exceptions, health, locations, orders, skus, supply

app = FastAPI(
    title="Supply Chain Order Promising & Inventory Control Tower",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestIdMiddleware)
register_error_handlers(app)

app.include_router(health.router, prefix="/api/v1")
app.include_router(skus.router, prefix="/api/v1")
app.include_router(locations.router, prefix="/api/v1")
app.include_router(supply.router, prefix="/api/v1")
app.include_router(orders.router, prefix="/api/v1")
app.include_router(exceptions.router, prefix="/api/v1")
app.include_router(ai.router, prefix="/api/v1")
