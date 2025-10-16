#!/usr/bin/env python3
"""
이미지 참조를 사용하여 OpenAI의 Sora API로 비디오를 생성하는 테스트 스크립트입니다.

이 스크립트는 텍스트 프롬프트와 입력 이미지로 비디오 생성 작업을 생성하기 위해 POST 요청을 보냅니다.
그런 다음 작업이 완료될 때까지 폴링하고 결과 비디오를 MP4 파일로 다운로드합니다.
스크립트를 실행하려면 `OPENAI_API_KEY` 환경 변수에 OpenAI API 키를 설정하고
이미지 경로와 프롬프트 텍스트를 제공하세요.

사용법:
    python sora_video_test.py --image path/to/image.jpg \
                              --prompt "비디오 장면을 설명하세요" \
                              --model sora-2 \
                              --size 1280x720 \
                              --seconds 8 \
                              --output my_video.mp4

참고사항:
- 이미지는 `size` 인자에 지정된 목표 비디오 해상도와 일치해야 합니다.
- 지원되는 이미지 형식은 JPEG, PNG, WEBP입니다.
- 스크립트는 작업이 완료될 때까지 몇 초마다 작업 상태를 폴링합니다.
- 애플리케이션에 적합한 방식으로 예외나 API 오류를 처리해야 합니다.

 python sora_video_test.py --image .\test_image.jpg --prompt "test video" --model sora-2 --size 1280x720 --seconds 4 --auto-resize --output output.mp4
"""

import argparse
import mimetypes
import os
import time
from typing import Dict, Tuple
from PIL import Image, ImageOps

import requests

# OpenAI 비디오 API의 기본 URL
API_BASE_URL = "https://api.openai.com/v1"

# 지원되는 비디오 해상도
SUPPORTED_SIZES = ['720x1280', '1280x720', '1024x1792', '1792x1024']


# 환경 변수에서 OpenAI API 키를 가져오는 함수
def get_api_key() -> str:
    """환경 변수에서 OpenAI API 키를 가져옵니다."""
    api_key = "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"
    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY environment variable is not set. Please set your API key before running the script."
        )
    print(f"API Key loaded: {api_key[:20]}...{api_key[-10:]}")
    return api_key


# 이미지 크기에 맞는 최적의 비디오 해상도를 찾는 함수
def get_best_size_for_image(image_path: str, target_size: str = None) -> str:
    """
    이미지 크기를 기반으로 최적의 비디오 크기를 결정합니다.
    target_size가 제공되고 지원되면 사용하고, 그렇지 않으면 가장 일치하는 것을 찾습니다.
    """
    print(f"Analyzing image dimensions for: {image_path}")
    
    with Image.open(image_path) as img:
        # EXIF orientation 처리하여 올바른 크기 확인
        img = ImageOps.exif_transpose(img)
        width, height = img.size
        print(f"Original image size: {width}x{height}")
        aspect_ratio = width / height
        print(f"Image aspect ratio: {aspect_ratio:.3f}")
    
    if target_size and target_size in SUPPORTED_SIZES:
        print(f"Using specified target size: {target_size}")
        return target_size
    
    # 종횡비를 기준으로 가장 일치하는 크기 찾기
    best_size = None
    min_ratio_diff = float('inf')
    
    print("Checking supported video sizes:")
    for size in SUPPORTED_SIZES:
        size_width, size_height = map(int, size.split('x'))
        size_ratio = size_width / size_height
        ratio_diff = abs(aspect_ratio - size_ratio)
        
        print(f"  {size} (ratio: {size_ratio:.3f}, diff: {ratio_diff:.3f})")
        
        if ratio_diff < min_ratio_diff:
            min_ratio_diff = ratio_diff
            best_size = size
    
    print(f"Best matching size: {best_size} (ratio difference: {min_ratio_diff:.3f})")
    return best_size


