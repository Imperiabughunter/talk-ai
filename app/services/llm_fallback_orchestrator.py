"""
LLM Fallback Orchestrator
Provides orchestration between primary LLM provider and fallbacks (OpenRouter, Ollama, LiteLLM)
"""
from typing import Optional
from loguru import logger
from app.config import config
from openai import AzureOpenAI, OpenAI
from openai.types.chat import ChatCompletion
import json
import re
import requests


def _normalize_text_response(content, llm_provider: str) -> str:
    """Normalize LLM response text (copy of function from llm.py)"""
    _THINK_BLOCK_RE = re.compile(r"<think\b[^>]*>.*?</think>", re.IGNORECASE | re.DOTALL)
    _UNCLOSED_THINK_BLOCK_RE = re.compile(r"<think\b[^>]*>.*$", re.IGNORECASE | re.DOTALL)
    
    if content is None:
        raise ValueError(f"[{llm_provider}] returned empty text content")
    if not isinstance(content, str):
        raise TypeError(
            f"[{llm_provider}] returned non-text content: {type(content).__name__}"
        )
    content = _THINK_BLOCK_RE.sub("", content)
    content = _UNCLOSED_THINK_BLOCK_RE.sub("", content).strip()
    if not content:
        raise ValueError(f"[{llm_provider}] returned empty text content")
    return content.replace("\n", "")


def _extract_chat_completion_text(response, llm_provider: str) -> str:
    """Extract text from ChatCompletion (copy of function from llm.py)"""
    choices = getattr(response, "choices", None)
    if not choices:
        raise ValueError(f"[{llm_provider}] returned empty choices")
    first_choice = choices[0]
    message = getattr(first_choice, "message", None)
    if message is None:
        raise ValueError(f"[{llm_provider}] returned empty message")
    content = getattr(message, "content", None)
    return _normalize_text_response(content, llm_provider)


