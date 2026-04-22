"""
Content Planner — 제품 분류 및 콘텐츠 캘린더 관리

엑셀에서 제품 데이터를 로드하고, 스킨케어 카테고리별로 분류한 뒤,
다양한 포스트 유형에 맞는 콘텐츠 계획을 자동 생성합니다.
"""
import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Optional

from openpyxl import load_workbook

from config import (
    EXCEL_PATH, DATA_DIR, DOWNLOADS_PATH,
    POST_TYPES, PUBLISH_DAYS,
    SKIN_TYPES, ROUTINE_STEPS, SKIN_CONCERNS, KEY_INGREDIENTS,
    IMAGES_PER_PRODUCT,
)


@dataclass
class Product:
    """엑셀에서 로드된 제품 데이터"""
    brand: str
    name: str
    affiliate_link: str
    description: str = ""
    featured_ingredients: str = ""
    how_to_use: str = ""
    full_ingredients: str = ""
    reviews: list = field(default_factory=list)
    # Auto-classified
    skin_types: list = field(default_factory=list)
    routine_steps: list = field(default_factory=list)
    skin_concerns: list = field(default_factory=list)
    key_ingredients: list = field(default_factory=list)
    image_folder: Optional[Path] = None
    image_count: int = 0


@dataclass
class PostPlan:
    """발행할 포스트 계획"""
    id: str
    post_type: str       # deep_review, rutina, top_picks, comparacion, guia
    title_hint: str       # AI가 제목 생성 시 참고할 힌트
    products: list        # list of Product
    theme: str            # 주제 (e.g., "hidratacion", "acne", "limpieza")
    scheduled_date: Optional[str] = None
    status: str = "planned"  # planned, generated, published


