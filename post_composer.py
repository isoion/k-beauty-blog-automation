"""
Post Composer — HTML 조립

생성된 마크다운 글 + 이미지 URL + 어필리에이트 링크를 조합하여
Blogger에 발행할 최종 HTML을 생성합니다.
"""
import re
from dataclasses import dataclass, field


@dataclass
class ImageData:
    """포스트에 삽입할 이미지 데이터"""
    url: str
    alt_text: str
    caption: str = ""
    product_index: int = 0  # 몇 번째 제품의 이미지인지


@dataclass
class ComposedPost:
    """최종 조립된 포스트"""
    title: str
    html_content: str
    meta_description: str
    labels: list = field(default_factory=list)


class PostComposer:
    def __init__(self):
        # CSS styles for the blog post (inline for Blogger compatibility)
        self.styles = {
            "img_container": (
                "text-align: center; margin: 20px 0;"
            ),
            "img": (
                "max-width: 100%; height: auto; border-radius: 12px; "
                "box-shadow: 0 4px 12px rgba(0,0,0,0.1);"
            ),
            "caption": (
                "font-size: 0.85em; color: #777; margin-top: 8px; "
                "font-style: italic;"
            ),
            "cta_button": (
                "display: inline-block; background: linear-gradient(135deg, #E91E63, #FF5722); "
                "color: white; padding: 12px 28px; border-radius: 30px; "
                "text-decoration: none; font-weight: bold; font-size: 1em; "
                "margin: 15px 0; transition: transform 0.2s; "
                "box-shadow: 0 4px 15px rgba(233, 30, 99, 0.3);"
            ),
            "cta_container": (
                "text-align: center; margin: 25px 0;"
            ),
            "divider": (
                "border: none; border-top: 2px solid #f0e6ef; "
                "margin: 30px auto; width: 60%;"
            ),
            "pros_cons_container": (
                "background: #fafafa; border-radius: 12px; padding: 20px; "
                "margin: 15px 0;"
            ),
            "pro_item": "color: #4CAF50;",
            "con_item": "color: #FF5722;",
            "table": (
                "width: 100%; border-collapse: collapse; margin: 20px 0; "
                "font-size: 0.95em;"
            ),
            "th": (
                "background: linear-gradient(135deg, #E91E63, #FF5722); "
                "color: white; padding: 12px 15px; text-align: left;"
            ),
            "td": (
                "padding: 10px 15px; border-bottom: 1px solid #eee;"
            ),
            "disclaimer": (
                "font-size: 0.8em; color: #999; text-align: center; "
                "margin-top: 40px; padding-top: 20px; "
                "border-top: 1px solid #eee;"
            ),
        }

    def compose(self, blog_post, images_by_product: dict,
                affiliate_links: list) -> ComposedPost:
        """마크다운 글 + 이미지 + 링크 → 최종 HTML

        Args:
            blog_post: BlogPost (from content_generator)
            images_by_product: {product_index: [ImageData, ...]}
            affiliate_links: list of (product_name, url) tuples

        Returns:
            ComposedPost with final HTML
        """
        # Step 1: Convert markdown to HTML
        html = self._markdown_to_html(blog_post.content)

        # Step 2: Insert images at appropriate positions
        html = self._insert_images(html, images_by_product)

        # Step 3: Insert affiliate CTAs
        html = self._insert_affiliate_ctas(html, affiliate_links)

        # Step 4: Add footer and disclaimer
        html = self._add_footer(html)

        # Step 5: Wrap in post container
        html = self._wrap_post(html)

        return ComposedPost(
            title=blog_post.title,
            html_content=html,
            meta_description=blog_post.meta_description,
            labels=blog_post.labels,
        )

    def _markdown_to_html(self, markdown_text: str) -> str:
        """마크다운을 Blogger-compatible HTML로 변환"""
        html = markdown_text

        # Headers
        html = re.sub(r'^### (.+)$', r'<h3>\1</h3>', html, flags=re.MULTILINE)
        html = re.sub(r'^## (.+)$', r'<h2>\1</h2>', html, flags=re.MULTILINE)

        # Bold
        html = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', html)

        # Italic
        html = re.sub(r'\*(.+?)\*', r'<em>\1</em>', html)

        # Unordered lists
        lines = html.split('\n')
        result = []
        in_list = False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith('- '):
                if not in_list:
                    result.append('<ul>')
                    in_list = True
                result.append(f'  <li>{stripped[2:]}</li>')
            else:
                if in_list:
                    result.append('</ul>')
                    in_list = False
                # Paragraphs
                if stripped and not stripped.startswith('<'):
                    result.append(f'<p>{stripped}</p>')
                elif stripped:
                    result.append(stripped)
        if in_list:
            result.append('</ul>')

        html = '\n'.join(result)

        # Clean up empty paragraphs
        html = re.sub(r'<p>\s*</p>', '', html)

        # Tables (basic markdown table support)
        html = self._convert_tables(html)

        return html

    def _convert_tables(self, html: str) -> str:
        """마크다운 테이블을 HTML 테이블로 변환"""
        lines = html.split('\n')
        result = []
        i = 0

        while i < len(lines):
            line = lines[i].strip()

            # Detect table start (line with pipes)
            if '|' in line and not line.startswith('<'):
                # Remove wrapping <p> tags from table lines
                clean_line = re.sub(r'^<p>|</p>$', '', line).strip()

                if '|' in clean_line:
                    table_lines = [clean_line]
                    j = i + 1

                    while j < len(lines):
                        next_line = re.sub(r'^<p>|</p>$', '', lines[j].strip()).strip()
                        if '|' in next_line:
                            table_lines.append(next_line)
                            j += 1
                        else:
                            break

                    if len(table_lines) >= 2:
                        table_html = self._render_table(table_lines)
                        result.append(table_html)
                        i = j
                        continue

            result.append(lines[i])
            i += 1

        return '\n'.join(result)

    def _render_table(self, table_lines: list) -> str:
        """마크다운 테이블 라인을 HTML로 변환"""
        style_table = self.styles["table"]
        style_th = self.styles["th"]
        style_td = self.styles["td"]

        html_parts = [f'<table style="{style_table}">']

        for idx, line in enumerate(table_lines):
            cells = [c.strip() for c in line.strip('|').split('|')]

            # Skip separator line (---|---|---)
            if all(re.match(r'^[-:]+$', c) for c in cells):
                continue

            if idx == 0:
                # Header row
                html_parts.append('  <thead><tr>')
                for cell in cells:
                    html_parts.append(f'    <th style="{style_th}">{cell}</th>')
                html_parts.append('  </tr></thead>')
                html_parts.append('  <tbody>')
            else:
                # Data row
                bg = "background: #fff;" if idx % 2 == 0 else "background: #fafafa;"
                html_parts.append(f'  <tr style="{bg}">')
                for cell in cells:
                    html_parts.append(f'    <td style="{style_td}">{cell}</td>')
                html_parts.append('  </tr>')

        html_parts.append('  </tbody>')
        html_parts.append('</table>')

        return '\n'.join(html_parts)

    def _insert_images(self, html: str, images_by_product: dict) -> str:
        """H2 섹션 사이에 이미지 삽입"""
        if not images_by_product:
            return html

        # Flatten all images in order
        all_images: list[ImageData] = []
        for prod_idx in sorted(images_by_product.keys()):
            all_images.extend(images_by_product[prod_idx])

        if not all_images:
            return html

        # Split by H2 sections
        sections = re.split(r'(<h2>.*?</h2>)', html)

        if len(sections) <= 1:
            # No H2 found, insert hero image at top
            hero_html = self._image_html(all_images[0])
            return hero_html + '\n' + html

        # Insert hero image right after first H2
        result = []
        image_idx = 0
        h2_count = 0

        for section in sections:
            result.append(section)

            if section.strip().startswith('<h2>'):
                h2_count += 1

                # Insert image after this H2 section
                if image_idx < len(all_images):
                    # First h2 gets hero image, others get distributed images
                    result.append(self._image_html(all_images[image_idx]))
                    image_idx += 1

                    # For product-heavy sections, add a second image
                    if h2_count > 1 and image_idx < len(all_images):
                        # Add more images in later sections (every other H2)
                        if h2_count % 2 == 0 and image_idx < len(all_images):
                            pass  # Don't over-insert

        # If there are remaining images, insert before closing
        if image_idx < len(all_images):
            # Add up to 2 more remaining images before the end
            remaining = all_images[image_idx:image_idx + 2]
            for img in remaining:
                result.append(self._image_html(img))

        return '\n'.join(result)

    def _image_html(self, image: ImageData) -> str:
        """단일 이미지 HTML 생성"""
        style_container = self.styles["img_container"]
        style_img = self.styles["img"]
        style_caption = self.styles["caption"]

        html = f'<div style="{style_container}">'
        html += f'  <img src="{image.url}" alt="{image.alt_text}" style="{style_img}" loading="lazy" />'
        if image.caption:
            html += f'  <p style="{style_caption}">{image.caption}</p>'
        html += '</div>'

        return html

    def _insert_affiliate_ctas(self, html: str, affiliate_links: list) -> str:
        """어필리에이트 링크를 자연스러운 CTA로 삽입"""
        if not affiliate_links:
            return html

        style_cta = self.styles["cta_button"]
        style_container = self.styles["cta_container"]

        # CTA button text variations (rotate for naturalness)
        cta_texts = [
            "Ver precio en Olive Young →",
            "Comprar en Olive Young Global →",
            "Ver en Olive Young →",
            "Conseguirlo aquí →",
            "Ver disponibilidad →",
        ]

        # Insert a CTA after mentions of each product
        for i, (product_name, link) in enumerate(affiliate_links):
            if not link:
                continue

            cta_text = cta_texts[i % len(cta_texts)]

            cta_html = (
                f'<div style="{style_container}">'
                f'  <a href="{link}" target="_blank" rel="nofollow sponsored noopener" '
                f'style="{style_cta}">{cta_text}</a>'
                f'</div>'
            )

            # Try to insert after the product's section
            # Look for product name or brand in H2 tags
            brand = product_name.split(' ')[0] if product_name else ""

            # Find a good insertion point (after last paragraph mentioning the product)
            inserted = False
            if brand:
                # Insert before the next H2 or divider after product mention
                pattern = rf'(<h2>.*?{re.escape(brand)}.*?</h2>.*?)(<h2>|<hr|$)'
                match = re.search(pattern, html, re.DOTALL | re.IGNORECASE)
                if match:
                    insert_pos = match.end(1)
                    html = html[:insert_pos] + '\n' + cta_html + '\n' + html[insert_pos:]
                    inserted = True

            # Fallback: append CTA at the end
            if not inserted:
                # Insert before the footer/disclaimer if exists
                if '</div><!-- footer -->' in html:
                    html = html.replace('</div><!-- footer -->', cta_html + '\n</div><!-- footer -->')
                else:
                    html += '\n' + cta_html

        return html

    def _add_footer(self, html: str) -> str:
        """포스트 하단 면책조항 및 마무리"""
        style = self.styles["disclaimer"]
        divider = f'<hr style="{self.styles["divider"]}" />'

        footer = f"""
{divider}
<div style="{style}"><!-- footer -->
  <p>Este artículo refleja mi experiencia personal con los productos mencionados. 
  Los resultados pueden variar según tu tipo de piel. 
  Algunos enlaces pueden dirigirte a tiendas donde puedo recibir una pequeña comisión 
  sin costo adicional para ti, lo cual me ayuda a seguir creando contenido de calidad. ¡Gracias por tu apoyo! 💕</p>
</div>
"""
        return html + footer

    def _wrap_post(self, html: str) -> str:
        """전체 포스트를 컨테이너로 감싸기"""
        return f"""<div style="max-width: 750px; margin: 0 auto; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; line-height: 1.8; color: #333;">
{html}
</div>"""


if __name__ == "__main__":
    print("PostComposer — run from main.py")
