"""FastAPI endpoints for the AgentDesk AI portfolio prototype.

Only synthetic records are exposed; no accounts or logins; ticket creation is synthetic and explicitly confirmed.
Never provide hosted model keys to browser clients.
"""
import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agentdesk.chat.schemas import ChatRequest, ChatResponse
from agentdesk.chat.service import answer_chat
from agentdesk.llm.router import ModelRouter
from agentdesk.schemas import ShipmentAnswer
from agentdesk.services.support import answer_shipment
from agentdesk.tools.synthetic import SyntheticOrderTools

load_dotenv()

app = FastAPI(
    title="AgentDesk AI API",
    description="Synthetic customer-support investigation and ticket workflow demo",
    version="0.5.0",
)
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

tools = SyntheticOrderTools()


class InvestigationRequest(BaseModel):
    order_id: str = Field(min_length=1, max_length=32, pattern=r"^ORD-[A-Za-z0-9-]+$")
    question: str = Field(min_length=1, max_length=1000)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "agentdesk-ai", "inference_mode": os.getenv("LLM_MODE", "mock")}


@app.get("/api/orders")
def list_orders() -> dict:
    return {
        "orders": [
            {"order_id": order_id, "status": details.get("status", "unknown")}
            for order_id, details in sorted(tools.orders.items())
        ]
    }


@app.post("/api/investigate", response_model=ShipmentAnswer)
def investigate(request: InvestigationRequest) -> ShipmentAnswer:
    return answer_shipment(
        question=request.question,
        order_id=request.order_id,
        tools=tools,
        router=ModelRouter(),
    )


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """Unified chat: route simple or orchestrated requests and return a trace."""
    return answer_chat(request, tools=tools, router=ModelRouter())
