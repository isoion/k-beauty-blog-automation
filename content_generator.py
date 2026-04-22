"""
Content Generator — Claude Batch API를 사용한 스페인어 블로그 글 생성

Batch API를 사용하여 50% 비용 절감.
개별 생성도 지원합니다.
"""
import re
import json
import time
from pathlib import Path
from dataclasses import dataclass, field

import anthropic

from config import ANTHROPIC_API_KEY, PROMPTS_DIR, DATA_DIR


# Claude Sonnet 4.6 — 고품질 글 작성에 충분하며 Opus 대비 비용 효율적
CLAUDE_MODEL = "claude-sonnet-4-6"

MAX_RETRIES = 3
BATCH_POLL_INTERVAL = 30  # seconds


@dataclass
class BlogPost:
    """생성된 블로그 포스트"""
    title: str
    content: str          # Markdown format from AI
    meta_description: str
    labels: list = field(default_factory=list)
    post_type: str = ""
    theme: str = ""


class ContentGenerator:
    def __init__(self):
        if not ANTHROPIC_API_KEY:
            raise ValueError(
                "ANTHROPIC_API_KEY가 설정되지 않았습니다.\n"
                "config.py에 키를 입력하거나, "
                "export ANTHROPIC_API_KEY='your-key' 를 실행하세요."
            )
        self.client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        self.model = CLAUDE_MODEL
        self.batch_cache_dir = DATA_DIR / "batches"
        self.batch_cache_dir.mkdir(parents=True, exist_ok=True)
        print(f"  🤖 AI 엔진: Claude ({self.model})")

    # ─────────────────────────────────────────
    # 개별 생성 (1개 포스트)
    # ─────────────────────────────────────────
    def generate_post(self, post_type: str, products: list,
                      theme: str = "") -> BlogPost:
        """단일 포스트 생성 (실시간)"""
        prompt = self._build_prompt(post_type, products, theme)
        print(f"  ✍️ 글 생성 요청 중... (유형: {post_type})")

        for attempt in range(MAX_RETRIES):
            try:
                if attempt > 0:
                    print(f"  🔄 재시도 {attempt}/{MAX_RETRIES}")

                message = self.client.messages.create(
                    model=self.model,
                    max_tokens=4096,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.8,
                )

                raw_text = message.content[0].text
                print(f"  ✅ 글 생성 성공")
                return self._parse_response(raw_text, post_type, theme)

            except anthropic.RateLimitError:
                delay = 30 * (attempt + 1)
                print(f"  ⏳ Rate limit — {delay}초 대기...")
                time.sleep(delay)
            except anthropic.APIStatusError as e:
                if "overloaded" in str(e).lower():
                    print(f"  ⏳ 서버 과부하 — 15초 대기...")
                    time.sleep(15)
                else:
                    raise

        raise Exception(f"Claude API {MAX_RETRIES}회 재시도 후 실패")

    # ─────────────────────────────────────────
    # 배치 생성 (여러 포스트 — 50% 할인)
    # ─────────────────────────────────────────
    def create_batch(self, post_plans: list) -> str:
        """여러 포스트를 Batch API로 일괄 제출

        Args:
            post_plans: list of PostPlan objects (from content_planner)

        Returns:
            batch_id (str) — 결과 조회에 사용
        """
        requests = []
        batch_metadata = []

        for i, plan in enumerate(post_plans):
            custom_id = f"post_{i:03d}_{plan.post_type}_{plan.theme}"
            prompt = self._build_prompt(plan.post_type, plan.products, plan.theme)

            requests.append({
                "custom_id": custom_id,
                "params": {
                    "model": self.model,
                    "max_tokens": 4096,
                    "temperature": 0.8,
                    "messages": [{"role": "user", "content": prompt}],
                },
            })

            batch_metadata.append({
                "custom_id": custom_id,
                "post_type": plan.post_type,
                "theme": plan.theme,
                "plan_id": plan.id if hasattr(plan, 'id') else i,
                "products": [
                    {"brand": p.brand, "name": p.name, "affiliate_link": p.affiliate_link}
                    for p in plan.products
                ],
            })

        print(f"\n📦 Batch 제출 중... ({len(requests)}개 포스트)")

        batch = self.client.messages.batches.create(requests=requests)
        batch_id = batch.id

        # Save metadata for later processing
        meta_path = self.batch_cache_dir / f"{batch_id}.json"
        meta_path.write_text(json.dumps({
            "batch_id": batch_id,
            "count": len(requests),
            "metadata": batch_metadata,
            "status": "submitted",
        }, indent=2, ensure_ascii=False))

        print(f"  ✅ Batch 제출 완료!")
        print(f"  🆔 Batch ID: {batch_id}")
        print(f"  📝 포스트 수: {len(requests)}")
        print(f"  💰 비용: 일반 대비 50% 할인 적용")
        print(f"\n  결과 확인: python main.py --batch-status {batch_id}")

        return batch_id

    def check_batch(self, batch_id: str) -> dict:
        """배치 상태 확인"""
        batch = self.client.messages.batches.retrieve(batch_id)

        status_emoji = {
            "in_progress": "🔄",
            "ended": "✅",
            "canceling": "⚠️",
            "canceled": "❌",
        }
        emoji = status_emoji.get(batch.processing_status, "❓")

        counts = batch.request_counts
        total = counts.processing + counts.succeeded + counts.errored + counts.canceled + counts.expired

        print(f"\n{emoji} Batch 상태: {batch.processing_status}")
        print(f"  전체: {total}개")
        print(f"  처리중: {counts.processing}개")
        print(f"  성공: {counts.succeeded}개")
        print(f"  실패: {counts.errored}개")

        return {
            "status": batch.processing_status,
            "total": total,
            "succeeded": counts.succeeded,
            "errored": counts.errored,
            "processing": counts.processing,
        }

    def wait_for_batch(self, batch_id: str, timeout_minutes: int = 120) -> bool:
        """배치 완료까지 대기 (폴링)"""
        print(f"\n⏳ Batch 완료 대기 중... (최대 {timeout_minutes}분)")
        start = time.time()
        max_wait = timeout_minutes * 60

        while time.time() - start < max_wait:
            status = self.check_batch(batch_id)

            if status["status"] == "ended":
                print(f"\n🎉 Batch 완료! ({status['succeeded']}개 성공)")
                return True

            if status["status"] in ("canceled", "canceling"):
                print(f"\n❌ Batch 취소됨")
                return False

            elapsed = int(time.time() - start)
            remaining = status["processing"]
            print(f"  ⏳ {elapsed//60}분 경과, {remaining}개 처리 중... ({BATCH_POLL_INTERVAL}초 후 재확인)")
            time.sleep(BATCH_POLL_INTERVAL)

        print(f"\n⚠️ 타임아웃 ({timeout_minutes}분)")
        return False

    def get_batch_results(self, batch_id: str) -> list[BlogPost]:
        """배치 결과 수집 → BlogPost 리스트 반환"""
        # Load metadata
        meta_path = self.batch_cache_dir / f"{batch_id}.json"
        if not meta_path.exists():
            raise FileNotFoundError(f"Batch 메타데이터 없음: {batch_id}")

        meta = json.loads(meta_path.read_text())
        metadata_by_id = {m["custom_id"]: m for m in meta["metadata"]}

        # Fetch results
        results = []
        for result in self.client.messages.batches.results(batch_id):
            custom_id = result.custom_id
            plan_meta = metadata_by_id.get(custom_id, {})

            if result.result.type == "succeeded":
                raw_text = result.result.message.content[0].text
                post = self._parse_response(
                    raw_text,
                    plan_meta.get("post_type", ""),
                    plan_meta.get("theme", ""),
                )
                # Attach plan metadata for later use
                post._plan_meta = plan_meta
                results.append(post)
                print(f"  ✅ {custom_id}: {post.title[:60]}")
            else:
                error_type = result.result.type
                print(f"  ❌ {custom_id}: {error_type}")

        # Update cache
        meta["status"] = "completed"
        meta["results_count"] = len(results)
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False))

        print(f"\n📊 결과: {len(results)}개 성공 / {len(meta['metadata'])}개 요청")
        return results

    # ─────────────────────────────────────────
    # 프롬프트 & 파싱 (공통)
    # ─────────────────────────────────────────
    def _build_prompt(self, post_type: str, products: list, theme: str) -> str:
        """프롬프트 템플릿 + 제품 데이터 조합"""
        # Load main template
        template_path = PROMPTS_DIR / f"{post_type}.txt"
        if not template_path.exists():
            raise FileNotFoundError(f"프롬프트 템플릿 없음: {template_path}")
        template = template_path.read_text(encoding="utf-8")

        # Load global guidelines
        guidelines_path = PROMPTS_DIR / "guidelines.txt"
        guidelines = ""
        if guidelines_path.exists():
            guidelines = guidelines_path.read_text(encoding="utf-8") + "\n\n"

        # Format product data
        product_data = self._format_product_data(products, post_type, theme)

        # Combine
        full_prompt = guidelines + template.replace("{product_data}", product_data)
        return full_prompt

    def _format_product_data(self, products: list, post_type: str,
                             theme: str) -> str:
        """제품 데이터를 프롬프트에 삽입할 형태로 포맷"""
        lines = []

        if theme:
            theme_translations = {
                "seca": "piel seca", "grasa": "piel grasa",
                "mixta": "piel mixta", "sensible": "piel sensible",
                "acne": "acné", "manchas": "manchas oscuras",
                "arrugas": "arrugas y líneas finas", "poros": "poros dilatados",
                "hidratacion": "hidratación profunda",
                "irritacion": "piel irritada / sensible",
                "limpieza": "limpieza facial", "exfoliante": "exfoliación",
                "tonico": "tónico facial", "esencia": "esencia",
                "serum": "sérum", "crema": "crema hidratante",
                "contorno_ojos": "contorno de ojos",
                "protector_solar": "protección solar",
                "mascarilla": "mascarillas faciales",
                "acido_hialuronico": "ácido hialurónico",
                "niacinamida": "niacinamida", "retinol": "retinol",
                "vitamina_c": "vitamina C", "centella": "centella asiática",
                "ceramida": "ceramidas", "mucina_caracol": "mucina de caracol",
                "propolis": "propóleo", "peptido": "péptidos",
            }
            spanish_theme = theme_translations.get(theme, theme)
            lines.append(f"TEMA PRINCIPAL: {spanish_theme}")
            lines.append("")

        for i, product in enumerate(products, 1):
            lines.append(f"--- PRODUCTO {i} ---")
            lines.append(f"Marca: {product.brand}")
            lines.append(f"Nombre: {product.name}")

            if product.description:
                lines.append(f"Descripción del fabricante: {product.description}")
            if product.featured_ingredients:
                lines.append(f"Ingredientes destacados: {product.featured_ingredients}")
            if product.how_to_use:
                lines.append(f"Modo de uso: {product.how_to_use}")
            if product.reviews:
                lines.append("Reseñas de usuarios reales:")
                for j, review in enumerate(product.reviews, 1):
                    lines.append(f"  Reseña {j}: {review}")
            if product.routine_steps:
                lines.append(f"Paso de rutina: {', '.join(product.routine_steps)}")
            if product.skin_types:
                lines.append(f"Tipo de piel recomendado: {', '.join(product.skin_types)}")
            if product.skin_concerns:
                lines.append(f"Preocupaciones que atiende: {', '.join(product.skin_concerns)}")
            if product.key_ingredients:
                lines.append(f"Ingredientes clave: {', '.join(product.key_ingredients)}")
            lines.append("")

        return "\n".join(lines)

    def _parse_response(self, raw_text: str, post_type: str,
                        theme: str) -> BlogPost:
        """AI 응답에서 제목, 본문, 메타 설명 추출"""
        lines = raw_text.strip().split('\n')

        # Extract title (first H1)
        title = ""
        content_start = 0
        for i, line in enumerate(lines):
            line_stripped = line.strip()
            if line_stripped.startswith('# ') and not line_stripped.startswith('## '):
                title = line_stripped.lstrip('# ').strip()
                content_start = i + 1
                break

        # If no H1, use first short line
        if not title:
            for i, line in enumerate(lines):
                line_stripped = line.strip()
                if line_stripped and len(line_stripped) < 100:
                    title = line_stripped.strip('# *').strip()
                    content_start = i + 1
                    break

        # Fallback
        if not title:
            theme_titles = {
                "seca": "Skincare coreano para piel seca",
                "grasa": "Skincare coreano para piel grasa",
                "acne": "Productos coreanos para el acné",
                "manchas": "Productos coreanos para manchas oscuras",
                "hidratacion": "Los mejores hidratantes coreanos",
                "arrugas": "Skincare coreano anti-edad",
                "ceramida": "Ceramidas: los mejores productos coreanos",
            }
            title = theme_titles.get(theme, f"Reseña de skincare coreano — {theme}")

        # Truncate if too long
        if len(title) > 80:
            title = title[:77].rsplit(' ', 1)[0] + "..."

        content = '\n'.join(lines[content_start:]).strip()

        # Meta description
        plain_text = re.sub(r'[#*_\[\]()>]', '', content)
        plain_text = re.sub(r'\s+', ' ', plain_text).strip()
        meta_description = plain_text[:155].rsplit(' ', 1)[0] + "..."

        labels = self._generate_labels(post_type, theme)

        return BlogPost(
            title=title, content=content, meta_description=meta_description,
            labels=labels, post_type=post_type, theme=theme,
        )

    def _generate_labels(self, post_type: str, theme: str) -> list:
        """Blogspot 라벨(태그) 생성"""
        labels = ["K-beauty", "Skincare coreano"]

        type_labels = {
            "deep_review": "Reseña", "rutina": "Rutina",
            "top_picks": "Recomendaciones", "comparacion": "Comparativa",
            "guia": "Guía",
        }
        if post_type in type_labels:
            labels.append(type_labels[post_type])

        theme_labels = {
            "seca": "Piel seca", "grasa": "Piel grasa",
            "mixta": "Piel mixta", "sensible": "Piel sensible",
            "acne": "Acné", "manchas": "Manchas",
            "arrugas": "Anti-edad", "hidratacion": "Hidratación",
            "limpieza": "Limpieza", "serum": "Sérum", "crema": "Crema",
            "protector_solar": "Protector solar", "mascarilla": "Mascarilla",
            "acido_hialuronico": "Ácido hialurónico",
            "niacinamida": "Niacinamida", "retinol": "Retinol",
            "vitamina_c": "Vitamina C", "centella": "Centella asiática",
            "mucina_caracol": "Mucina de caracol",
        }
        if theme in theme_labels:
            labels.append(theme_labels[theme])

        return labels


if __name__ == "__main__":
    gen = ContentGenerator()
    print(f"✅ Claude ({gen.model}) 연결 성공")