def _call_provider(provider: str, prompt: str) -> str:
    """Call a specific LLM provider (copy of logic from llm.py)"""
    api_version = ""
    api_key = None
    model_name = None
    base_url = None
    account_id = None
    secret_key = None

    if provider == "moonshot":
        api_key = config.app.get("moonshot_api_key")
        model_name = config.app.get("moonshot_model_name")
        base_url = "https://api.moonshot.cn/v1"
    elif provider == "ollama":
        api_key = "ollama"
        model_name = config.app.get("ollama_model_name")
        base_url = config.app.get("ollama_base_url", "")
        if not base_url:
            from app.config import config as full_config
            base_url = full_config.get_default_ollama_base_url()
    elif provider == "openai":
        api_key = config.app.get("openai_api_key")
        model_name = config.app.get("openai_model_name")
        base_url = config.app.get("openai_base_url", "")
        if not base_url:
            base_url = "https://api.openai.com/v1"
    elif provider == "openrouter":
        api_key = config.openrouter.get("api_key", "")
        model_name = config.openrouter.get("model_name", "meta-llama/llama-3.1-8b-instruct:free")
        base_url = config.openrouter.get("base_url", "https://openrouter.ai/api/v1")
    elif provider == "aihubmix":
        api_key = config.app.get("aihubmix_api_key")
        model_name = config.app.get("aihubmix_model_name")
        base_url = config.app.get("aihubmix_base_url", "")
        if not base_url:
            base_url = "https://aihubmix.com/v1"
        if not model_name:
            model_name = "gpt-5.4-mini"
    elif provider == "aimlapi":
        api_key = config.app.get("aimlapi_api_key")
        model_name = config.app.get("aimlapi_model_name")
        base_url = config.app.get("aimlapi_base_url", "")
        if not base_url:
            base_url = "https://api.aimlapi.com/v1"
        if not model_name:
            model_name = "openai/gpt-4o-mini"
    elif provider == "oneapi":
        api_key = config.app.get("oneapi_api_key")
        model_name = config.app.get("oneapi_model_name")
        base_url = config.app.get("oneapi_base_url", "")
    elif provider == "azure":
        api_key = config.app.get("azure_api_key")
        model_name = config.app.get("azure_model_name")
        base_url = config.app.get("azure_base_url", "")
        api_version = config.app.get("azure_api_version", "2024-02-15-preview")
    elif provider == "gemini":
        api_key = config.app.get("gemini_api_key")
        model_name = config.app.get("gemini_model_name")
        base_url = config.app.get("gemini_base_url", "")
        _DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
        if not model_name:
            model_name = _DEFAULT_GEMINI_MODEL
        elif model_name in {"gemini-pro", "gemini-1.0-pro"}:
            logger.warning(
                f"gemini model '{model_name}' is deprecated, fallback to '{_DEFAULT_GEMINI_MODEL}'"
            )
            model_name = _DEFAULT_GEMINI_MODEL
    elif provider == "grok":
        api_key = config.app.get("grok_api_key")
        model_name = config.app.get("grok_model_name")
        base_url = config.app.get("grok_base_url", "")
        if not base_url:
            base_url = "https://api.x.ai/v1"
    elif provider == "groq":
        api_key = config.app.get("groq_api_key")
        model_name = config.app.get("groq_model_name")
        if not model_name:
            model_name = "llama-3.3-70b-versatile"
        base_url = config.app.get("groq_base_url", "")
        if not base_url:
            base_url = "https://api.groq.com/openai/v1"
    elif provider == "qwen":
        import dashscope
        from dashscope.api_entities.dashscope_response import GenerationResponse
        api_key = config.app.get("qwen_api_key")
        model_name = config.app.get("qwen_model_name")
        dashscope.api_key = api_key
        response = dashscope.Generation.call(
            model=model_name, messages=[{"role": "user", "content": prompt}]
        )
        if response and isinstance(response, GenerationResponse):
            if response.status_code == 200:
                output = getattr(response, "output", None)
                if output:
                    choices = getattr(output, "choices", None)
                    if choices:
                        first_choice = choices[0]
                        message = getattr(first_choice, "message", None)
                        if message:
                            content = getattr(message, "content", None)
                            if content:
                                return _normalize_text_response(content, provider)
                text = getattr(output, "text", None) if output else None
                if text:
                    return _normalize_text_response(text, provider)
        raise Exception(f"[{provider}] returned an invalid response")
    elif provider == "cloudflare":
        api_key = config.app.get("cloudflare_api_key")
        model_name = config.app.get("cloudflare_model_name")
        account_id = config.app.get("cloudflare_account_id")
        response = requests.post(
            f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model_name}",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "messages": [
                    {"role": "system", "content": "You are a friendly assistant"},
                    {"role": "user", "content": prompt},
                ]
            },
        )
        result = response.json()
        logger.info(result)
        return _normalize_text_response(result["result"]["response"], provider)
    elif provider == "minimax":
        api_key = config.app.get("minimax_api_key")
        model_name = config.app.get("minimax_model_name")
        base_url = config.app.get("minimax_base_url", "")
        if not base_url:
            base_url = "https://api.minimax.io/v1"
    elif provider == "evolink":
        api_key = config.app.get("evolink_api_key")
        model_name = config.app.get("evolink_model_name")
        base_url = config.app.get("evolink_base_url", "")
        if not base_url:
            base_url = "https://direct.evolink.ai/v1"
        if not model_name:
            model_name = "gpt-5.5"
    elif provider == "mimo":
        api_key = config.app.get("mimo_api_key")
        model_name = config.app.get("mimo_model_name")
        base_url = config.app.get("mimo_base_url", "")
        if not base_url:
            base_url = "https://api.xiaomimimo.com/v1"
        if not model_name:
            model_name = "mimo-v2.5-pro"
    elif provider == "volcengine":
        api_key = config.app.get("volcengine_api_key")
        model_name = config.app.get("volcengine_model_name")
        base_url = config.app.get("volcengine_base_url", "")
        if not base_url:
            base_url = "https://ark.cn-beijing.volces.com/api/v3"
        if not model_name:
            model_name = "doubao-seed-2-1-turbo-260628"
    elif provider == "deepseek":
        api_key = config.app.get("deepseek_api_key")
        model_name = config.app.get("deepseek_model_name")
        base_url = config.app.get("deepseek_base_url", "")
        if not base_url:
            base_url = "https://api.deepseek.com"
    elif provider == "modelscope":
        content = ""
        api_key = config.app.get("modelscope_api_key")
        model_name = config.app.get("modelscope_model_name")
        base_url = config.app.get("modelscope_base_url", "")
        if not base_url:
            base_url = "https://api-inference.modelscope.cn/v1/"
        client = OpenAI(api_key=api_key, base_url=base_url)
        response = client.chat.completions.create(
            model=model_name,
            messages=[{"role": "user", "content": prompt}],
            extra_body={"enable_thinking": False},
            stream=True
        )
        if response:
            for chunk in response:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta and delta.content:
                    content += delta.content
            if not content.strip():
                raise ValueError("Empty content in stream response")
            return _normalize_text_response(content, provider)
        raise Exception(f"[{provider}] returned an empty response")
    elif provider == "ernie":
        api_key = config.app.get("ernie_api_key")
        secret_key = config.app.get("ernie_secret_key")
        base_url = config.app.get("ernie_base_url", "")
        if not secret_key:
            raise ValueError(f"{provider}: secret_key is not set")
        response = requests.post(
            "https://aip.baidubce.com/oauth/2.0/token",
            params={"grant_type": "client_credentials", "client_id": api_key, "client_secret": secret_key}
        )
        access_token = response.json().get("access_token")
        url = f"{base_url}?access_token={access_token}"
        payload = json.dumps({
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.5, "top_p": 0.8, "penalty_score": 1,
            "disable_search": False, "enable_citation": False, "response_format": "text"
        })
        headers = {"Content-Type": "application/json"}
        response = requests.request("POST", url, headers=headers, data=payload).json()
        return _normalize_text_response(response.get("result"), provider)
    elif provider == "pollinations":
        base_url = config.app.get("pollinations_base_url", "")
        if not base_url:
            base_url = "https://text.pollinations.ai/openai"
        model_name = config.app.get("pollinations_model_name", "openai-fast")
        payload = {
            "model": model_name, "messages": [{"role": "user", "content": prompt}], "seed": 101
        }
        if config.app.get("pollinations_private"):
            payload["private"] = True
        if config.app.get("pollinations_referrer"):
            payload["referrer"] = config.app.get("pollinations_referrer")
        headers = {"Content-Type": "application/json"}
        response = requests.post(base_url, headers=headers, json=payload)
        response.raise_for_status()
        result = response.json()
        if result and "choices" in result and len(result["choices"]) > 0:
            content = result["choices"][0]["message"]["content"]
            return _normalize_text_response(content, provider)
        raise Exception(f"[{provider}] returned an invalid response format")
    elif provider == "litellm":
        import litellm
        model_name = config.app.get("litellm_model_name")
        if not model_name:
            raise ValueError(f"{provider}: model_name is not set")
        response = litellm.completion(
            model=model_name, messages=[{"role": "user", "content": prompt}],
            drop_params=True
        )
        if not response or not getattr(response, "choices", None):
            raise ValueError(f"[{provider}] returned empty response")
        return _extract_chat_completion_text(response, provider)
    else:
        raise ValueError(f"{provider}: unsupported llm provider")

    if provider not in ["pollinations", "ollama", "litellm", "modelscope", "qwen", "cloudflare", "ernie"]:
        if not api_key:
            raise ValueError(f"{provider}: api_key is not set")
        if not model_name:
            raise ValueError(f"{provider}: model_name is not set")
        if not base_url and provider not in ["gemini"]:
            raise ValueError(f"{provider}: base_url is not set")

    if provider == "azure":
        logger.info(f"requesting azure chat completion, model: {model_name}")
        client = AzureOpenAI(api_key=api_key, api_version=api_version, azure_endpoint=base_url)
        response = client.chat.completions.create(
            model=model_name, messages=[{"role": "user", "content": prompt}]
        )
        if response and isinstance(response, ChatCompletion):
            return _extract_chat_completion_text(response, provider)
        raise Exception(f"[{provider}] returned invalid response")
    elif provider == "gemini":
        import google.generativeai as genai
        if not base_url:
            genai.configure(api_key=api_key, transport="rest")
        else:
            genai.configure(api_key=api_key, transport="rest", client_options={'api_endpoint': base_url})
        generation_config = {
            "temperature": 0.5, "top_p": 1, "top_k": 1, "max_output_tokens": 2048
        }
        safety_settings = [
            {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_ONLY_HIGH"},
            {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_ONLY_HIGH"},
            {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_ONLY_HIGH"},
            {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_ONLY_HIGH"}
        ]
        model = genai.GenerativeModel(
            model_name=model_name,
            generation_config=generation_config,
            safety_settings=safety_settings
        )
        response = model.generate_content(prompt)
        candidates = response.candidates
        generated_text = candidates[0].content.parts[0].text
        return _normalize_text_response(generated_text, provider)
    else:
        client = OpenAI(api_key=api_key, base_url=base_url)
        response = client.chat.completions.create(
            model=model_name, messages=[{"role": "user", "content": prompt}]
        )
        if response and isinstance(response, ChatCompletion):
            return _extract_chat_completion_text(response, provider)
        raise Exception(f"[{provider}] returned invalid response")


def generate_with_fallback(prompt: str) -> str:
    """Generate LLM response with fallback orchestration"""
    primary_provider = config.app.get("llm_provider", "openai")
    
    fallback_chain = [
        (primary_provider, None),
        ("openrouter", "OpenRouter fallback"),
        ("ollama", "Ollama fallback"),
        ("litellm", "LiteLLM fallback"),
    ]

    for provider, fallback_msg in fallback_chain:
        try:
            if fallback_msg:
                logger.info(f"Trying {fallback_msg}")
            logger.info(f"Using provider: {provider}")
            return _call_provider(provider, prompt)
        except Exception as e:
            _URL_USERINFO_RE = re.compile(r"((?:https?|wss?)://)([^/\s?#@]*:[^/\s?#@]*@)", re.IGNORECASE)
            _SENSITIVE_QUERY_RE = re.compile(r"([?&](?:api[_-]?key|access[_-]?token|token|key|secret|password)=)([^&#\s]+)", re.IGNORECASE)
            message = str(e)
            message = _URL_USERINFO_RE.sub(r"\1***:***@", message)
            message = _SENSITIVE_QUERY_RE.sub(r"\1***", message)
            
            if fallback_msg:
                logger.error(f"Error with {fallback_msg}: {message}")
            else:
                logger.error(f"Error with primary provider {provider}: {message}")
            continue

    raise Exception("All LLM providers failed")
