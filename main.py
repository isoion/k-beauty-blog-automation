#!/usr/bin/env python3
"""
K-Beauty Blog Automation — Main Entry Point

사용법:
    python main.py --setup              # 초기 설정
    python main.py --stats              # 제품 통계
    python main.py --generate           # 포스트 1개 생성 (초안)
    python main.py --generate --publish # 생성 + 즉시 발행
    python main.py --batch-submit N     # N개 일괄 제출 (Batch API — 50% 할인)
    python main.py --batch-status ID    # 배치 상태 확인
    python main.py --batch-publish ID   # 배치 결과 → 초안 발행
    python main.py --drafts             # 초안 목록
    python main.py --publish-draft ID   # 특정 초안 발행
"""
import argparse
import time

from config import IMAGES_PER_PRODUCT


def cmd_setup():
    """초기 설정: API 연결 확인 및 Blog ID 검색"""
    print("\n🔧 K-Beauty Blog Automation — 초기 설정")
    print("=" * 50)

    # 1. Check Claude API
    print("\n1️⃣ Claude API 확인...")
    try:
        from content_generator import ContentGenerator
        gen = ContentGenerator()
        print("  ✅ Claude API 연결 성공")
    except Exception as e:
        print(f"  ❌ Claude API 실패: {e}")

    # 2. Check ImgBB API
    print("\n2️⃣ ImgBB API 확인...")
    from config import IMGBB_API_KEY
    if IMGBB_API_KEY:
        print(f"  ✅ ImgBB API 키 설정됨")
    else:
        print("  ❌ IMGBB_API_KEY가 설정되지 않았습니다.")

    # 3. Check Blogger API
    print("\n3️⃣ Blogger API 인증...")
    try:
        from blogger_publisher import BloggerPublisher
        publisher = BloggerPublisher()
        publisher.authenticate()
        blog_id = publisher.get_blog_id()
        print(f"  ✅ Blog ID: {blog_id}")
    except Exception as e:
        print(f"  ❌ Blogger API 실패: {e}")

    # 4. Load products
    print("\n4️⃣ 제품 데이터 확인...")
    try:
        from content_planner import ContentPlanner
        planner = ContentPlanner()
        planner.load_products()
        planner.print_stats()
    except Exception as e:
        print(f"  ❌ 제품 로드 실패: {e}")

    print("\n" + "=" * 50)
    print("✅ 설정 완료!")


def cmd_stats():
    """제품 통계 출력"""
    from content_planner import ContentPlanner
    planner = ContentPlanner()
    planner.load_products()
    planner.print_stats()


def cmd_plan():
    """다음 포스트 계획 생성"""
    from content_planner import ContentPlanner
    planner = ContentPlanner()
    planner.load_products()

    plan = planner.get_next_post()
    if plan:
        print(f"\n📋 다음 포스트 계획:")
        print(f"  유형: {plan.post_type}")
        print(f"  주제: {plan.theme}")
        print(f"  힌트: {plan.title_hint}")
        print(f"  발행 예정일: {plan.scheduled_date}")
        print(f"  제품 수: {len(plan.products)}")
        for p in plan.products:
            print(f"    • {p.brand} — {p.name}")


def cmd_generate(publish: bool = False):
    """포스트 1개 실시간 생성"""
    from content_planner import ContentPlanner
    from content_generator import ContentGenerator
    from image_processor import ImageProcessor
    from image_uploader import ImageUploader
    from post_composer import PostComposer, ImageData
    from blogger_publisher import BloggerPublisher

    print("\n🚀 K-Beauty Blog Post Generator")
    print("=" * 50)

    planner = ContentPlanner()
    planner.load_products()

    generator = ContentGenerator()
    img_processor = ImageProcessor()
    img_uploader = ImageUploader()
    composer = PostComposer()
    publisher = BloggerPublisher()
    publisher.authenticate()
    publisher.get_blog_id()

    # Step 1: Plan
    print("\n📋 Step 1: 포스트 계획 생성...")
    plan = planner.get_next_post()
    if not plan:
        print("⚠️ 더 이상 생성할 포스트가 없습니다.")
        return

    print(f"  유형: {plan.post_type} | 주제: {plan.theme}")
    print(f"  제품: {len(plan.products)}개")

    # Step 2: Generate with Claude
    print("\n✍️ Step 2: AI 글 생성...")
    blog_post = generator.generate_post(plan.post_type, plan.products, plan.theme)
    print(f"  제목: {blog_post.title}")
    print(f"  라벨: {', '.join(blog_post.labels)}")

    # Step 3-5: Images, Compose, Publish
    _process_and_publish(blog_post, plan, img_processor, img_uploader,
                         composer, publisher, planner, publish)


