"""
Image Uploader — ImgBB API로 이미지 업로드

처리된 이미지를 ImgBB에 업로드하고 영구 URL을 반환합니다.
"""
import base64
import json
import time
from pathlib import Path

import requests

from config import IMGBB_API_KEY, DATA_DIR


IMGBB_UPLOAD_URL = "https://api.imgbb.com/1/upload"


class ImageUploader:
    def __init__(self):
        self.api_key = IMGBB_API_KEY
        self.cache_path = DATA_DIR / "image_upload_cache.json"
        self.cache = self._load_cache()
        DATA_DIR.mkdir(parents=True, exist_ok=True)

    def _load_cache(self) -> dict:
        """이미 업로드된 이미지 캐시 로드 (중복 업로드 방지)"""
        if self.cache_path.exists():
            return json.loads(self.cache_path.read_text())
        return {}

    def _save_cache(self):
        self.cache_path.write_text(json.dumps(self.cache, indent=2, ensure_ascii=False))

    def upload_image(self, image_path: Path, title: str = "") -> str:
        """단일 이미지를 ImgBB에 업로드

        Args:
            image_path: 업로드할 이미지 파일 경로
            title: 이미지 제목

        Returns:
            업로드된 이미지의 URL (str)
        """
        cache_key = str(image_path)

        # Check cache first
        if cache_key in self.cache:
            print(f"    ♻️ 캐시 사용: {image_path.name}")
            return self.cache[cache_key]

        if not self.api_key:
            raise ValueError("IMGBB_API_KEY가 설정되지 않았습니다.")

        try:
            # Read and encode image
            with open(image_path, "rb") as f:
                image_data = base64.b64encode(f.read()).decode("utf-8")

            payload = {
                "key": self.api_key,
                "image": image_data,
                "name": title or image_path.stem,
            }

            response = requests.post(IMGBB_UPLOAD_URL, data=payload, timeout=30)
            response.raise_for_status()

            data = response.json()
            if data.get("success"):
                url = data["data"]["display_url"]
                # Cache the URL
                self.cache[cache_key] = url
                self._save_cache()
                print(f"    ☁️ 업로드 완료: {image_path.name} → {url}")
                return url
            else:
                raise Exception(f"ImgBB error: {data}")

        except requests.exceptions.RequestException as e:
            print(f"    ❌ 업로드 실패 ({image_path.name}): {e}")
            # Retry up to 3 times
            for attempt in range(3):
                time.sleep(2 * (attempt + 1))
                try:
                    response = requests.post(IMGBB_UPLOAD_URL, data=payload, timeout=30)
                    response.raise_for_status()
                    data = response.json()
                    if data.get("success"):
                        url = data["data"]["display_url"]
                        self.cache[cache_key] = url
                        self._save_cache()
                        print(f"    ☁️ 재시도 성공: {image_path.name}")
                        return url
                except Exception:
                    continue

            raise Exception(f"3회 재시도 후에도 업로드 실패: {image_path.name}")

    def upload_batch(self, image_paths: list[Path],
                     titles: list[str] = None) -> list[str]:
        """여러 이미지 일괄 업로드

        Returns: list of URLs
        """
        titles = titles or [""] * len(image_paths)
        urls = []

        for i, (path, title) in enumerate(zip(image_paths, titles)):
            try:
                url = self.upload_image(path, title)
                urls.append(url)
            except Exception as e:
                print(f"    ⚠️ 이미지 {i+1} 건너뜀: {e}")
                urls.append("")  # Empty placeholder

            # Rate limit: 0.5s between uploads
            if i < len(image_paths) - 1:
                time.sleep(0.5)

        return urls

    def get_cache_stats(self) -> dict:
        """업로드 캐시 통계"""
        return {
            "cached_images": len(self.cache),
            "cache_file": str(self.cache_path),
        }


if __name__ == "__main__":
    uploader = ImageUploader()
    stats = uploader.get_cache_stats()
    print(f"📊 캐시된 이미지: {stats['cached_images']}개")