# 이미지를 목표 비디오 해상도에 정확히 맞게 스마트 크롭 및 리사이즈하는 함수
def resize_image_to_exact_dimensions(image_path: str, target_size: str, output_dir: str = None) -> str:
    """
    스마트 크롭을 사용하여 이미지를 정확한 목표 비디오 해상도로 리사이즈합니다.
    먼저 목표 종횡비와 일치하도록 이미지를 크롭한 다음 리사이즈합니다.
    리사이즈된 이미지의 경로를 반환합니다.
    """
    target_width, target_height = map(int, target_size.split('x'))
    target_ratio = target_width / target_height
    
    with Image.open(image_path) as img:
        # EXIF orientation 처리하여 이미지가 올바른 방향으로 회전되도록 함
        img = ImageOps.exif_transpose(img)
        
        current_width, current_height = img.size
        
        print(f"Current image size: {current_width}x{current_height}")
        print(f"Target video size: {target_width}x{target_height}")
        
        if current_width == target_width and current_height == target_height:
            print("✅ Image size already matches target resolution exactly")
            return image_path
        
        print(f"🔄 Resizing image to exact dimensions: {target_width}x{target_height}")
        
        # 리사이즈된 이미지의 출력 경로 생성
        if output_dir is None:
            output_dir = os.path.dirname(image_path)
        
        base_name = os.path.splitext(os.path.basename(image_path))[0]
        ext = os.path.splitext(image_path)[1]
        resized_path = os.path.join(output_dir, f"{base_name}_exact_{target_size}{ext}")
        
        # 목표 종횡비와 일치하도록 스마트 크롭
        current_ratio = current_width / current_height
        
        if current_ratio > target_ratio:  # 가로가 더 긴 경우: 좌우 크롭
            new_width = int(current_height * target_ratio)
            left = (current_width - new_width) // 2
            box = (left, 0, left + new_width, current_height)
        else:  # 세로가 더 큰 경우: 상하 크롭
            new_height = int(current_width / target_ratio)
            top = (current_height - new_height) // 2
            box = (0, top, current_width, top + new_height)
        
        # 목표 종횡비로 크롭하고 정확한 크기로 리사이즈
        img_cropped = img.crop(box).resize((target_width, target_height), Image.Resampling.LANCZOS)
        
        # 고품질로 리사이즈된 이미지 저장
        img_cropped.save(resized_path, quality=95)
        
        resized_size = os.path.getsize(resized_path)
        print(f"✅ Image resized to exact dimensions and saved to: {resized_path}")
        print(f"Resized image size: {resized_size} bytes ({resized_size / 1024 / 1024:.2f} MB)")
        
        return resized_path


# Sora API를 사용하여 비디오 생성 작업을 생성하고 작업 ID를 반환하는 함수
def create_video(
    api_key: str,
    prompt: str,
    image_path: str,
    model: str = "sora-2",
    size: str = "1280x720",
    seconds: int = 1,
) -> str:
    """Sora API를 사용하여 새 비디오 작업을 생성하고 작업 ID를 반환합니다."""
    print(f"Checking image file: {image_path}")
    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"Image file not found: {image_path}")

    file_size = os.path.getsize(image_path)
    print(f"Image file size: {file_size} bytes ({file_size / 1024 / 1024:.2f} MB)")

    # 이미지 크기가 요청된 크기와 정확히 일치하는지 확인
    with Image.open(image_path) as img:
        # EXIF orientation 처리하여 올바른 크기 확인
        img = ImageOps.exif_transpose(img)
        width, height = img.size
        target_width, target_height = map(int, size.split('x'))
        
        if width != target_width or height != target_height:
            raise ValueError(
                f"Image dimensions ({width}x{height}) do not match requested size ({size}). "
                f"Use --auto-resize flag to automatically resize the image to exact dimensions."
            )
        
        print(f"✅ Image dimensions ({width}x{height}) match requested size ({size})")

    mime_type, _ = mimetypes.guess_type(image_path)
    mime_type = mime_type or "application/octet-stream"
    print(f"Detected MIME type: {mime_type}")

    # size 매개변수 검증
    if size not in SUPPORTED_SIZES:
        print(f"❌ Invalid size '{size}'. Supported sizes: {', '.join(SUPPORTED_SIZES)}")
        supported_values = ', '.join([f"'{s}'" for s in SUPPORTED_SIZES])
        raise ValueError(f"Invalid value: '{size}'. Supported values are: {supported_values}.")

    headers = {
        "Authorization": f"Bearer {api_key}",
    }

    # API는 이미지 업로드를 위해 multipart/form-data를 기대함
    data = {
        "model": model,
        "prompt": prompt,
        "size": size,
        "seconds": str(seconds),  # seconds는 multipart 폼에서 문자열로 전송되어야 함
    }

    print(f"Request parameters:")
    print(f"  Model: {model}")
    print(f"  Prompt: {prompt}")
    print(f"  Size: {size}")
    print(f"  Seconds: {seconds}")
    print(f"  Image: {os.path.basename(image_path)}")

    with open(image_path, "rb") as img_file:
        files = {
            "input_reference": (os.path.basename(image_path), img_file, mime_type),
        }
        print(f"Sending POST request to {API_BASE_URL}/videos...")
        response = requests.post(
            f"{API_BASE_URL}/videos", headers=headers, data=data, files=files, timeout=60
        )
    
    print(f"Response status code: {response.status_code}")
    print(f"Response headers: {dict(response.headers)}")
    print(f"Response body: {response.text}")
    
    response.raise_for_status()
    result = response.json()
    job_id = result.get("id")
    if not job_id:
        raise RuntimeError(f"Unexpected response from API: {result}")
    print(f"Video job created successfully with ID: {job_id}")
    return job_id