def cmd_batch_submit(count: int):
    """N개 포스트를 Batch API로 일괄 제출 (50% 할인)"""
    from content_planner import ContentPlanner
    from content_generator import ContentGenerator

    print("\n📦 K-Beauty Batch Post Generator (50% 할인)")
    print("=" * 50)

    planner = ContentPlanner()
    planner.load_products()
    generator = ContentGenerator()

    # Generate plans
    plans = []
    for i in range(count):
        plan = planner.get_next_post()
        if not plan:
            print(f"⚠️ {i}개까지만 계획 생성 가능")
            break
        plans.append(plan)
        print(f"  {i+1}. [{plan.post_type}] {plan.theme} — {len(plan.products)}개 제품")

    if not plans:
        print("⚠️ 계획할 포스트가 없습니다.")
        return

    # Submit batch
    batch_id = generator.create_batch(plans)
    print(f"\n💡 팁: 결과는 보통 5-30분 내에 완료됩니다.")
    print(f"   확인: python main.py --batch-status {batch_id}")
    print(f"   발행: python main.py --batch-publish {batch_id}")


def cmd_batch_status(batch_id: str):
    """배치 상태 확인"""
    from content_generator import ContentGenerator
    generator = ContentGenerator()
    generator.check_batch(batch_id)


def cmd_batch_publish(batch_id: str, wait: bool = True):
    """배치 결과를 가져와 이미지 처리 후 초안으로 발행"""
    from content_planner import ContentPlanner
    from content_generator import ContentGenerator
    from image_processor import ImageProcessor
    from image_uploader import ImageUploader
    from post_composer import PostComposer, ImageData
    from blogger_publisher import BloggerPublisher
    import json
    from pathlib import Path

    print("\n📬 Batch 결과 처리 및 발행")
    print("=" * 50)

    generator = ContentGenerator()

    # Wait for batch if not done
    if wait:
        status = generator.check_batch(batch_id)
        if status["status"] != "ended":
            print("\n⏳ Batch가 아직 진행 중입니다. 완료까지 대기합니다...")
            if not generator.wait_for_batch(batch_id):
                print("❌ Batch 완료 실패")
                return

    # Get results
    print("\n📥 결과 수집 중...")
    blog_posts = generator.get_batch_results(batch_id)

    if not blog_posts:
        print("⚠️ 성공한 포스트가 없습니다.")
        return

    # Load metadata for product info
    meta_path = generator.batch_cache_dir / f"{batch_id}.json"
    meta = json.loads(meta_path.read_text())
    metadata_list = meta["metadata"]

    # Initialize components
    planner = ContentPlanner()
    planner.load_products()
    img_processor = ImageProcessor()
    img_uploader = ImageUploader()
    composer = PostComposer()
    publisher = BloggerPublisher()
    publisher.authenticate()
    publisher.get_blog_id()

    # Process each post
    success_count = 0
    for i, blog_post in enumerate(blog_posts):
        print(f"\n{'─' * 40}")
        print(f"📝 포스트 {i+1}/{len(blog_posts)}: {blog_post.title[:50]}")
        print(f"{'─' * 40}")

        # Get plan metadata
        plan_meta = blog_post._plan_meta if hasattr(blog_post, '_plan_meta') else {}

        # Rebuild products for image processing
        products_meta = plan_meta.get("products", [])

        # Find matching products from planner
        matching_products = []
        for pm in products_meta:
            for prod in planner.products:
                if prod.brand == pm["brand"] and prod.name == pm["name"]:
                    matching_products.append(prod)
                    break

        # Create a simple plan-like object
        class FakePlan:
            pass
        fake_plan = FakePlan()
        fake_plan.products = matching_products
        fake_plan.post_type = blog_post.post_type
        fake_plan.id = plan_meta.get("plan_id", i)

        try:
            _process_and_publish(blog_post, fake_plan, img_processor,
                                 img_uploader, composer, publisher, planner, False)
            success_count += 1
        except Exception as e:
            print(f"  ❌ 처리 실패: {e}")

        # Brief delay between posts
        if i < len(blog_posts) - 1:
            time.sleep(2)

    print(f"\n{'=' * 50}")
    print(f"🎉 총 {success_count}/{len(blog_posts)}개 포스트 초안 저장 완료!")


