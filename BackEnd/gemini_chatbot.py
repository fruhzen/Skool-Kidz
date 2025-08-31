from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
import requests
import os
import logging
from bson import ObjectId
import uuid
import json  # ✅ Added for proper JSON parsing

# Set up logging
logger = logging.getLogger(__name__)

# Pydantic models
class ChatMessage(BaseModel):
    message: str
    session_id: Optional[str] = None
    user_id: Optional[str] = None

class BotResponse(BaseModel):
    response: str
    session_id: str
    message_id: str

class ChatHistoryItem(BaseModel):
    type: str  # 'user' or 'bot'
    content: str
    timestamp: datetime

class ChatSession(BaseModel):
    session_id: str
    user_id: Optional[str] = None
    history: List[ChatHistoryItem]
    created_at: datetime
    updated_at: datetime

router = APIRouter()

# Ollama Qwen API endpoint
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")

# In-memory storage for chat sessions (for simplicity)
chat_sessions = {}

@router.post("/chat", response_model=BotResponse)
async def chat_with_qwen(chat_message: ChatMessage):
    """
    Chat with Qwen AI assistant (Ollama)
    """
    try:
        # Generate or use provided session ID
        if not chat_message.session_id:
            session_id = str(uuid.uuid4())
            chat_sessions[session_id] = {
                "session_id": session_id,
                "user_id": chat_message.user_id,
                "history": [],
                "created_at": datetime.now(),
                "updated_at": datetime.now()
            }
        else:
            session_id = chat_message.session_id
            if session_id not in chat_sessions:
                chat_sessions[session_id] = {
                    "session_id": session_id,
                    "user_id": chat_message.user_id,
                    "history": [],
                    "created_at": datetime.now(),
                    "updated_at": datetime.now()
                }

        session = chat_sessions[session_id]

        # Add user message to history
        session["history"].append({
            "type": "user",
            "content": chat_message.message,
            "timestamp": datetime.now()
        })

        # Send prompt to Ollama
        payload = {
            "model": "qwen2.5:1.5b",
            "prompt": f"""
You are an exam helper for SAT (Summative Assessment Test).
Your task is to answer only the provided exam questions.
Keep every answer:
- Very brief (1–3 sentences or a direct point).
- Precise, not generic.
- Focus only on the key fact or definition.
Do not explain unless specifically asked.
you must not answer anything outside the exam related questions.
you are chatbot of SVCE Sri venkateswara college of engineering.
Here is the details:
SAT is Summative Assessment Test.
it is the examination conducted for the students of SVCE. and it includes all the subjects that are studied in that semester.
the question paper blueprint is PART A and PART B. and PART C which is a compulsory question.
PART A is for 2 amrks question 20*2 = 40 marks.
PART B is for 10 marks question 5*10 = 50 marks.
PART C is for 10 marks question 1*10 = 10 marks. (compulsory question)
Total marks = 100marks.
it is scored out of 100 marks.and it is conducted for 3 hours. and it is converted into 60 marks and the remaining 40 marks is from the internal assessment.
it is conducted at the end of the semester.
You are to answer only the questions related to SAT.
Here is the question:
how is the SAT scored?
it is scored out of 100 marks.and it is conducted for 3 hours. and it is converted into 60 marks and the remaining 40 marks is from the internal assessment.
Remeber:
this is not about english proficiency test.
it is about the exam conducted for the students of SVCE.

Question: {chat_message.message}
"""
        }

        try:
            ollama_response = requests.post(OLLAMA_URL, json=payload)
            if ollama_response.ok:
                lines = ollama_response.text.strip().splitlines()
                full_reply = ""

                # ✅ Correct JSON parsing and response extraction
                for line in lines:
                    try:
                        data = json.loads(line)
                        if "response" in data and not data.get("done", False):
                            full_reply += data["response"]
                    except Exception:
                        continue

                # Fallback: last valid response
                if not full_reply:
                    for line in reversed(lines):
                        try:
                            data = json.loads(line)
                            if "response" in data:
                                full_reply = data["response"]
                                break
                        except Exception:
                            continue

                model_reply = full_reply.strip()
            else:
                model_reply = f"Error: {ollama_response.status_code} {ollama_response.text}"

        except Exception as e:
            model_reply = f"Error communicating with Ollama Qwen: {str(e)}"

        # Add bot reply to history
        session["history"].append({
            "type": "bot",
            "content": model_reply,
            "timestamp": datetime.now()
        })

        # Keep only last 10 messages
        if len(session["history"]) > 10:
            session["history"] = session["history"][-10:]

        session["updated_at"] = datetime.now()
        message_id = str(uuid.uuid4())

        return BotResponse(
            response=model_reply,
            session_id=session_id,
            message_id=message_id
        )

    except Exception as e:
        logger.error(f"Error communicating with Qwen: {str(e)}")
        return BotResponse(
            response="I'm experiencing technical difficulties right now. Please try again in a moment.",
            session_id=chat_message.session_id or str(uuid.uuid4()),
            message_id=str(uuid.uuid4())
        )

@router.post("/chat/reset")
async def reset_chat(session_id: str):
    """Reset conversation history for a session"""
    try:
        if session_id in chat_sessions:
            chat_sessions[session_id]["history"] = []
            chat_sessions[session_id]["updated_at"] = datetime.now()
            return {"message": "Chat session reset successfully"}
        else:
            raise HTTPException(status_code=404, detail="Chat session not found")
    except Exception as e:
        logger.error(f"Error resetting chat session: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error resetting chat session: {str(e)}")

@router.get("/chat/history/{session_id}", response_model=ChatSession)
async def get_chat_history(session_id: str):
    """Get chat history for a session"""
    try:
        if session_id in chat_sessions:
            return chat_sessions[session_id]
        else:
            raise HTTPException(status_code=404, detail="Chat session not found")
    except Exception as e:
        logger.error(f"Error retrieving chat history: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error retrieving chat history: {str(e)}")

@router.delete("/chat/session/{session_id}")
async def delete_chat_session(session_id: str):
    """Delete a chat session"""
    try:
        if session_id in chat_sessions:
            del chat_sessions[session_id]
            return {"message": "Chat session deleted successfully"}
        else:
            raise HTTPException(status_code=404, detail="Chat session not found")
    except Exception as e:
        logger.error(f"Error deleting chat session: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error deleting chat session: {str(e)}")

@router.get("/status")
async def chatbot_status():
    """Check chatbot status"""
    return {
        "status": "available",
        "sessions_count": len(chat_sessions),
        "model_name": "qwen2.5:1.5b",
        "api_url": OLLAMA_URL
    }

@router.get("/available-models")
async def available_models():
    """List available Qwen models (Ollama)"""
    return {
        "models": [
            {
                "name": "qwen2.5:1.5b",
                "description": "Qwen2.5 1.5B model via Ollama API"
            }
        ]
    }
