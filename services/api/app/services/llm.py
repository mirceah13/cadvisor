"""
LLM Service
The model behind the compliance checks: a hosted OpenAI or Claude model, or a local one via Ollama
"""

from app.core.i18n import tr
import logging
import asyncio
import time
import httpx
from typing import List, Dict, Any, Optional
from app.core.config import settings
from app.grounding.model_plan import Choice, choice_for, parse_plan, usage_of

logger = logging.getLogger(__name__)


class LLMService:
    """
    The model behind the compliance checks.

    Three providers, chosen by LLM_PROVIDER: a hosted OpenAI model (default), a
    hosted Claude model, or a local model served by Ollama. `generate` and `chat`
    are local-only helpers.
    """

    def __init__(self, plan: Any = None):
        """
        plan: job -> model changes, in place of MODEL_PLAN. The evaluation
        runner passes one to try a model without touching the configuration.
        """
        self.provider = (settings.LLM_PROVIDER or "openai").strip().lower()
        self.base_url = settings.OLLAMA_BASE_URL
        self.timeout = 300.0  # 5 minutes for complex queries
        self.defaults = {
            "openai": Choice("openai", settings.OPENAI_MODEL, settings.OPENAI_EFFORT),
            "anthropic": Choice("anthropic", settings.ANTHROPIC_MODEL, settings.ANTHROPIC_EFFORT),
            # must be pulled in Ollama (make ollama-pull)
            "ollama": Choice("ollama", settings.DEFAULT_LLM_MODEL),
        }
        if self.provider not in self.defaults:
            raise ValueError(f"LLM_PROVIDER must be openai, anthropic or ollama, not {self.provider!r}")
        self.plan = parse_plan(settings.MODEL_PLAN if plan is None else plan)

        # The model every job runs on unless the plan says otherwise
        default = self.choice()
        self.hosted = default.hosted
        self.model = default.model
        limits = self.limits(default)
        self.fact_limit = limits["fact_limit"]
        self.excerpt_limit = limits["excerpt_limit"]
        self.context_window = limits["context_window"]
        self.answer_tokens = limits["answer_tokens"]

    def choice(self, job: Optional[str] = None) -> Choice:
        """The model a job runs on."""
        return choice_for(job, self.defaults, self.provider, self.plan)

    def limits(self, choice: Choice) -> Dict[str, int]:
        """How much a check may hand the model, and how long its answer may be."""
        if choice.hosted:
            # A hosted model reads far more at once, so a check can be given
            # most of what was read from the drawings and a wider set of excerpts.
            return {"fact_limit": 150, "excerpt_limit": 20, "context_window": 200_000, "answer_tokens": 16_000}
        return {"fact_limit": 60, "excerpt_limit": 4, "context_window": settings.LLM_CONTEXT_WINDOW,
                "answer_tokens": 1000}  # room kept for the findings JSON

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
        choice: Optional[Choice] = None,
    ) -> Dict[str, Any]:
        """
        Ask the model for JSON in a fixed shape.

        Returns {"text": <raw JSON text>, "model": ..., "cut_off": bool, "usage": {...}}
        or {"error": <why there is no answer>}. The error is kept so a check that
        did not run can say so, instead of looking like a check that found nothing.
        """
        choice = choice or self.choice()
        started = time.monotonic()
        if choice.provider == "openai":
            result = await self._openai_json(prompt, schema, system_prompt, choice=choice)
        elif choice.provider == "anthropic":
            result = await self._anthropic_json(prompt, schema, system_prompt, choice=choice)
        else:
            result = await self._ollama_json(prompt, schema, system_prompt, model=choice.model,
                                             max_tokens=self.limits(choice)["answer_tokens"])
        if not result.get("error"):
            tokens = result.pop("tokens", None) or (None, None)
            result["usage"] = usage_of(result.get("model") or choice.model, tokens[0], tokens[1],
                                       seconds=time.monotonic() - started)
        return result

    async def _openai_json(
        self,
        prompt: str,
        schema: Dict[str, Any],
        system_prompt: Optional[str],
        client: Any = None,
        choice: Optional[Choice] = None,
    ) -> Dict[str, Any]:
        """Hosted OpenAI model, with the answer constrained to the schema."""
        choice = choice or self.defaults["openai"]
        try:
            import openai
        except ImportError:
            return {"error": tr("The hosted model is not installed on this server (pip install openai)")}

        missing = tr("No credentials for the hosted model. Set OPENAI_API_KEY for the API and worker.")
        try:
            # Credentials come from the environment (OPENAI_API_KEY); never from code.
            client = client or openai.AsyncOpenAI(timeout=self.timeout)
            request = dict(
                model=choice.model,
                input=prompt,
                max_output_tokens=self.limits(choice)["answer_tokens"],
                reasoning={"effort": choice.effort or settings.OPENAI_EFFORT},
                text={"format": {"type": "json_schema", "name": "compliance_findings",
                                 "schema": schema, "strict": True}},
            )
            if system_prompt:
                request["instructions"] = system_prompt
            response = await client.responses.create(**request)
        except openai.AuthenticationError:
            return {"error": tr("The hosted model rejected the credentials. Set OPENAI_API_KEY for the API and worker.")}
        except openai.PermissionDeniedError:
            return {"error": tr("This OpenAI account is not allowed to use the configured model")}
        except openai.RateLimitError as e:
            if "quota" in str(e).lower():
                return {"error": tr("The OpenAI account has no credit left. Add credit under Billing on the OpenAI platform.")}
            return {"error": tr("The hosted model is rate limited right now. Run the analysis again in a minute.")}
        except openai.APITimeoutError:
            return {"error": tr("The hosted model did not answer within {seconds} seconds", seconds=int(self.timeout))}
        except openai.APIConnectionError:
            return {"error": tr("The hosted model could not be reached from this server")}
        except openai.APIStatusError as e:
            logger.error(f"Hosted model error {e.status_code}: {e.message}")
            return {"error": tr("The hosted model returned an error ({code})", code=e.status_code)}
        except Exception as e:
            # A missing key surfaces here, as the client refuses to start without one
            logger.error(f"Hosted model call failed: {e}")
            return {"error": missing if "api_key" in str(e) else tr("The hosted model call failed")}

        usage = getattr(response, "usage", None)
        reason = getattr(getattr(response, "incomplete_details", None), "reason", None)
        logger.info(
            f"Hosted answer from {response.model}: status={response.status}, "
            f"in={getattr(usage, 'input_tokens', None)}, out={getattr(usage, 'output_tokens', None)}"
        )
        for item in getattr(response, "output", None) or []:
            for part in getattr(item, "content", None) or []:
                if getattr(part, "type", None) == "refusal":
                    return {"error": tr("The hosted model declined to answer this check")}
        if reason == "content_filter":
            return {"error": tr("The hosted model declined to answer this check")}

        text = response.output_text or ""
        if not text:
            return {"error": tr("The hosted model returned no answer")}
        return {"text": text, "model": response.model, "cut_off": reason == "max_output_tokens",
                "tokens": (getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None))}

    async def _anthropic_json(
        self,
        prompt: str,
        schema: Dict[str, Any],
        system_prompt: Optional[str],
        client: Any = None,
        choice: Optional[Choice] = None,
    ) -> Dict[str, Any]:
        """Hosted Claude model, with the answer constrained to the schema."""
        choice = choice or self.defaults["anthropic"]
        try:
            import anthropic
        except ImportError:
            return {"error": tr("The hosted model is not installed on this server (pip install anthropic)")}

        try:
            # Credentials come from the environment (ANTHROPIC_API_KEY); never from code.
            client = client or anthropic.AsyncAnthropic(timeout=self.timeout)
            response = await client.beta.messages.create(
                model=choice.model,
                max_tokens=self.limits(choice)["answer_tokens"],
                system=system_prompt or anthropic.NOT_GIVEN,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": choice.effort or settings.ANTHROPIC_EFFORT,
                    "format": {"type": "json_schema", "schema": schema},
                },
                # If the model declines a request, the API reruns it on the fallback
                # Anthropic recommends, inside the same call.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.AuthenticationError:
            return {"error": tr("The hosted model rejected the credentials. Set ANTHROPIC_API_KEY for the API and worker.")}
        except anthropic.PermissionDeniedError:
            return {"error": tr("This Anthropic account is not allowed to use the configured model")}
        except anthropic.RateLimitError:
            return {"error": tr("The hosted model is rate limited right now. Run the analysis again in a minute.")}
        except anthropic.APITimeoutError:
            return {"error": tr("The hosted model did not answer within {seconds} seconds", seconds=int(self.timeout))}
        except anthropic.APIConnectionError:
            return {"error": tr("The hosted model could not be reached from this server")}
        except anthropic.APIStatusError as e:
            logger.error(f"Hosted model error {e.status_code}: {e.message}")
            return {"error": tr("The hosted model returned an error ({code})", code=e.status_code)}
        except Exception as e:
            # A missing key surfaces here, as the client refuses to build a request without one
            logger.error(f"Hosted model call failed: {e}")
            if "api_key" in str(e) or "auth" in str(e).lower():
                return {"error": tr("No credentials for the hosted model. Set ANTHROPIC_API_KEY for the API and worker.")}
            return {"error": tr("The hosted model call failed")}

        usage = getattr(response, "usage", None)
        logger.info(
            f"Hosted answer from {response.model}: stop={response.stop_reason}, "
            f"in={getattr(usage, 'input_tokens', None)}, out={getattr(usage, 'output_tokens', None)}"
        )
        if response.stop_reason == "refusal":
            return {"error": tr("The hosted model declined to answer this check")}
        if response.stop_reason == "schema_enforcement_failed":
            return {"error": tr("The hosted model's answer did not fit the expected format. Run the analysis again.")}

        text = next((b.text for b in reversed(response.content) if b.type == "text"), "")
        if not text:
            return {"error": tr("The hosted model returned no answer")}
        return {"text": text, "model": response.model, "cut_off": response.stop_reason == "max_tokens",
                "tokens": (getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None))}

    async def _ollama_json(
        self,
        prompt: str,
        schema: Dict[str, Any],
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        max_tokens: int = 1000,
    ) -> Dict[str, Any]:
        """Local model: the schema is enforced by the model server's grammar."""
        model = model or self.model
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "format": schema,
            "options": {
                "temperature": 0,
                "num_predict": max_tokens,
                "num_ctx": self.context_window,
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
            return {"error": tr("The model did not answer within {seconds} seconds", seconds=int(self.timeout))}
        except httpx.HTTPError as e:
            logger.error(f"HTTP error during JSON generation: {e}")
            return {"error": tr("The model service failed to answer (it may be short of memory)")}
        except Exception as e:
            logger.error(f"Unexpected error during JSON generation: {e}", exc_info=True)
            return {"error": tr("The model service returned an unreadable answer")}

        text = data.get("response", "")
        logger.info(
            f"Generated {len(text)} chars of JSON from {model} "
            f"(prompt {data.get('prompt_eval_count')} tokens, answer {data.get('eval_count')} tokens)"
        )
        return {"text": text, "model": model, "cut_off": data.get("done_reason") == "length",
                "tokens": (data.get("prompt_eval_count"), data.get("eval_count"))}

    async def analyze_compliance(
        self,
        check_type: str,
        submission_profile: Dict[str, Any],
        regulations: List[Dict[str, Any]],
        facts: List[Dict[str, Any]],
        already_reported: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Compare facts read from the drawings with regulation excerpts.

        Returns the model's findings unvalidated; the caller checks every
        citation before anything is stored. See app.grounding.findings.

        `regulations` and `facts` must already fit the context window
        (app.grounding.findings.fit_to_budget).
        """
        from app.grounding.findings import build_prompt, parse_response, schema_for, system_prompt

        choice = self.choice(check_type)
        result = await self.generate_json(
            prompt=build_prompt(check_type, submission_profile, regulations, facts, already_reported),
            # A hosted model takes plain JSON Schema only; the local grammar also takes length caps
            schema=schema_for(regulations, facts, strict=choice.hosted),
            system_prompt=system_prompt(),
            choice=choice,
        )
        chosen = {"provider": choice.provider, "effort": choice.effort if choice.hosted else None}
        if result.get("error"):
            return {"success": False, "error": result["error"], "model": choice.model, **chosen}

        parsed = parse_response(result["text"])
        if parsed is None:
            return {"success": False, "error": tr("The model's answer was not in the expected format"),
                    "model": result.get("model"), "usage": result.get("usage"), **chosen}

        return {
            "success": True,
            "model": result.get("model"),
            **chosen,
            "usage": result.get("usage"),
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
