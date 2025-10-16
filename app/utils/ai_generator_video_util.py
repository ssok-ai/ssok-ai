import os
import time
import uuid
import tempfile
import base64
import logging
import mimetypes
import numpy as np
from typing import Optional, Tuple, Dict

from moviepy.editor import VideoFileClip
from moviepy.editor import ImageClip

import requests
from PIL import Image, ImageOps

try:
    # google-genai >= 0.6.0
    from google import genai as google_genai
    from google.genai import types as genai_types
except Exception:  # pragma: no cover
    google_genai = None
    genai_types = None

logger = logging.getLogger(__name__)

SORA_API_BASE_URL = "https://api.openai.com/v1"
# Sora는 입력/출력 모두 고정 해상도만 허용 (가로 1280x720, 세로 720x1280)
SORA_SUPPORTED_SIZES = ["1280x720", "720x1280"]


def _ensure_static_dir() -> str:
    save_dir = os.path.join("app", "static", "generated_images")
    os.makedirs(save_dir, exist_ok=True)
    return save_dir


def _resolve_local_image_path(image_url_or_path: str) -> Tuple[str, str]:
    """
    주어진 이미지 URL 또는 로컬 경로를 로컬 파일 경로로 변환.
    - 반환: (local_path, mime_type)
    """
    # 간단한 MIME 추론
    ext = os.path.splitext(image_url_or_path.split('?')[0])[1].lower()
    mime = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }.get(ext, "application/octet-stream")

    if image_url_or_path.startswith("http://") or image_url_or_path.startswith("https://"):
        import requests
        resp = requests.get(image_url_or_path, timeout=30)
        resp.raise_for_status()
        tmp_dir = tempfile.gettempdir()
        filename = f"img_{uuid.uuid4().hex}{ext or '.jpg'}"
        local_path = os.path.join(tmp_dir, filename)
        with open(local_path, "wb") as f:
            f.write(resp.content)
        return local_path, mime

    # '/static/...' 상대 경로인 경우
    if image_url_or_path.startswith("/static/"):
        local_path = os.path.join("app", image_url_or_path.lstrip("/"))
        return local_path, mime

    # 이미 로컬 경로로 간주
    return image_url_or_path, mime


def _convert_mp4_to_gif(mp4_path: str, gif_path: str, fps: int = 12, max_height: int = 480) -> None:
    """
    MP4를 GIF로 변환. 크기 과다 시 세로 기준 리사이즈.
    PIL 10.0+ 호환을 위해 직접 프레임 리사이즈 처리.
    """
    with VideoFileClip(mp4_path) as clip:
        # 높이가 max_height를 초과하면 리사이즈
        if clip.h and clip.h > max_height:
            ratio = max_height / float(clip.h)
            new_width = int(clip.w * ratio)
            new_height = int(clip.h * ratio)
            
            # 각 프레임을 PIL로 리사이즈 (PIL 10.0+ 호환)
            def resize_frame(frame):
                from PIL import Image as PILImage
                pil_img = PILImage.fromarray(frame)
                resized = pil_img.resize((new_width, new_height), PILImage.Resampling.LANCZOS)
                return np.array(resized)
            
            clip = clip.fl_image(resize_frame)
        
        clip.write_gif(gif_path, fps=fps)


def _select_sora_size_for_image(local_image_path: str, aspect_ratio_hint: Optional[str]) -> str:
    """
    입력 이미지와 힌트를 바탕으로 Sora 타겟 해상도(1280x720 또는 720x1280)를 선택한다.
    """
    # 1) 프론트/요청에서 제공된 종횡비 힌트 우선
    if aspect_ratio_hint:
        hint = aspect_ratio_hint.strip().lower()
        if hint in ("16:9", "16x9"):
            selected = "1280x720"
            logger.info("[sora] aspect_ratio_hint=%s -> size=%s", aspect_ratio_hint, selected)
            return selected
        if hint in ("9:16", "9x16"):
            selected = "720x1280"
            logger.info("[sora] aspect_ratio_hint=%s -> size=%s", aspect_ratio_hint, selected)
            return selected

    try:
        # 2) 힌트가 없으면 이미지 실제 크기 기반으로 가로/세로 판단
        with Image.open(local_image_path) as img:
            img = ImageOps.exif_transpose(img)
            w, h = img.size
            if w >= h:
                selected = "1280x720"
            else:
                selected = "720x1280"
            logger.info("[sora] inferred target size from image %dx%d -> %s", w, h, selected)
            return selected
    except Exception:
        # 3) 이미지 열기 실패 시 기본값 사용
        logger.warning("[sora] failed to open image for size selection, defaulting to 1280x720")
        return "1280x720"


