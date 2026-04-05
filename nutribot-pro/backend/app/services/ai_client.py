"""
Ollama AI client with circuit breaker pattern.
Always returns structured data, never crashes the application.
"""
import json
import time
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional, Dict, Any, List
from dataclasses import dataclass

import ollama
from pydantic import ValidationError

from app.config import settings
from app.extensions import logger
from app.api.schemas.chat import IntentSchema, IntentDataSchema


class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing if service recovered


@dataclass
class CircuitBreaker:
    """Circuit breaker configuration."""
    failure_threshold: int = 5
    recovery_timeout: int = 30  # seconds
    half_open_max_calls: int = 3


class AIClient:
    """
    Ollama AI client with circuit breaker pattern for resilience.
    
    The circuit breaker prevents cascade failures when Ollama is unavailable:
    - CLOSED: Normal operation, requests pass through
    - OPEN: Service failing fast, requests immediately return fallback
    - HALF_OPEN: Testing recovery with limited requests
    """
    
    def __init__(self):
        self.client = ollama.Client(host=settings.ollama_host)
        self.model = settings.ollama_model
        self.timeout = settings.ollama_timeout
        self.max_retries = settings.ollama_max_retries
        
        # Circuit breaker state
        self._circuit_state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: Optional[datetime] = None
        self._circuit_breaker = CircuitBreaker()
        
        # Health tracking
        self._last_health_check: Optional[datetime] = None
        self._is_healthy = False
        
        logger.info(
            "ai_client.initialized",
            host=settings.ollama_host,
            model=self.model
        )
    
    @property
    def circuit_state(self) -> CircuitState:
        """Get current circuit state, checking for timeout if OPEN."""
        if self._circuit_state == CircuitState.OPEN:
            if self._last_failure_time:
                elapsed = (datetime.utcnow() - self._last_failure_time).total_seconds()
                if elapsed > self._circuit_breaker.recovery_timeout:
                    logger.info("circuit_breaker.half_open", elapsed_seconds=elapsed)
                    self._circuit_state = CircuitState.HALF_OPEN
                    self._failure_count = 0
                    self._success_count = 0
        return self._circuit_state
    
    def _record_success(self) -> None:
        """Record successful request."""
        self._failure_count = 0
        if self._circuit_state == CircuitState.HALF_OPEN:
            self._success_count += 1
            if self._success_count >= self._circuit_breaker.half_open_max_calls:
                logger.info("circuit_breaker.closed")
                self._circuit_state = CircuitState.CLOSED
                self._success_count = 0
    
    def _record_failure(self) -> None:
        """Record failed request."""
        self._failure_count += 1
        self._last_failure_time = datetime.utcnow()
        
        if self._circuit_state == CircuitState.HALF_OPEN:
            logger.warning("circuit_breaker.open_from_half_open")
            self._circuit_state = CircuitState.OPEN
        elif self._failure_count >= self._circuit_breaker.failure_threshold:
            if self._circuit_state == CircuitState.CLOSED:
                logger.warning(
                    "circuit_breaker.open",
                    failure_count=self._failure_count,
                    threshold=self._circuit_breaker.failure_threshold
                )
                self._circuit_state = CircuitState.OPEN
    
    def health_check(self) -> Dict[str, Any]:
        """Check Ollama service health."""
        try:
            start_time = time.time()
            self.client.list()
            latency_ms = (time.time() - start_time) * 1000
            
            self._is_healthy = True
            self._last_health_check = datetime.utcnow()
            
            return {
                "status": "healthy",
                "model": self.model,
                "available": True,
                "latency_ms": round(latency_ms, 2),
                "circuit_state": self.circuit_state.value
            }
        except Exception as e:
            self._is_healthy = False
            logger.error("health_check.failed", error=str(e))
            return {
                "status": "unhealthy",
                "model": self.model,
                "available": False,
                "error": str(e),
                "circuit_state": self.circuit_state.value
            }
    
    def _build_system_prompt(self) -> str:
        """Build system prompt for intent classification."""
        return """You are NutriBot, an AI nutrition assistant. Your task is to parse user messages and extract structured data.

Respond ONLY with valid JSON in this exact format:
{
    "intent": "log_food|log_water|log_exercise|query_stats|general|unknown",
    "confidence": 0.0-1.0,
    "data": {
        "food_name": "string or null",
        "calories": number or null,
        "protein_g": number or null,
        "carbs_g": number or null,
        "fat_g": number or null,
        "amount_ml": number or null,
        "duration_minutes": number or null,
        "exercise_type": "cardio|strength|flexibility|sport or null",
        "meal_type": "breakfast|lunch|dinner|snack or null"
    },
    "reply": "friendly response message",
    "requires_confirmation": true/false
}

Intents:
- log_food: User ate something ("I had 2 eggs and toast")
- log_water: User drank water ("I drank 500ml water")
- log_exercise: User exercised ("I ran 5k for 30 minutes")
- query_stats: User asks about their data ("How many calories today?")
- general: General nutrition question
- unknown: Cannot understand

Always estimate calories and macros when possible. Be friendly and encouraging."""

    def _build_context_prompt(self, context: List[Dict[str, str]]) -> str:
        """Build context from previous messages."""
        if not context:
            return ""
        
        context_str = "\nRecent conversation:\n"
        for msg in context[-5:]:  # Last 5 messages
            role = msg.get("role", "user")
            content = msg.get("content", "")
            context_str += f"{role}: {content}\n"
        return context_str

    def parse_intent(self, message: str, context: Optional[List[Dict[str, str]]] = None) -> IntentSchema:
        """
        Parse user message and extract intent with structured data.
        
        Uses circuit breaker pattern - if Ollama is failing, falls back to
        offline parsing to ensure the app never crashes.
        """
        # Check circuit state
        current_state = self.circuit_state
        if current_state == CircuitState.OPEN:
            logger.warning("circuit_breaker.open_using_fallback", message_preview=message[:50])
            return self._offline_parse(message)
        
        # Build prompt
        system_prompt = self._build_system_prompt()
        context_prompt = self._build_context_prompt(context or [])
        
        messages = [
            {"role": "system", "content": system_prompt},
        ]
        
        if context_prompt:
            messages.append({"role": "system", "content": context_prompt})
        
        messages.append({"role": "user", "content": message})
        
        # Try Ollama with retries
        for attempt in range(self.max_retries):
            try:
                start_time = time.time()
                
                response = self.client.chat(
                    model=self.model,
                    messages=messages,
                    format="json",
                    options={
                        "temperature": 0.2,
                        "num_predict": 500,
                    }
                )
                
                latency_ms = (time.time() - start_time) * 1000
                
                # Parse response
                content = response['message']['content']
                parsed = json.loads(content)
                
                # Validate with Pydantic
                intent = IntentSchema.model_validate(parsed)
                
                # Record success
                self._record_success()
                
                logger.info(
                    "intent.parsed",
                    intent=intent.intent,
                    confidence=intent.confidence,
                    latency_ms=round(latency_ms, 2)
                )
                
                return intent
                
            except json.JSONDecodeError as e:
                logger.error("intent.parse_json_failed", error=str(e), content_preview=content[:200])
                if attempt == self.max_retries - 1:
                    self._record_failure()
                    return self._offline_parse(message)
                time.sleep(0.5 * (attempt + 1))  # Exponential backoff
                
            except ValidationError as e:
                logger.error("intent.validation_failed", error=str(e))
                if attempt == self.max_retries - 1:
                    self._record_failure()
                    return self._offline_parse(message)
                time.sleep(0.5 * (attempt + 1))
                
            except Exception as e:
                logger.error("intent.ollama_failed", attempt=attempt + 1, error=str(e))
                if attempt == self.max_retries - 1:
                    self._record_failure()
                    return self._offline_parse(message)
                time.sleep(0.5 * (attempt + 1))
        
        # Fallback if all retries exhausted
        return self._offline_parse(message)

    def _offline_parse(self, message: str) -> IntentSchema:
        """
        Offline parsing when Ollama is unavailable.
        Uses simple keyword matching for basic functionality.
        """
        message_lower = message.lower()
        
        # Water detection
        water_keywords = ["water", "ml", "liter", "glass", "drank", "hydrated"]
        if any(kw in message_lower for kw in water_keywords):
            # Extract amount
            import re
            amount = 250  # default
            match = re.search(r'(\d+)\s*(ml|milliliters?|liter|l|glass|glasses|cup|cups)', message_lower)
            if match:
                num = int(match.group(1))
                unit = match.group(2)
                if unit in ['liter', 'l', 'liters']:
                    amount = num * 1000
                elif unit in ['glass', 'glasses', 'cup', 'cups']:
                    amount = num * 250
                else:
                    amount = num
            
            return IntentSchema(
                intent="log_water",
                confidence=0.7,
                data=IntentDataSchema(amount_ml=amount),
                reply=f"I'll log {amount}ml of water for you.",
                requires_confirmation=False
            )
        
        # Exercise detection
        exercise_keywords = ["ran", "run", "jogged", "walked", "swam", "swim", "cycled", "bike", 
                            "workout", "exercise", "gym", "lifted", "yoga", "pilates"]
        if any(kw in message_lower for kw in exercise_keywords):
            import re
            # Extract duration
            duration = None
            match = re.search(r'(\d+)\s*(min|minute|minutes|hour|hours|hr|hrs)', message_lower)
            if match:
                num = int(match.group(1))
                unit = match.group(2)
                if unit in ['hour', 'hours', 'hr', 'hrs']:
                    duration = num * 60
                else:
                    duration = num
            
            # Estimate calories
            calories = 200  # default
            if duration:
                calories = duration * 8  # rough estimate
            
            return IntentSchema(
                intent="log_exercise",
                confidence=0.7,
                data=IntentDataSchema(
                    duration_minutes=duration,
                    calories=calories
                ),
                reply=f"I'll log your exercise. Great job staying active!",
                requires_confirmation=True
            )
        
        # Food detection (default)
        return IntentSchema(
            intent="log_food",
            confidence=0.5,
            data=IntentDataSchema(food_name=message),
            reply="I'll log that for you. Could you provide more details about the portion size?",
            requires_confirmation=True
        )

    def generate_response(self, prompt: str, context: Optional[List[Dict[str, str]]] = None) -> str:
        """Generate a general AI response (for non-intent parsing)."""
        current_state = self.circuit_state
        if current_state == CircuitState.OPEN:
            return "I'm having trouble connecting to my AI service right now. Please try again in a moment."
        
        messages = [{"role": "system", "content": "You are NutriBot, a helpful nutrition assistant."}]
        
        if context:
            messages.extend(context[-10:])  # Last 10 messages
        
        messages.append({"role": "user", "content": prompt})
        
        try:
            response = self.client.chat(
                model=self.model,
                messages=messages,
                options={"temperature": 0.7}
            )
            self._record_success()
            return response['message']['content']
        except Exception as e:
            logger.error("generate_response.failed", error=str(e))
            self._record_failure()
            return "I'm sorry, I'm having trouble processing your request right now. Please try again."


# Singleton instance
ai_client = AIClient()
