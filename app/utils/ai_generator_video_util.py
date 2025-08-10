import os
import time
import uuid
import tempfile
import base64
import logging
from typing import Optional, Tuple

from moviepy.editor import VideoFileClip
from moviepy.editor import ImageClip

try:
    # google-genai >= 0.6.0
    from google import genai as google_genai
    from google.genai import types as genai_types
except Exception:  # pragma: no cover
    google_genai = None
    genai_types = None

logger = logging.getLogger(__name__)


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
    """
    with VideoFileClip(mp4_path) as clip:
        if clip.h and clip.h > max_height:
            ratio = max_height / float(clip.h)
            clip = clip.resize(ratio)
        clip.write_gif(gif_path, fps=fps)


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
    단일 이미지를 입력으로 Veo 영상을 생성한 뒤 GIF로 변환하여 정적 경로를 반환.
    첨부된 google-genai 예시 코드 기반으로 v1beta API와 types.GenerateVideosConfig 사용.

    Returns:
        str: "/static/generated_images/...gif" 형태의 경로
    """
    if google_genai is None:
        raise RuntimeError("google-genai 패키지를 찾을 수 없습니다. requirements.txt를 확인하세요.")

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY가 설정되어 있지 않습니다.")

    logger.info(
        "[veo-gif] start: model=%s, has_prompt=%s, negative=%s, aspect=%s, person=%s, duration=%s, num_videos=%s, src=%s",
        model, bool(prompt), bool(negative_prompt), aspect_ratio, person_generation, duration_seconds, number_of_videos, image_url_or_path
    )

    # 입력 이미지 로컬 확보
    local_path, mime_type = _resolve_local_image_path(image_url_or_path)
    if not os.path.exists(local_path):
        raise FileNotFoundError(f"이미지 파일을 찾을 수 없습니다: {local_path}")

    with open(local_path, "rb") as f:
        img_bytes = f.read()

    # 프롬프트 기본값
    default_prompt = "Please create a vivid and dynamic video based on this image. Make the people or objects in the image move naturally, and show background elements with lifelike motion. Create a dynamic video where elements within the scene move meaningfully, rather than simple zoom in/out or fade effects."

    # 첨부 예시 코드 기반으로 client와 config 구성 (v1beta API 버전)
    client = google_genai.Client(
        http_options={"api_version": "v1beta"},
        api_key=api_key
    )

    # GenerateVideosConfig 설정
    config_kwargs = {}
    if aspect_ratio:
        config_kwargs["aspect_ratio"] = aspect_ratio
    else:
        config_kwargs["aspect_ratio"] = "16:9"  # 기본값
    
    if number_of_videos:
        config_kwargs["number_of_videos"] = number_of_videos
    else:
        config_kwargs["number_of_videos"] = 1
    
    if duration_seconds:
        config_kwargs["duration_seconds"] = duration_seconds
    else:
        config_kwargs["duration_seconds"] = 5

    # person_generation은 image-to-video에서 허용되지 않음 (첨부 코드 주석 참고)
    video_config = genai_types.GenerateVideosConfig(**config_kwargs)
    logger.info("[veo-gif] config: %s", config_kwargs)

    # 이미지 바이트를 types.Image로 구성 (첨부 예시 코드 방식)
    try:
        image_input = genai_types.Image(image_bytes=img_bytes, mime_type=mime_type)
        logger.info("[veo-gif] calling generate_videos with types.Image(image_bytes=...)")
        
        operation = client.models.generate_videos(
            model=model,
            prompt=(prompt or default_prompt),
            image=image_input,
            config=video_config,
        )
        logger.info("[veo-gif] operation started")
    except Exception as gen_err:
        logger.exception("[veo-gif] generate_videos failed; fallback to local GIF. error=%s", gen_err)
        # Veo 호출 실패 시 로컬 켄번즈 효과 GIF로 폴백
        static_dir = _ensure_static_dir()
        gif_filename = f"gif_{uuid.uuid4().hex}_{int(time.time())}.gif"
        gif_path = os.path.join(static_dir, gif_filename)

        try:
            clip = (
                ImageClip(local_path)
                .set_duration(3.0)
                .resize(lambda t: 1 + 0.05 * t)
                .margin(0)
            )
            w, h = clip.size
            def make_position(t):
                dx = int((w * 0.03) * t)
                return (-dx, 0)
            clip = clip.set_position(make_position)
            clip.write_gif(gif_path, fps=12)
            logger.info("[veo-gif] fallback GIF saved: %s", gif_path)
            return f"/static/generated_images/{gif_filename}"
        except Exception as fallback_err:
            raise RuntimeError(f"Veo 호출 실패: {gen_err}; 로컬 GIF 폴백도 실패: {fallback_err}")

    # 완료까지 폴링 (첨부 예시 코드 기반)
    logger.info("[veo-gif] polling operation...")
    while not operation.done:
        time.sleep(8)
        operation = client.operations.get(operation)

    result = operation.result
    if not result:
        raise RuntimeError("영상 생성 결과가 비어있습니다.")
    
    generated_videos = result.generated_videos
    if not generated_videos:
        raise RuntimeError("생성된 비디오가 없습니다.")

    video = generated_videos[0]
    logger.info("[veo-gif] video generated: %s", video.video.uri)
    
    # 비디오 다운로드 -> 임시 MP4 저장
    tmp_dir = tempfile.gettempdir()
    base = f"veo_image_{uuid.uuid4().hex}"
    mp4_path = os.path.join(tmp_dir, f"{base}.mp4")

    # 첨부 예시 코드 방식: client.files.download → video.video.save
    try:
        client.files.download(file=video.video)
        video.video.save(mp4_path)
        logger.info("[veo-gif] MP4 saved: %s", mp4_path)
    except Exception as e:
        raise RuntimeError(f"비디오 저장 실패: {e}")

    # GIF로 변환 후 정적 디렉토리에 저장
    static_dir = _ensure_static_dir()
    gif_filename = f"gif_{uuid.uuid4().hex}_{int(time.time())}.gif"
    gif_path = os.path.join(static_dir, gif_filename)

    _convert_mp4_to_gif(mp4_path, gif_path, fps=12, max_height=480)
    logger.info("[veo-gif] MP4→GIF done: %s", gif_path)

    # 웹 경로 반환
    return f"/static/generated_images/{gif_filename}"