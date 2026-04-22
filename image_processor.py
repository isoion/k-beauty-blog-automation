"""
Image Processor — 이미지 선별, 최적화, SEO 처리

제품 이미지 폴더에서 최적의 이미지를 선별하고,
블로그용으로 리사이징/압축/WebP 변환합니다.
"""
import re
from pathlib import Path
from PIL import Image

from config import TARGET_IMAGE_WIDTH, IMAGE_QUALITY, IMAGES_PER_PRODUCT


class ImageProcessor:
    def __init__(self):
        self.processed_dir = Path(__file__).parent / "processed_images"
        self.processed_dir.mkdir(exist_ok=True)

    def select_images(self, product_image_folder: Path, post_type: str,
                      max_count: int = None) -> list[Path]:
        """제품 이미지 폴더에서 최적 이미지 선별

        Selection strategy:
        - 01.jpg: 항상 포함 (대표 제품 사진)
        - 02-04: 제품 상세 + 텍스처
        - 05-10: 사용 장면
        - 나머지: 성분표, 패키징 등
        """
        if not product_image_folder or not product_image_folder.exists():
            return []

        count = max_count or IMAGES_PER_PRODUCT.get(post_type, 3)

        # All image files sorted by name (01.jpg, 02.jpg, ...)
        all_images = sorted([
            f for f in product_image_folder.iterdir()
            if f.suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp')
        ])

        if not all_images:
            return []

        if len(all_images) <= count:
            return all_images

        # Selection strategy: first image + evenly distributed
        selected = [all_images[0]]  # Always include first (hero image)

        # Distribute remaining picks evenly
        remaining_count = count - 1
        if remaining_count > 0 and len(all_images) > 1:
            step = max(1, (len(all_images) - 1) / remaining_count)
            for i in range(remaining_count):
                idx = min(int(1 + i * step), len(all_images) - 1)
                if all_images[idx] not in selected:
                    selected.append(all_images[idx])

        # Fill if we don't have enough due to deduplication
        for img in all_images:
            if len(selected) >= count:
                break
            if img not in selected:
                selected.append(img)

        return selected[:count]

    def optimize_image(self, image_path: Path, output_name: str = None) -> Path:
        """이미지 최적화: 리사이징 + WebP 변환

        Returns: 최적화된 이미지 경로 (WebP)
        """
        if not output_name:
            output_name = image_path.stem

        output_path = self.processed_dir / f"{output_name}.webp"

        try:
            with Image.open(image_path) as img:
                # Convert to RGB if necessary (for PNG with alpha)
                if img.mode in ('RGBA', 'P'):
                    img = img.convert('RGB')

                # Resize if wider than target
                if img.width > TARGET_IMAGE_WIDTH:
                    ratio = TARGET_IMAGE_WIDTH / img.width
                    new_height = int(img.height * ratio)
                    img = img.resize(
                        (TARGET_IMAGE_WIDTH, new_height),
                        Image.Resampling.LANCZOS
                    )

                # Save as WebP
                img.save(output_path, 'WEBP', quality=IMAGE_QUALITY, optimize=True)

        except Exception as e:
            print(f"⚠️ 이미지 처리 실패 ({image_path.name}): {e}")
            return image_path  # Return original if processing fails

        return output_path

    def generate_seo_filename(self, brand: str, product_name: str,
                              index: int, context: str = "") -> str:
        """SEO 최적화 파일명 생성 (스페인어)

        Example: "serum-coreano-cosrx-snail-mucin-96-textura-01"
        """
        # Clean brand and product name
        parts = []

        # Add context prefix (e.g., "serum-coreano", "crema-coreana")
        if context:
            parts.append(self._slugify(context))

        parts.append(self._slugify(brand))

        # Extract key product words (limit to 5 words)
        product_words = self._slugify(product_name).split('-')[:5]
        parts.append('-'.join(product_words))

        # Add index
        parts.append(f"{index:02d}")

        return '-'.join(parts)

    def generate_alt_text(self, brand: str, product_name: str,
                          index: int, post_type: str) -> str:
        """스페인어 alt text 생성"""
        alt_suffixes = {
            0: f"producto {brand} {product_name}",
            1: f"textura de {brand} {product_name}",
            2: f"ingredientes de {brand} {product_name}",
            3: f"empaque de {brand} {product_name}",
            4: f"aplicación de {brand} {product_name}",
            5: f"resultado de {brand} {product_name}",
        }

        suffix = alt_suffixes.get(index, f"detalle {index + 1} de {brand} {product_name}")

        # Shorten if too long (alt text should be concise)
        if len(suffix) > 100:
            suffix = suffix[:97] + "..."

        return suffix

    def process_for_post(self, brand: str, product_name: str,
                         image_folder: Path, post_type: str,
                         max_images: int = None) -> list[dict]:
        """제품 이미지를 포스트용으로 완전 처리

        Returns: list of {
            "original_path": Path,
            "processed_path": Path,
            "seo_filename": str,
            "alt_text": str,
        }
        """
        selected = self.select_images(image_folder, post_type, max_images)
        results = []

        for i, img_path in enumerate(selected):
            seo_name = self.generate_seo_filename(brand, product_name, i)
            alt_text = self.generate_alt_text(brand, product_name, i, post_type)

            processed_path = self.optimize_image(img_path, seo_name)

            results.append({
                "original_path": img_path,
                "processed_path": processed_path,
                "seo_filename": seo_name,
                "alt_text": alt_text,
            })

        return results

    @staticmethod
    def _slugify(text: str) -> str:
        """텍스트를 URL-safe slug로 변환"""
        text = text.lower()
        text = re.sub(r'[^\w\s-]', '', text)
        text = re.sub(r'[\s_]+', '-', text)
        text = re.sub(r'-+', '-', text)
        return text.strip('-')


if __name__ == "__main__":
    # Quick test
    from config import DOWNLOADS_PATH

    proc = ImageProcessor()
    test_folder = DOWNLOADS_PATH / "COSRX" / "COSRX Advanced Snail 96 Mucin Power Essence 100 mL"

    if test_folder.exists():
        results = proc.process_for_post("COSRX", "Advanced Snail 96 Mucin Power Essence", 
                                         test_folder, "deep_review")
        for r in results:
            print(f"  ✅ {r['seo_filename']}.webp — alt: {r['alt_text']}")
    else:
        print(f"Test folder not found: {test_folder}")
