"""
LLM Service
Handles LLM interactions via Ollama
"""

import logging
import asyncio
import httpx
from typing import List, Dict, Any, Optional
from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMService:
    """Service for interacting with Ollama LLM"""
    
    def __init__(self):
        self.base_url = settings.OLLAMA_BASE_URL
        self.model = settings.DEFAULT_LLM_MODEL  # must be pulled in Ollama (make ollama-pull)
        self.timeout = 300.0  # 5 minutes for complex queries
        self.answer_tokens = 1000  # room kept for the findings JSON
    
    async def generate(
        self,
        prompt: str,
        model: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 2000,
        system_prompt: Optional[str] = None
    ) -> Optional[str]:
        """
        Generate text completion from LLM
        
        Args:
            prompt: User prompt
            model: Model name (default: llama3.2)
            temperature: Sampling temperature (0.0-1.0)
            max_tokens: Maximum tokens to generate
            system_prompt: System instructions
            
        Returns:
            Generated text or None on error
        """
        model = model or self.model
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                payload = {
                    "model": model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": temperature,
                        "num_predict": max_tokens
                    }
                }
                
                if system_prompt:
                    payload["system"] = system_prompt
                
                response = await client.post(
                    f"{self.base_url}/api/generate",
                    json=payload
                )
                response.raise_for_status()
                
                data = response.json()
                generated_text = data.get("response", "")
                
                logger.info(f"Generated {len(generated_text)} chars from {model}")
                return generated_text
                
        except httpx.TimeoutException:
            logger.error(f"Timeout generating completion (model={model})")
            return None
        except httpx.HTTPError as e:
            logger.error(f"HTTP error during generation: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error during generation: {e}", exc_info=True)
            return None
    
    async def generate_with_context(
        self,
        query: str,
        context_chunks: List[Dict[str, Any]],
        system_prompt: str,
        temperature: float = 0.1,
        image_context: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[str]:
        """
        Generate completion with RAG context (text chunks + optional image evidence).
        """
        # Build text context
        context_parts = []
        for i, chunk in enumerate(context_chunks, 1):
            source = chunk.get("source", {})
            content = chunk.get("content", "")
            context_parts.append(
                f"[Regulation {i} — {source.get('title', 'Unknown')}]\n{content}\n"
            )

        context_str = "\n".join(context_parts)

        # Build image context section (OCR text from relevant diagrams)
        image_section = ""
        if image_context:
            img_parts = []
            for j, img in enumerate(image_context, 1):
                ocr = (img.get("ocr_text") or "").strip()
                source_title = img.get("source", {}).get("title", "Unknown")
                similarity = img.get("similarity", 0)
                if ocr:
                    img_parts.append(
                        f"[Figure {j} from '{source_title}' (relevance {similarity:.0%})]\n"
                        f"Text extracted from diagram: {ocr}"
                    )
                else:
                    img_parts.append(
                        f"[Figure {j} from '{source_title}' (relevance {similarity:.0%})]\n"
                        f"(Diagram present but no readable text extracted)"
                    )
            if img_parts:
                image_section = (
                    "\n\nRelevant technical diagrams and figures from the regulations:\n\n"
                    + "\n\n".join(img_parts)
                )

        # Build prompt with context
        prompt = f"""Regulatory text context:

{context_str}{image_section}

Query: {query}

Based on the regulatory text and diagram evidence above, provide a detailed compliance analysis. Reference specific regulation sections and figures where applicable."""

        return await self.generate(
            prompt=prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=2000,
        )
    
    async def generate_json(
        self,
        prompt: str,
        schema: Dict[str, Any],
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        max_tokens: int = 1000,
    ) -> Dict[str, Any]:
        """
        Ask the model for JSON in a fixed shape.

        Returns {"text": <raw JSON text>} or {"error": <why there is no answer>}.
        The error is kept so a check that did not run can say so, instead of
        looking like a check that found nothing.
        """
        model = model or self.model
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "format": schema,
            "options": {
                "temperature": 0,
                "num_predict": max_tokens,
                "num_ctx": settings.LLM_CONTEXT_WINDOW,
            },
        }
        if system_prompt:
            payload["system"] = system_prompt

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(f"{self.base_url}/api/generate", json=payload)
                if response.status_code >= 500:
                    # The model server restarts its worker when it runs short of memory;
                    # one more try after it has reloaded usually goes through.
                    logger.warning(f"Model server answered {response.status_code}; retrying once")
                    await asyncio.sleep(3)
                    response = await client.post(f"{self.base_url}/api/generate", json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException:
            logger.error(f"Timeout generating JSON (model={model})")
            return {"error": f"The model did not answer within {int(self.timeout)} seconds"}
        except httpx.HTTPError as e:
            logger.error(f"HTTP error during JSON generation: {e}")
            return {"error": "The model service failed to answer (it may be short of memory)"}
        except Exception as e:
            logger.error(f"Unexpected error during JSON generation: {e}", exc_info=True)
            return {"error": "The model service returned an unreadable answer"}

        text = data.get("response", "")
        logger.info(
            f"Generated {len(text)} chars of JSON from {model} "
            f"(prompt {data.get('prompt_eval_count')} tokens, answer {data.get('eval_count')} tokens)"
        )
        return {"text": text, "model": model, "cut_off": data.get("done_reason") == "length"}

    async def analyze_compliance(
        self,
        check_type: str,
        submission_profile: Dict[str, Any],
        regulations: List[Dict[str, Any]],
        facts: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Compare facts read from the drawings with regulation excerpts.

        Returns the model's findings unvalidated; the caller checks every
        citation before anything is stored. See app.grounding.findings.

        `regulations` and `facts` must already fit the context window
        (app.grounding.findings.fit_to_budget).
        """
        from app.grounding.findings import SYSTEM_PROMPT, build_prompt, parse_response, schema_for

        result = await self.generate_json(
            prompt=build_prompt(check_type, submission_profile, regulations, facts),
            schema=schema_for(regulations, facts),
            system_prompt=SYSTEM_PROMPT,
            max_tokens=self.answer_tokens,
        )
        if result.get("error"):
            return {"success": False, "error": result["error"]}

        parsed = parse_response(result["text"])
        if parsed is None:
            return {"success": False, "error": "The model's answer was not in the expected format"}

        return {
            "success": True,
            "model": result.get("model"),
            "findings": parsed["findings"],
            "not_assessed": parsed["not_assessed"],
            "truncated": bool(parsed.get("truncated") or result.get("cut_off")),
        }

    async def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.7
    ) -> Optional[str]:
        """
        Chat completion with message history
        
        Args:
            messages: List of {"role": "user/assistant", "content": "..."}
            model: Model name
            temperature: Sampling temperature
            
        Returns:
            Assistant response
        """
        model = model or self.model
        
        # Build prompt from messages
        prompt_parts = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            
            if role == "user":
                prompt_parts.append(f"User: {content}")
            elif role == "assistant":
                prompt_parts.append(f"Assistant: {content}")
            elif role == "system":
                # System messages become part of prompt
                prompt_parts.append(content)
        
        prompt = "\n\n".join(prompt_parts) + "\n\nAssistant:"
        
        return await self.generate(
            prompt=prompt,
            model=model,
            temperature=temperature
        )