def _process_and_publish(blog_post, plan, img_processor, img_uploader,
                         composer, publisher, planner, publish):
    """공통: 이미지 처리 + HTML 조립 + Blogger 발행"""
    from post_composer import ImageData

    # Step 3: Process and upload images
    print("\n🖼️ 이미지 처리 및 업로드...")
    images_by_product = {}
    affiliate_links = []

    for prod_idx, product in enumerate(plan.products):
        print(f"  📦 {product.brand} — {product.name}")
        affiliate_links.append((product.name, getattr(product, 'affiliate_link', '')))

        image_folder = getattr(product, 'image_folder', None)
        if not image_folder:
            continue

        max_imgs = IMAGES_PER_PRODUCT.get(plan.post_type, 3)
        processed = img_processor.process_for_post(
            product.brand, product.name,
            image_folder, plan.post_type,
            max_images=max_imgs,
        )

        if not processed:
            continue

        print(f"    ☁️ {len(processed)}장 업로드 중...")
        image_data_list = []
        for img_info in processed:
            try:
                url = img_uploader.upload_image(
                    img_info["processed_path"],
                    img_info["seo_filename"],
                )
                image_data_list.append(ImageData(
                    url=url,
                    alt_text=img_info["alt_text"],
                    product_index=prod_idx,
                ))
                time.sleep(0.3)
            except Exception as e:
                print(f"    ⚠️ 업로드 실패: {e}")

        images_by_product[prod_idx] = image_data_list

    # Step 4: Compose HTML
    print("\n📄 HTML 조립...")
    composed = composer.compose(blog_post, images_by_product, affiliate_links)
    print(f"  길이: {len(composed.html_content)} chars")

    # Step 5: Publish
    as_draft = not publish
    emoji = "📝" if as_draft else "🚀"
    print(f"\n{emoji} Blogger에 {'초안 저장' if as_draft else '발행'}...")

    response = publisher.publish_post(
        title=composed.title,
        html_content=composed.html_content,
        labels=composed.labels,
        as_draft=as_draft,
    )

    if hasattr(plan, 'id'):
        planner.mark_as_published(plan.id, blogger_url=response.get("url", ""))

    print(f"  ✅ 완료!")


def cmd_drafts():
    """초안 목록 보기"""
    from blogger_publisher import BloggerPublisher
    publisher = BloggerPublisher()
    publisher.authenticate()
    publisher.get_blog_id()
    publisher.get_draft_posts()


def cmd_publish_draft(post_id: str):
    """특정 초안 발행"""
    from blogger_publisher import BloggerPublisher
    publisher = BloggerPublisher()
    publisher.authenticate()
    publisher.get_blog_id()
    publisher.publish_draft(post_id)


def main():
    parser = argparse.ArgumentParser(
        description="K-Beauty Blog Automation — Borita Review",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
예시:
  python main.py --setup                  초기 설정
  python main.py --stats                  제품 통계
  python main.py --generate               포스트 1개 생성 (초안)
  python main.py --generate --publish     생성 + 즉시 발행
  python main.py --batch-submit 10        10개 일괄 제출 (50% 할인!)
  python main.py --batch-status BATCH_ID  배치 상태 확인
  python main.py --batch-publish BATCH_ID 배치 결과 발행
  python main.py --drafts                 초안 목록
  python main.py --publish-draft POST_ID  초안 발행
        """,
    )

    parser.add_argument("--setup", action="store_true", help="초기 설정")
    parser.add_argument("--stats", action="store_true", help="제품 통계")
    parser.add_argument("--plan", action="store_true", help="다음 포스트 계획")
    parser.add_argument("--generate", action="store_true", help="포스트 1개 생성")
    parser.add_argument("--publish", action="store_true", help="--generate와 함께: 즉시 발행")
    parser.add_argument("--batch-submit", type=int, metavar="N",
                        help="N개 포스트 Batch API로 제출 (50%% 할인)")
    parser.add_argument("--batch-status", type=str, metavar="ID",
                        help="배치 상태 확인")
    parser.add_argument("--batch-publish", type=str, metavar="ID",
                        help="배치 결과 → 초안 발행")
    parser.add_argument("--drafts", action="store_true", help="초안 목록")
    parser.add_argument("--publish-draft", type=str, metavar="ID",
                        help="초안 발행")

    args = parser.parse_args()

    if args.setup:
        cmd_setup()
    elif args.stats:
        cmd_stats()
    elif args.plan:
        cmd_plan()
    elif args.generate:
        cmd_generate(publish=args.publish)
    elif args.batch_submit:
        cmd_batch_submit(args.batch_submit)
    elif args.batch_status:
        cmd_batch_status(args.batch_status)
    elif args.batch_publish:
        cmd_batch_publish(args.batch_publish)
    elif args.drafts:
        cmd_drafts()
    elif args.publish_draft:
        cmd_publish_draft(args.publish_draft)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