def _resize_image_to_exact_dimensions_for_sora(image_path: str, target_size: str) -> str:
    """
    이미지를 Sora가 요구하는 정확한 타겟 해상도에 맞춰 스마트 크롭+리사이즈한다.
    임시 파일 경로를 반환한다.
    """
    target_width, target_height = map(int, target_size.split('x'))
    target_ratio = target_width / target_height

    with Image.open(image_path) as img:
        img = ImageOps.exif_transpose(img)
        current_width, current_height = img.size

        if current_width == target_width and current_height == target_height:
            # 이미 정확히 일치하는 경우 원본 경로 그대로 사용
            logger.info("[sora] image already matched target %s, skipping resize", target_size)
            return image_path

        # 목표 종횡비에 맞추도록 중앙 기준으로 스마트 크롭 영역 계산
        current_ratio = current_width / current_height
        if current_ratio > target_ratio:
            new_width = int(current_height * target_ratio)
            left = (current_width - new_width) // 2
            box = (left, 0, left + new_width, current_height)
        else:
            new_height = int(current_width / target_ratio)
            top = (current_height - new_height) // 2
            box = (0, top, current_width, top + new_height)

        # 크롭 후 정확한 목표 해상도로 리사이즈
        cropped = img.crop(box).resize((target_width, target_height), Image.Resampling.LANCZOS)

        tmp_dir = tempfile.gettempdir()
        base = f"sora_exact_{uuid.uuid4().hex}_{target_size}"
        ext = os.path.splitext(image_path)[1] or ".jpg"
        resized_path = os.path.join(tmp_dir, base + ext)
        cropped.save(resized_path, quality=95)
        logger.info("[sora] resized image saved: %s (target=%s)", resized_path, target_size)
        return resized_path


def _sora_get_api_key() -> str:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY가 설정되어 있지 않습니다.")
    return api_key


def _sora_create_video(api_key: str, prompt: str, image_path: str, model: str, size: str, seconds: int) -> str:
    if size not in SORA_SUPPORTED_SIZES:
        raise ValueError(f"Sora 지원 해상도 아님: {size}")

    mime_type, _ = mimetypes.guess_type(image_path)
    mime_type = mime_type or "application/octet-stream"

    headers = {
        "Authorization": f"Bearer {api_key}",
    }
    data = {
        "model": model,
        "prompt": prompt,
        "size": size,
        "seconds": str(int(seconds)),
    }
    logger.info("[sora] create_video: model=%s size=%s seconds=%s image=%s", model, size, seconds, os.path.basename(image_path))
    with open(image_path, "rb") as f:
        files = {
            "input_reference": (os.path.basename(image_path), f, mime_type),
        }
        resp = requests.post(f"{SORA_API_BASE_URL}/videos", headers=headers, data=data, files=files, timeout=60)
    if resp.status_code >= 400:
        try:
            body = resp.json()
        except Exception:
            body = {"body": resp.text}
        raise RuntimeError(f"Sora create_video 실패: {resp.status_code} {body}")
    res = resp.json()
    job_id = res.get("id")
    if not job_id:
        raise RuntimeError(f"Sora 응답에 job id 없음: {res}")
    logger.info("[sora] job created: id=%s", job_id)
    return job_id


def _sora_poll_video_status(api_key: str, job_id: str, interval_sec: int = 5) -> Dict:
    headers = {"Authorization": f"Bearer {api_key}"}
    while True:
        resp = requests.get(f"{SORA_API_BASE_URL}/videos/{job_id}", headers=headers, timeout=30)
        if resp.status_code >= 400:
            try:
                body = resp.json()
            except Exception:
                body = {"body": resp.text}
            raise RuntimeError(f"Sora status 실패: {resp.status_code} {body}")
        info = resp.json()
        status = info.get("status")
        logger.info("[sora] job status: id=%s status=%s", job_id, status)
        if status == "completed":
            return info
        if status == "failed":
            raise RuntimeError(f"Sora 작업 실패: {info}")
        time.sleep(interval_sec)


def _sora_download_video(api_key: str, job_id: str, output_path: str) -> None:
    headers = {"Authorization": f"Bearer {api_key}"}
    logger.info("[sora] downloading video: id=%s -> %s", job_id, output_path)
    with requests.get(f"{SORA_API_BASE_URL}/videos/{job_id}/content", headers=headers, stream=True, timeout=60) as resp:
        if resp.status_code >= 400:
            try:
                body = resp.json()
            except Exception:
                body = {"body": resp.text}
            raise RuntimeError(f"Sora 다운로드 실패: {resp.status_code} {body}")
        with open(output_path, "wb") as out:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    out.write(chunk)
    logger.info("[sora] download completed: %s", output_path)


