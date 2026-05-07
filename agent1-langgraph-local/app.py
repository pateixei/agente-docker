"""
API FastAPI que expõe o agente LangGraph via HTTP.
"""

from fastapi import FastAPI
from pydantic import BaseModel
from langchain_core.messages import HumanMessage

from agent import agent

app = FastAPI(title="LangGraph Agent API")


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    reply: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    result = agent.invoke({"messages": [HumanMessage(content=req.message)]})
    last_message = result["messages"][-1]
    return ChatResponse(reply=last_message.content)