class ContentPlanner:
    def __init__(self):
        self.products: list[Product] = []
        self.calendar_path = DATA_DIR / "content_calendar.json"
        self.published_path = DATA_DIR / "published_log.json"
        DATA_DIR.mkdir(parents=True, exist_ok=True)

    # ─────────────────────────────────────
    # Data Loading
    # ─────────────────────────────────────

    def load_products(self) -> list[Product]:
        """엑셀에서 전체 제품 로드 및 자동 분류"""
        if not EXCEL_PATH.exists():
            raise FileNotFoundError(f"Excel file not found: {EXCEL_PATH}")

        wb = load_workbook(EXCEL_PATH, read_only=True)
        ws = wb.active

        products = []
        for row in ws.iter_rows(min_row=2, values_only=True):
            if not row[0] or not row[1]:
                continue

            brand = str(row[0]).strip()
            name = str(row[1]).strip()
            affiliate_link = str(row[2] or "").strip()
            description = str(row[3] or "").strip()
            featured_ingredients = str(row[4] or "").strip()
            how_to_use = str(row[5] or "").strip()
            full_ingredients = str(row[6] or "").strip()

            # Parse reviews
            reviews = []
            for i in range(7, min(10, len(row))):
                if row[i]:
                    reviews.append(str(row[i]).strip())

            product = Product(
                brand=brand,
                name=name,
                affiliate_link=affiliate_link,
                description=description,
                featured_ingredients=featured_ingredients,
                how_to_use=how_to_use,
                full_ingredients=full_ingredients,
                reviews=reviews,
            )

            # Auto-classify
            self._classify_product(product)

            # Find image folder
            self._find_images(product)

            products.append(product)

        wb.close()
        self.products = products
        print(f"📦 {len(products)}개 제품 로드 완료")
        return products

    def _classify_product(self, product: Product):
        """제품 설명/성분으로 카테고리 자동 분류"""
        searchable = (
            f"{product.name} {product.description} "
            f"{product.featured_ingredients} {product.full_ingredients}"
        ).lower()

        # Skin types
        for category, keywords in SKIN_TYPES.items():
            if any(kw in searchable for kw in keywords):
                product.skin_types.append(category)

        # Routine steps
        for step, keywords in ROUTINE_STEPS.items():
            if any(kw in searchable for kw in keywords):
                product.routine_steps.append(step)

        # Skin concerns
        for concern, keywords in SKIN_CONCERNS.items():
            if any(kw in searchable for kw in keywords):
                product.skin_concerns.append(concern)

        # Key ingredients
        for ingredient, keywords in KEY_INGREDIENTS.items():
            if any(kw in searchable for kw in keywords):
                product.key_ingredients.append(ingredient)

    def _find_images(self, product: Product):
        """다운로드 폴더에서 제품 이미지 폴더 찾기"""
        # Try exact brand/product folder path
        brand_dir = DOWNLOADS_PATH / product.brand
        if brand_dir.exists():
            product_dir = brand_dir / product.name
            if product_dir.exists():
                product.image_folder = product_dir
                product.image_count = len([
                    f for f in product_dir.iterdir()
                    if f.suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp')
                ])
                return

            # Try partial match
            for d in brand_dir.iterdir():
                if d.is_dir() and product.name[:30] in d.name:
                    product.image_folder = d
                    product.image_count = len([
                        f for f in d.iterdir()
                        if f.suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp')
                    ])
                    return

    # ─────────────────────────────────────
    # Content Planning
    # ─────────────────────────────────────

    def get_published_ids(self) -> set:
        """이미 발행된 제품 ID 목록"""
        if self.published_path.exists():
            data = json.loads(self.published_path.read_text())
            published_products = set()
            for entry in data:
                for p in entry.get("products", []):
                    published_products.add(f"{p['brand']}|{p['name']}")
            return published_products
        return set()

    def get_unpublished_products(self) -> list[Product]:
        """아직 발행되지 않은 제품만 필터링"""
        published = self.get_published_ids()
        return [p for p in self.products if f"{p.brand}|{p.name}" not in published]

    def _filter_products(self, **filters) -> list[Product]:
        """조건에 맞는 미발행 제품 필터링"""
        candidates = self.get_unpublished_products()
        results = []

        for p in candidates:
            # Only include products with images and affiliate links
            if not p.image_folder or not p.affiliate_link:
                continue

            match = True
            if "routine_step" in filters and filters["routine_step"]:
                if filters["routine_step"] not in p.routine_steps:
                    match = False
            if "skin_concern" in filters and filters["skin_concern"]:
                if filters["skin_concern"] not in p.skin_concerns:
                    match = False
            if "skin_type" in filters and filters["skin_type"]:
                if filters["skin_type"] not in p.skin_types:
                    match = False
            if "key_ingredient" in filters and filters["key_ingredient"]:
                if filters["key_ingredient"] not in p.key_ingredients:
                    match = False
            if "brand" in filters and filters["brand"]:
                if p.brand != filters["brand"]:
                    match = False

            if match:
                results.append(p)

        return results

    def plan_deep_review(self) -> Optional[PostPlan]:
        """단일 제품 심층 리뷰 계획"""
        candidates = [p for p in self.get_unpublished_products()
                      if p.image_folder and p.affiliate_link
                      and p.image_count >= 4
                      and len(p.description) > 50
                      and len(p.reviews) >= 1]

        if not candidates:
            return None

        # Prefer products with more reviews and images
        candidates.sort(key=lambda p: (len(p.reviews), p.image_count), reverse=True)
        product = candidates[0]

        theme = (product.skin_concerns[0] if product.skin_concerns
                 else product.routine_steps[0] if product.routine_steps
                 else "skincare")

        return PostPlan(
            id=f"dr_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            post_type="deep_review",
            title_hint=f"Deep review: {product.brand} {product.name}",
            products=[product],
            theme=theme,
        )

    def plan_rutina(self, skin_type: str = None) -> Optional[PostPlan]:
        """루틴 포스트 계획 (3-5 제품, 각각 다른 루틴 단계)"""
        if not skin_type:
            skin_type = random.choice(list(SKIN_TYPES.keys()))

        routine_order = ["limpieza", "tonico", "esencia", "serum", "crema", "protector_solar"]
        selected = []

        for step in routine_order:
            candidates = self._filter_products(routine_step=step, skin_type=skin_type)
            if candidates:
                selected.append(random.choice(candidates))
            if len(selected) >= 5:
                break

        if len(selected) < 3:
            # Fallback: try without skin type filter
            selected = []
            for step in routine_order:
                candidates = self._filter_products(routine_step=step)
                if candidates:
                    selected.append(random.choice(candidates))
                if len(selected) >= 4:
                    break

        if len(selected) < 3:
            return None

        return PostPlan(
            id=f"rt_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            post_type="rutina",
            title_hint=f"Rutina coreana para piel {skin_type}",
            products=selected,
            theme=skin_type,
        )

    def plan_top_picks(self, concern: str = None) -> Optional[PostPlan]:
        """Top Picks 리스트 포스트 (3-5 제품, 같은 카테고리)"""
        if not concern:
            concern = random.choice(list(SKIN_CONCERNS.keys()))

        candidates = self._filter_products(skin_concern=concern)

        if len(candidates) < 3:
            return None

        # Pick 3-5 products, prefer diverse brands
        random.shuffle(candidates)
        selected = []
        used_brands = set()
        for p in candidates:
            if p.brand not in used_brands:
                selected.append(p)
                used_brands.add(p.brand)
            if len(selected) >= 5:
                break

        if len(selected) < 3:
            # Allow same brand if needed
            selected = candidates[:5]

        return PostPlan(
            id=f"tp_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            post_type="top_picks",
            title_hint=f"Top {len(selected)} productos coreanos para {concern}",
            products=selected,
            theme=concern,
        )

    def plan_comparacion(self, ingredient: str = None) -> Optional[PostPlan]:
        """비교 포스트 (2-3 제품, 같은 카테고리/비슷한 용도)"""
        if not ingredient:
            ingredient = random.choice(list(KEY_INGREDIENTS.keys()))

        candidates = self._filter_products(key_ingredient=ingredient)

        if len(candidates) < 2:
            return None

        # Pick 2-3 products from different brands
        random.shuffle(candidates)
        selected = []
        used_brands = set()
        for p in candidates:
            if p.brand not in used_brands:
                selected.append(p)
                used_brands.add(p.brand)
            if len(selected) >= 3:
                break

        if len(selected) < 2:
            return None

        brands = " vs ".join([p.brand for p in selected])

        return PostPlan(
            id=f"cp_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            post_type="comparacion",
            title_hint=f"Comparación: {brands} ({ingredient})",
            products=selected,
            theme=ingredient,
        )

    def plan_guia(self, step: str = None) -> Optional[PostPlan]:
        """가이드 포스트 (교육적 콘텐츠 + 제품 추천)"""
        if not step:
            step = random.choice(list(ROUTINE_STEPS.keys()))

        candidates = self._filter_products(routine_step=step)
        if len(candidates) < 2:
            return None

        random.shuffle(candidates)
        selected = candidates[:4]

        return PostPlan(
            id=f"gu_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            post_type="guia",
            title_hint=f"Guía completa: {step} en la rutina coreana",
            products=selected,
            theme=step,
        )

    def get_next_post(self) -> Optional[PostPlan]:
        """다음 발행할 포스트 자동 생성"""
        # Rotate through post types for variety
        calendar = self._load_calendar()
        recent_types = [p["post_type"] for p in calendar[-10:]] if calendar else []

        # Choose least recently used post type
        type_counts = {t: recent_types.count(t) for t in POST_TYPES}
        sorted_types = sorted(POST_TYPES, key=lambda t: type_counts.get(t, 0))

        plan_methods = {
            "deep_review": self.plan_deep_review,
            "rutina": self.plan_rutina,
            "top_picks": self.plan_top_picks,
            "comparacion": self.plan_comparacion,
            "guia": self.plan_guia,
        }

        for post_type in sorted_types:
            plan = plan_methods[post_type]()
            if plan:
                # Assign next publish date
                plan.scheduled_date = self._get_next_publish_date()
                self._save_to_calendar(plan)
                return plan

        print("⚠️ 더 이상 발행할 수 있는 포스트가 없습니다.")
        return None

    def generate_weekly_plan(self, count: int = 4) -> list[PostPlan]:
        """N개 포스트 계획 일괄 생성"""
        plans = []
        for _ in range(count):
            plan = self.get_next_post()
            if plan:
                plans.append(plan)
        return plans

    # ─────────────────────────────────────
    # Calendar Management
    # ─────────────────────────────────────

    def _load_calendar(self) -> list:
        if self.calendar_path.exists():
            return json.loads(self.calendar_path.read_text())
        return []

    def _save_to_calendar(self, plan: PostPlan):
        calendar = self._load_calendar()
        entry = {
            "id": plan.id,
            "post_type": plan.post_type,
            "title_hint": plan.title_hint,
            "theme": plan.theme,
            "scheduled_date": plan.scheduled_date,
            "status": plan.status,
            "products": [
                {"brand": p.brand, "name": p.name}
                for p in plan.products
            ],
        }
        calendar.append(entry)
        self.calendar_path.write_text(json.dumps(calendar, indent=2, ensure_ascii=False))

    def mark_as_published(self, post_id: str, blogger_url: str = ""):
        """발행 완료 기록"""
        # Update calendar
        calendar = self._load_calendar()
        for entry in calendar:
            if entry["id"] == post_id:
                entry["status"] = "published"
                entry["published_at"] = datetime.now().isoformat()
                if blogger_url:
                    entry["url"] = blogger_url
                break
        self.calendar_path.write_text(json.dumps(calendar, indent=2, ensure_ascii=False))

        # Update published log
        published = []
        if self.published_path.exists():
            published = json.loads(self.published_path.read_text())

        entry_for_log = next((e for e in calendar if e["id"] == post_id), None)
        if entry_for_log:
            published.append(entry_for_log)
            self.published_path.write_text(
                json.dumps(published, indent=2, ensure_ascii=False)
            )

    def _get_next_publish_date(self) -> str:
        """다음 발행일 계산"""
        calendar = self._load_calendar()
        if calendar:
            last_dates = [e.get("scheduled_date") for e in calendar if e.get("scheduled_date")]
            if last_dates:
                last_date = datetime.fromisoformat(last_dates[-1])
            else:
                last_date = datetime.now()
        else:
            last_date = datetime.now()

        # Find next publish day
        candidate = last_date + timedelta(days=1)
        for _ in range(7):
            if candidate.weekday() in PUBLISH_DAYS:
                return candidate.strftime("%Y-%m-%d")
            candidate += timedelta(days=1)

        return candidate.strftime("%Y-%m-%d")

    # ─────────────────────────────────────
    # Stats & Status
    # ─────────────────────────────────────

    def print_stats(self):
        """제품 분류 통계 출력"""
        if not self.products:
            self.load_products()

        unpublished = self.get_unpublished_products()
        with_images = [p for p in unpublished if p.image_folder]
        with_links = [p for p in with_images if p.affiliate_link]

        print(f"\n{'='*50}")
        print(f"📊 제품 통계")
        print(f"{'='*50}")
        print(f"  전체 제품: {len(self.products)}")
        print(f"  미발행: {len(unpublished)}")
        print(f"  이미지 보유: {len(with_images)}")
        print(f"  어필리에이트 링크 보유: {len(with_links)}")
        print(f"  발행 가능: {len(with_links)} (이미지+링크 모두 있음)")

        print(f"\n📂 루틴 단계별:")
        for step in ROUTINE_STEPS:
            count = len([p for p in with_links if step in p.routine_steps])
            if count > 0:
                print(f"  {step}: {count}개")

        print(f"\n🎯 피부 고민별:")
        for concern in SKIN_CONCERNS:
            count = len([p for p in with_links if concern in p.skin_concerns])
            if count > 0:
                print(f"  {concern}: {count}개")

        print(f"\n🧪 주요 성분별:")
        for ingredient in KEY_INGREDIENTS:
            count = len([p for p in with_links if ingredient in p.key_ingredients])
            if count > 0:
                print(f"  {ingredient}: {count}개")

        print(f"\n📝 발행 가능한 포스트 수 (예상):")
        publishable = len(with_links)
        print(f"  Deep Review: ~{publishable}개")
        print(f"  Top Picks (5개/포스트): ~{publishable // 5}개")
        print(f"  Rutina (4개/포스트): ~{publishable // 4}개")


if __name__ == "__main__":
    planner = ContentPlanner()
    planner.load_products()
    planner.print_stats()