def generate_gif_from_image_with_veo(
    image_url_or_path: str,
    prompt: Optional[str] = None,
    model: str = "veo-2.0-generate-001",
    negative_prompt: Optional[str] = None,
    aspect_ratio: Optional[str] = None,
    person_generation: Optional[str] = None,
    duration_seconds: Optional[int] = None,
    number_of_videos: Optional[int] = None,
) -> str:
    """
    이미지 기반 GIF 생성 파이프라인 (우선순위):
    1) OpenAI Sora(sora-2) 이미지→영상 생성 → GIF 변환
    2) 실패 시 Google Veo 이미지→영상 생성 → GIF 변환
    3) 모두 실패 시 로컬 Ken Burns 효과 GIF 생성

    Returns:
        str: "/static/generated_images/...gif" 형태의 경로
    """

    # 입력 이미지 로컬 확보 (원본 보존)
    local_path, mime_type = _resolve_local_image_path(image_url_or_path)
    if not os.path.exists(local_path):
        raise FileNotFoundError(f"이미지 파일을 찾을 수 없습니다: {local_path}")

    # 프롬프트 기본값
    default_prompt = (
        "Please create a vivid and dynamic video based on this image. "
        "Make the people or objects in the image move naturally, and show background elements with lifelike motion. "
        "Create a dynamic video where elements within the scene move meaningfully, rather than simple zoom in/out or fade effects."
    )
    logger.info(
        "[video-gif] start: has_prompt=%s aspect=%s duration=%s num_videos=%s src=%s",
        bool(prompt), aspect_ratio, duration_seconds, number_of_videos, image_url_or_path
    )

    # 1) Sora 우선 시도 (크롭/리사이즈는 Sora용 임시 이미지에만 적용)
    try:
        logger.info("[video-gif] trying Sora first...")
        # API 키 가져오기
        sora_api_key = _sora_get_api_key()
        # 이미지 종횡비에 맞는 Sora 해상도(1280x720 또는 720x1280) 자동 선택
        target_size = _select_sora_size_for_image(local_path, aspect_ratio)
        if target_size not in SORA_SUPPORTED_SIZES:
            target_size = "1280x720"

        # Sora 요구 해상도에 정확히 맞춰 이미지 크롭/리사이즈 (임시 파일 생성)
        sora_image_path = _resize_image_to_exact_dimensions_for_sora(local_path, target_size)
        sora_model = "sora-2"
        # Sora 길이 보정 (허용: 4, 8, 12). 기본값은 4초.
        allowed_seconds = (4, 8, 12)
        try:
            seconds = int(duration_seconds) if duration_seconds is not None else 4
        except Exception:
            seconds = 4
        if seconds not in allowed_seconds:
            # 입력값과 가장 가까운 허용값으로 보정
            seconds = min(allowed_seconds, key=lambda x: abs(x - seconds))
        logger.info("[sora] normalized seconds=%s (allowed=%s)", seconds, allowed_seconds)
        logger.info("[sora] config: model=%s size=%s seconds=%s image=%s", sora_model, target_size, seconds, os.path.basename(sora_image_path))

        # Sora API로 영상 생성 작업 시작
        job_id = _sora_create_video(
            api_key=sora_api_key,
            prompt=(prompt or default_prompt),
            image_path=sora_image_path,
            model=sora_model,
            size=target_size,
            seconds=seconds,
        )
        # 작업 완료까지 폴링 (5초 간격)
        _sora_poll_video_status(api_key=sora_api_key, job_id=job_id, interval_sec=5)

        # 완성된 MP4 다운로드 (임시 디렉토리)
        tmp_dir = tempfile.gettempdir()
        mp4_path = os.path.join(tmp_dir, f"sora_{uuid.uuid4().hex}.mp4")
        _sora_download_video(api_key=sora_api_key, job_id=job_id, output_path=mp4_path)

        # MP4를 GIF로 변환 후 정적 디렉토리에 저장
        static_dir = _ensure_static_dir()
        gif_filename = f"gif_{uuid.uuid4().hex}_{int(time.time())}.gif"
        gif_path = os.path.join(static_dir, gif_filename)
        _convert_mp4_to_gif(mp4_path, gif_path, fps=12, max_height=480)
        logger.info("[sora] MP4→GIF done: %s", gif_path)
        return f"/static/generated_images/{gif_filename}"
    except Exception as sora_err:
        logger.exception("[video-gif] Sora 시도 실패. Veo로 폴백합니다. error=%s", sora_err)

    # 2) Google Veo 시도 (원본 이미지를 그대로 사용)
    try:
        # google-genai 패키지 확인
        if google_genai is None:
            raise RuntimeError("google-genai 패키지를 찾을 수 없습니다.")

        # Gemini API 키 확인
        gemini_api_key = os.environ.get("GEMINI_API_KEY")
        if not gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY가 설정되어 있지 않습니다.")

        # Veo 클라이언트 초기화 (v1beta API 사용)
        client = google_genai.Client(
            http_options={"api_version": "v1beta"},
            api_key=gemini_api_key
        )

        # Veo 영상 생성 설정 구성 (종횡비, 개수, 길이)
        config_kwargs = {}
        if aspect_ratio:
            config_kwargs["aspect_ratio"] = aspect_ratio
        else:
            config_kwargs["aspect_ratio"] = "16:9"  # 기본 16:9
        if number_of_videos:
            config_kwargs["number_of_videos"] = number_of_videos
        else:
            config_kwargs["number_of_videos"] = 1  # 기본 1개
        if duration_seconds:
            config_kwargs["duration_seconds"] = duration_seconds
        else:
            config_kwargs["duration_seconds"] = 5  # 기본 5초

        # Veo 설정 구성
        video_config = genai_types.GenerateVideosConfig(**config_kwargs)
        logger.info("[veo] config: %s", config_kwargs)

        # 원본 이미지를 바이트로 읽어서 Image 객체 생성
        with open(local_path, "rb") as f:
            img_bytes = f.read()
        image_input = genai_types.Image(image_bytes=img_bytes, mime_type=mime_type)

        # Veo API로 영상 생성 작업 시작
        logger.info("[veo] calling generate_videos: model=%s", (model or "veo-2.0-generate-001"))
        operation = client.models.generate_videos(
            model=(model or "veo-2.0-generate-001"),
            prompt=(prompt or default_prompt),
            image=image_input,
            config=video_config,
        )

        # 작업 완료까지 폴링 (8초 간격)
        logger.info("[veo] polling operation...")
        while not operation.done:
            time.sleep(8)
            operation = client.operations.get(operation)

        # 생성 결과 확인
        result = operation.result
        if not result or not getattr(result, "generated_videos", None):
            raise RuntimeError("Veo 결과가 비어있습니다.")

        video = result.generated_videos[0]

        # 완성된 MP4 다운로드 (임시 디렉토리)
        tmp_dir = tempfile.gettempdir()
        base = f"veo_image_{uuid.uuid4().hex}"
        mp4_path = os.path.join(tmp_dir, f"{base}.mp4")
        logger.info("[veo] downloading video file to: %s", mp4_path)
        client.files.download(file=video.video)
        video.video.save(mp4_path)

        # MP4를 GIF로 변환 후 정적 디렉토리에 저장
        static_dir = _ensure_static_dir()
        gif_filename = f"gif_{uuid.uuid4().hex}_{int(time.time())}.gif"
        gif_path = os.path.join(static_dir, gif_filename)
        _convert_mp4_to_gif(mp4_path, gif_path, fps=12, max_height=480)
        logger.info("[veo] MP4→GIF done: %s", gif_path)
        return f"/static/generated_images/{gif_filename}"
    except Exception as gen_err:
        logger.exception("[video-gif] Veo 시도 실패. 로컬 Ken Burns로 폴백합니다. error=%s", gen_err)

    # 3) 로컬 Ken Burns 폴백 (Sora, Veo 모두 실패 시 정적 이미지로 GIF 생성)
    static_dir = _ensure_static_dir()
    gif_filename = f"gif_{uuid.uuid4().hex}_{int(time.time())}.gif"
    gif_path = os.path.join(static_dir, gif_filename)
    try:
        logger.info("[local-fallback] generating Ken Burns GIF for: %s", local_path)
        # 정적 이미지로 3초 클립 생성 + 점진적 확대 효과
        clip = (
            ImageClip(local_path)
            .set_duration(3.0)
            .resize(lambda t: 1 + 0.05 * t)  # 시간에 따라 5%씩 확대
            .margin(0)
        )
        w, h = clip.size
        # 좌→우 패닝 효과 (Ken Burns)
        def make_position(t):
            dx = int((w * 0.03) * t)  # 시간에 따라 3%씩 이동
            return (-dx, 0)
        clip = clip.set_position(make_position)
        # GIF로 저장 (12fps, 정적 디렉토리)
        clip.write_gif(gif_path, fps=12)
        logger.info("[local-fallback] GIF saved: %s", gif_path)
        return f"/static/generated_images/{gif_filename}"
    except Exception as fallback_err:
        raise RuntimeError(f"로컬 GIF 폴백도 실패: {fallback_err}")