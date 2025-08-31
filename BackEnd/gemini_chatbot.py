from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
import google.generativeai as genai
import os
import logging
from bson import ObjectId
import uuid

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

# Initialize Gemini AI
def init_gemini():
    """Initialize Gemini AI with API key"""
    try:
        gemini_api_key = os.getenv("GEMINI_API_KEY")
        if not gemini_api_key:
            logger.warning("GEMINI_API_KEY not found in environment variables")
            return None
        
        genai.configure(api_key=gemini_api_key)
        
        # Try different model names - gemini-pro might not be available
        try:
            # Try the newer model name first
            model = genai.GenerativeModel('gemini-1.0-pro')
            logger.info("Gemini AI initialized successfully with model: gemini-1.0-pro")
        except Exception as e:
            logger.warning(f"gemini-1.0-pro not available, trying gemini-pro: {str(e)}")
            try:
                # Fallback to the older name
                model = genai.GenerativeModel('gemini-pro')
                logger.info("Gemini AI initialized successfully with model: gemini-pro")
            except Exception as e2:
                logger.error(f"Both model names failed: {str(e2)}")
                # List available models and use the first suitable one
                try:
                    models = genai.list_models()
                    for m in models:
                        if 'generateContent' in m.supported_generation_methods:
                            model = genai.GenerativeModel(m.name)
                            logger.info(f"Gemini AI initialized with available model: {m.name}")
                            break
                    else:
                        logger.error("No suitable Gemini models found with generateContent support")
                        return None
                except Exception as e3:
                    logger.error(f"Failed to list available models: {str(e3)}")
                    return None
        
        return model
    except Exception as e:
        logger.error(f"Error initializing Gemini AI: {str(e)}")
        return None

# Initialize Gemini model
gemini_model = init_gemini()

# In-memory storage for chat sessions (for simplicity)
# In production, you might want to use Redis or persist in MongoDB
chat_sessions = {}

@router.post("/chat", response_model=BotResponse)
async def chat_with_gemini(chat_message: ChatMessage):
    """
    Chat with Gemini AI assistant
    """
    if not gemini_model:
        raise HTTPException(status_code=500, detail="Gemini AI is not configured properly")
    
    try:
        # Generate or use provided session ID
        if not chat_message.session_id:
            session_id = str(uuid.uuid4())
            # Create new session
            chat_sessions[session_id] = {
                "session_id": session_id,
                "user_id": chat_message.user_id,
                "history": [],
                "created_at": datetime.now(),
                "updated_at": datetime.now()
            }
        else:
            session_id = chat_message.session_id
            # Check if session exists
            if session_id not in chat_sessions:
                # Create new session if it doesn't exist
                chat_sessions[session_id] = {
                    "session_id": session_id,
                    "user_id": chat_message.user_id,
                    "history": [],
                    "created_at": datetime.now(),
                    "updated_at": datetime.now()
                }
        
        # Get current session
        session = chat_sessions[session_id]
        
        # Prepare chat history for Gemini
        chat_history = []
        for msg in session["history"]:
            role = "user" if msg["type"] == "user" else "model"
            chat_history.append({"role": role, "parts": [msg["content"]]})
        
        # Add current message to history
        chat_history.append({"role": "user", "parts": [chat_message.message]})
        
        # Generate response using Gemini
        response = gemini_model.generate_content(chat_history)
        
        # Update session history
        session["history"].extend([
            {"type": "user", "content": chat_message.message, "timestamp": datetime.now()},
            {"type": "bot", "content": response.text, "timestamp": datetime.now()}
        ])
        
        # Keep only last 10 messages to avoid context overload
        if len(session["history"]) > 10:
            session["history"] = session["history"][-10:]
        
        # Update session timestamp
        session["updated_at"] = datetime.now()
        
        # Generate message ID
        message_id = str(uuid.uuid4())
        
        return BotResponse(
            response=response.text, 
            session_id=session_id,
            message_id=message_id
        )
    
    except Exception as e:
        logger.error(f"Error communicating with Gemini: {str(e)}")
        # Return a friendly error instead of crashing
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
        "status": "available" if gemini_model else "unavailable",
        "sessions_count": len(chat_sessions),
        "gemini_configured": gemini_model is not None,
        "model_name": gemini_model.model_name if gemini_model else None
    }

@router.get("/available-models")
async def available_models():
    """List all available Gemini models"""
    try:
        gemini_api_key = os.getenv("GEMINI_API_KEY")
        if not gemini_api_key:
            return {"error": "GEMINI_API_KEY not found"}
        
        genai.configure(api_key=gemini_api_key)
        models = genai.list_models()
        
        return {
            "models": [
                {
                    "name": model.name,
                    "supported_methods": model.supported_generation_methods,
                    "description": getattr(model, 'description', '')
                }
                for model in models
            ]
        }
    except Exception as e:
        return {"error": str(e)}