from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from backend.chatbot import get_ai_response

app = FastAPI(
    title="SIMATS College AI Assistant",
    description="Public college information chatbot",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    question: str


@app.get("/")
def home():
    return {
        "message": "Welcome to SIMATS College AI Assistant!",
        "status": "Backend is running"
    }


@app.post("/ask")
def ask_question(request: ChatRequest):
    response = get_ai_response(request.question)
    return {"answer": response}