# 비디오 생성 작업의 상태를 주기적으로 확인하여 완료될 때까지 대기하는 함수
def poll_video_status(api_key: str, job_id: str, interval: int = 5) -> Dict:
    """비디오 작업이 완료될 때까지 폴링하고 최종 작업 정보를 반환합니다."""
    headers = {"Authorization": f"Bearer {api_key}"}
    status = None
    poll_count = 0
    
    print(f"Starting to poll job status every {interval} seconds...")
    
    while status not in {"completed", "failed"}:
        poll_count += 1
        print(f"\n--- Poll #{poll_count} ---")
        print(f"Sending GET request to {API_BASE_URL}/videos/{job_id}...")
        
        response = requests.get(f"{API_BASE_URL}/videos/{job_id}", headers=headers, timeout=30)
        
        print(f"Response status code: {response.status_code}")
        print(f"Response headers: {dict(response.headers)}")
        print(f"Response body: {response.text}")
        
        response.raise_for_status()
        info: Dict = response.json()
        status = info.get("status")
        progress = info.get("progress")
        
        print(f"Job Status: {status}")
        print(f"Progress: {progress}")
        
        if "created_at" in info:
            print(f"Created at: {info['created_at']}")
        if "updated_at" in info:
            print(f"Updated at: {info['updated_at']}")
        if "estimated_completion_time" in info:
            print(f"Estimated completion: {info['estimated_completion_time']}")
        
        if status == "completed":
            print("✅ Job completed successfully!")
            break
        if status == "failed":
            error_msg = info.get("error", "Unknown error")
            print(f"❌ Job failed with error: {error_msg}")
            raise RuntimeError(f"Video generation failed: {info}")
        
        print(f"Waiting {interval} seconds before next poll...")
        time.sleep(interval)
    
    return info


# 완성된 비디오를 다운로드하여 지정된 경로에 저장하는 함수
def download_video(api_key: str, job_id: str, output_path: str) -> None:
    """완료된 비디오를 지정된 파일 경로로 다운로드합니다."""
    headers = {"Authorization": f"Bearer {api_key}"}
    
    print(f"Starting video download from {API_BASE_URL}/videos/{job_id}/content...")
    print(f"Output file: {output_path}")
    
    with requests.get(
        f"{API_BASE_URL}/videos/{job_id}/content", headers=headers, stream=True, timeout=60
    ) as response:
        print(f"Download response status code: {response.status_code}")
        print(f"Download response headers: {dict(response.headers)}")
        
        response.raise_for_status()
        
        content_length = response.headers.get('content-length')
        if content_length:
            total_size = int(content_length)
            print(f"Total file size: {total_size} bytes ({total_size / 1024 / 1024:.2f} MB)")
        else:
            print("Content-Length not provided in response")
        
        # 청크 단위로 파일에 콘텐츠 쓰기
        downloaded_size = 0
        with open(output_path, "wb") as out_file:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:  # keep-alive 청크 필터링
                    out_file.write(chunk)
                    downloaded_size += len(chunk)
                    if content_length:
                        progress = (downloaded_size / total_size) * 100
                        print(f"Download progress: {progress:.1f}% ({downloaded_size}/{total_size} bytes)", end='\r')
        
        print(f"\n✅ Video saved to {output_path}")
        print(f"Final file size: {downloaded_size} bytes ({downloaded_size / 1024 / 1024:.2f} MB)")


