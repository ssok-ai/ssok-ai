"""OpenRouter API 클라이언트 헬퍼

모든 Gemini 호출을 OpenRouter로 대체합니다.
이미지 생성은 Nano Banana (google/gemini-3.1-flash-image-preview) 모델을 사용합니다.
"""
import os
import time
import base64
import logging
import requests

logger = logging.getLogger(__name__)

OPENROUTER_API_BASE = "https://openrouter.ai/api/v1"
OPENROUTER_SITE_URL = "https://ssokai.kr"
OPENROUTER_APP_NAME = "Alzal Blog"

# OpenRouter 모델 ID
MODEL_TEXT_FAST = "google/gemini-2.5-flash"            # 빠른 텍스트 생성
MODEL_TEXT_PRO = "google/gemini-2.5-pro-preview-05-06" # 고품질 텍스트 생성
MODEL_IMAGE = "google/gemini-3.1-flash-image-preview"  # 이미지 생성 (Nano Banana 2)


def _get_api_key():
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError("OPENROUTER_API_KEY가 설정되어 있지 않습니다.")
    return key


def _headers():
    return {
        "Authorization": f"Bearer {_get_api_key()}",
        "Content-Type": "application/json",
        "HTTP-Referer": OPENROUTER_SITE_URL,
        "X-Title": OPENROUTER_APP_NAME,
    }


def call_text(model, messages, temperature=1.0, response_format=None, max_retries=3, delay=30):
    """OpenRouter 텍스트 생성 (chat completions).

    Args:
        model: OpenRouter 모델 ID (예: "google/gemini-2.5-flash")
        messages: [{"role": "system"/"user"/"assistant", "content": "..."}] 형식
        temperature: 온도 (0.0~2.0)
        response_format: {"type": "json_object"} 등 OpenAI 호환 형식
        max_retries: 최대 재시도 횟수
        delay: 초기 대기 시간(초)

    Returns:
        str: 생성된 텍스트
    """
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }
    if response_format:
        payload["response_format"] = response_format

    for attempt in range(max_retries):
        try:
            resp = requests.post(
                f"{OPENROUTER_API_BASE}/chat/completions",
                headers=_headers(),
                json=payload,
                timeout=180,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
        except Exception as e:
            error_str = str(e)
            resp_obj = getattr(e, "response", None)
            status_code = getattr(resp_obj, "status_code", 0) if resp_obj else 0
            is_server_error = (
                "500" in error_str or
                "internal" in error_str.lower() or
                "server error" in error_str.lower() or
                status_code >= 500
            )
            if is_server_error and attempt < max_retries - 1:
                wait = delay * (attempt + 1)
                logger.warning(
                    "OpenRouter 서버 에러, %s초 후 재시도 (%d/%d): %s",
                    wait, attempt + 1, max_retries, error_str
                )
                time.sleep(wait)
            else:
                raise

    raise RuntimeError("OpenRouter call_text: 최대 재시도 횟수 초과")


def call_image(model, messages, temperature=0.4, max_retries=3, delay=30):
    """OpenRouter 이미지 생성 (Nano Banana).

    Args:
        model: 이미지 생성 모델 ID (예: "google/gemini-3.1-flash-image-preview")
        messages: [{"role": "user", "content": [...]}] 형식
                  content에 text 또는 image_url 파트를 포함
        temperature: 온도
        max_retries: 최대 재시도 횟수
        delay: 초기 대기 시간(초)

    Returns:
        tuple: (image_bytes: bytes, mime_type: str) 또는 (None, None)
    """
    payload = {
        "model": model,
        "modalities": ["text", "image"],
        "messages": messages,
        "temperature": temperature,
    }

    for attempt in range(max_retries):
        try:
            resp = requests.post(
                f"{OPENROUTER_API_BASE}/chat/completions",
                headers=_headers(),
                json=payload,
                timeout=180,
            )
            resp.raise_for_status()
            data = resp.json()

            message = data["choices"][0]["message"]
            images = message.get("images", [])
            if images:
                data_uri = images[0]["image_url"]["url"]
                # "data:image/png;base64,<b64data>" 형식 파싱
                header, b64_data = data_uri.split(",", 1)
                mime_type = header.split(":")[1].split(";")[0]
                image_bytes = base64.b64decode(b64_data)
                return image_bytes, mime_type
            return None, None

        except Exception as e:
            error_str = str(e)
            resp_obj = getattr(e, "response", None)
            status_code = getattr(resp_obj, "status_code", 0) if resp_obj else 0
            is_server_error = (
                "500" in error_str or
                "internal" in error_str.lower() or
                "server error" in error_str.lower() or
                status_code >= 500
            )
            if is_server_error and attempt < max_retries - 1:
                wait = delay * (attempt + 1)
                logger.warning(
                    "OpenRouter 이미지 생성 에러, %s초 후 재시도 (%d/%d): %s",
                    wait, attempt + 1, max_retries, error_str
                )
                time.sleep(wait)
            else:
                raise

    return None, None


def is_ready():
    """OPENROUTER_API_KEY 설정 여부 확인"""
    return bool(os.environ.get("OPENROUTER_API_KEY"))