# 프로그램의 메인 실행 함수로 명령줄 인자를 처리하고 전체 비디오 생성 프로세스를 관리하는 함수
def main() -> None:
    parser = argparse.ArgumentParser(
        description="이미지 참조를 사용하여 OpenAI Sora API로 비디오를 생성합니다."
    )
    parser.add_argument(
        "--image", required=True, help="입력 이미지 파일 경로 (JPEG, PNG 또는 WEBP)."
    )
    parser.add_argument(
        "--prompt", required=True, help="원하는 비디오 장면을 설명하는 텍스트 프롬프트."
    )
    parser.add_argument(
        "--model", default="sora-2", help="사용할 모델 이름 (예: 'sora-2' 또는 'sora-2-pro')."
    )
    parser.add_argument(
        "--size", default="1280x720", 
        help=f"출력 비디오의 해상도. 지원되는 값: {', '.join(SUPPORTED_SIZES)}. 이미지는 이 크기와 정확히 일치해야 합니다."
    )
    parser.add_argument(
        "--seconds", type=int, default=2, help="비디오 길이(초)."
    )
    parser.add_argument(
        "--output", default="output.mp4", help="다운로드한 비디오를 저장할 파일명."
    )
    parser.add_argument(
        "--auto-resize", action="store_true", 
        help="입력 이미지를 목표 비디오 해상도에 정확히 맞게 자동으로 리사이즈합니다."
    )

    args = parser.parse_args()
    
    print("🎬 OpenAI Sora Video Generation Test Script")
    print("=" * 50)
    print(f"Image: {args.image}")
    print(f"Prompt: {args.prompt}")
    print(f"Model: {args.model}")
    print(f"Requested Size: {args.size}")
    print(f"Duration: {args.seconds} seconds")
    print(f"Output: {args.output}")
    print(f"Auto-resize: {args.auto_resize}")
    print(f"Supported sizes: {', '.join(SUPPORTED_SIZES)}")
    print("=" * 50)
    
    try:
        api_key = get_api_key()

        # 요청된 크기 검증
        if args.size not in SUPPORTED_SIZES:
            print(f"❌ Specified size '{args.size}' is not supported.")
            print(f"Supported sizes: {', '.join(SUPPORTED_SIZES)}")
            return

        # 필요한 경우 이미지 리사이즈 처리
        image_to_use = args.image
        if args.auto_resize:
            print(f"\n🖼️  정확한 크기 매칭을 위해 이미지를 처리 중...")
            image_to_use = resize_image_to_exact_dimensions(args.image, args.size)
        else:
            # 이미지 크기가 목표 크기와 정확히 일치하는지 확인
            with Image.open(args.image) as img:
                # EXIF orientation 처리하여 올바른 크기 확인
                img = ImageOps.exif_transpose(img)
                width, height = img.size
                target_width, target_height = map(int, args.size.split('x'))
                if width != target_width or height != target_height:
                    print(f"❌ Image size ({width}x{height}) doesn't match target size ({args.size}) exactly")
                    print(f"💡 Use --auto-resize flag to automatically resize the image to exact dimensions")
                    print(f"⚠️  Sora API requires the image to match the requested width and height exactly")
                    return

        print(f"\n📤 Creating video job...")
        job_id = create_video(
            api_key=api_key,
            prompt=args.prompt,
            image_path=image_to_use,
            model=args.model,
            size=args.size,
            seconds=args.seconds,
        )

        print(f"\n⏳ Polling job status for job ID: {job_id}")
        poll_video_status(api_key=api_key, job_id=job_id)

        print(f"\n⬇️ Downloading completed video...")
        download_video(api_key=api_key, job_id=job_id, output_path=args.output)
        
        print(f"\n🎉 Video generation completed successfully!")
        
        # 생성된 경우 리사이즈된 이미지 정리
        if args.auto_resize and image_to_use != args.image:
            try:
                os.remove(image_to_use)
                print(f"🗑️  Cleaned up temporary resized image: {image_to_use}")
            except Exception as e:
                print(f"⚠️  Could not clean up temporary file {image_to_use}: {e}")
        
    except Exception as e:
        print(f"\n❌ Error occurred: {type(e).__name__}: {e}")
        raise


if __name__ == "__main__":
    main()
