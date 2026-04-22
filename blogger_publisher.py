"""
Blogger Publisher — Google Blogger API v3 연동

OAuth 2.0 인증, Blog ID 자동 검색, 포스트 발행/초안 저장을 처리합니다.
"""
import json
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from config import GOOGLE_OAUTH_JSON, GOOGLE_TOKEN_JSON, BLOG_URL, DATA_DIR


# Blogger API scope
SCOPES = ["https://www.googleapis.com/auth/blogger"]


class BloggerPublisher:
    def __init__(self):
        self.credentials = None
        self.service = None
        self.blog_id = None
        self._blog_id_cache = DATA_DIR / "blog_id.txt"
        DATA_DIR.mkdir(parents=True, exist_ok=True)

    def authenticate(self):
        """Google OAuth 2.0 인증

        최초 실행 시 브라우저에서 Google 계정 인증을 요청합니다.
        이후에는 저장된 토큰을 재사용합니다.
        """
        creds = None

        # Load existing token
        if GOOGLE_TOKEN_JSON.exists():
            creds = Credentials.from_authorized_user_file(
                str(GOOGLE_TOKEN_JSON), SCOPES
            )

        # Refresh or get new token
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                print("  🔄 토큰 갱신 중...")
                creds.refresh(Request())
            else:
                if not GOOGLE_OAUTH_JSON.exists():
                    raise FileNotFoundError(
                        f"OAuth 자격증명 파일이 없습니다: {GOOGLE_OAUTH_JSON}\n"
                        f"Google Cloud Console에서 다운로드하세요."
                    )
                print("  🌐 브라우저에서 Google 계정 인증을 요청합니다...")
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(GOOGLE_OAUTH_JSON), SCOPES
                )
                creds = flow.run_local_server(port=0)

            # Save token for future use
            GOOGLE_TOKEN_JSON.parent.mkdir(parents=True, exist_ok=True)
            with open(GOOGLE_TOKEN_JSON, "w") as token_file:
                token_file.write(creds.to_json())
            print("  ✅ 인증 토큰 저장 완료")

        self.credentials = creds
        self.service = build("blogger", "v3", credentials=creds)
        print("  ✅ Blogger API 연결 완료")

    def get_blog_id(self) -> str:
        """Blog ID 조회 (URL 또는 캐시에서)"""
        # Check cache first
        if self._blog_id_cache.exists():
            self.blog_id = self._blog_id_cache.read_text().strip()
            print(f"  📋 Blog ID (캐시): {self.blog_id}")
            return self.blog_id

        if not self.service:
            self.authenticate()

        try:
            # Try to get by URL
            response = self.service.blogs().getByUrl(url=BLOG_URL).execute()
            self.blog_id = response["id"]

            # Cache for future use
            self._blog_id_cache.write_text(self.blog_id)
            print(f"  ✅ Blog ID 발견: {self.blog_id}")
            print(f"  📝 블로그 이름: {response.get('name', 'N/A')}")
            return self.blog_id

        except Exception as e:
            print(f"  ⚠️ URL로 Blog ID 검색 실패: {e}")
            print("  🔍 사용자 블로그 목록에서 검색 중...")

            try:
                response = self.service.blogs().listByUser(userId="self").execute()
                blogs = response.get("items", [])

                if not blogs:
                    raise Exception("등록된 블로그가 없습니다.")

                print(f"\n  발견된 블로그 ({len(blogs)}개):")
                for i, blog in enumerate(blogs):
                    print(f"    {i+1}. {blog['name']} — {blog['url']} (ID: {blog['id']})")

                # Use the first blog (or match by URL)
                for blog in blogs:
                    if "boritareview" in blog["url"].lower():
                        self.blog_id = blog["id"]
                        break
                else:
                    self.blog_id = blogs[0]["id"]

                self._blog_id_cache.write_text(self.blog_id)
                print(f"\n  ✅ Blog ID 저장: {self.blog_id}")
                return self.blog_id

            except Exception as e2:
                raise Exception(f"Blog ID를 찾을 수 없습니다: {e2}")

    def publish_post(self, title: str, html_content: str,
                     labels: list = None, as_draft: bool = True) -> dict:
        """포스트 발행 또는 초안 저장

        Args:
            title: 포스트 제목
            html_content: HTML 본문
            labels: 태그/라벨 리스트
            as_draft: True면 초안 저장, False면 즉시 발행

        Returns:
            Blogger API 응답 (post ID, URL 포함)
        """
        if not self.service:
            self.authenticate()

        if not self.blog_id:
            self.get_blog_id()

        post_body = {
            "kind": "blogger#post",
            "title": title,
            "content": html_content,
        }

        if labels:
            post_body["labels"] = labels

        try:
            request = self.service.posts().insert(
                blogId=self.blog_id,
                body=post_body,
                isDraft=as_draft,
            )
            response = request.execute()

            status = "초안" if as_draft else "발행 완료"
            post_url = response.get("url", "N/A")
            post_id = response.get("id", "N/A")

            print(f"  {'📝' if as_draft else '🚀'} {status}!")
            print(f"    ID: {post_id}")
            print(f"    제목: {title}")
            if not as_draft and post_url != "N/A":
                print(f"    URL: {post_url}")

            return response

        except Exception as e:
            print(f"  ❌ 발행 실패: {e}")
            raise

    def list_recent_posts(self, count: int = 10) -> list:
        """최근 발행된 포스트 목록"""
        if not self.service:
            self.authenticate()
        if not self.blog_id:
            self.get_blog_id()

        try:
            response = self.service.posts().list(
                blogId=self.blog_id,
                maxResults=count,
                status="live",
            ).execute()

            posts = response.get("items", [])
            print(f"\n📋 최근 포스트 ({len(posts)}개):")
            for post in posts:
                print(f"  • {post['title']}")
                print(f"    {post.get('url', 'N/A')}")
                print(f"    발행: {post.get('published', 'N/A')}")
                print()

            return posts

        except Exception as e:
            print(f"  ❌ 포스트 목록 조회 실패: {e}")
            return []

    def get_draft_posts(self) -> list:
        """초안 목록 조회"""
        if not self.service:
            self.authenticate()
        if not self.blog_id:
            self.get_blog_id()

        try:
            response = self.service.posts().list(
                blogId=self.blog_id,
                maxResults=50,
                status="draft",
            ).execute()

            drafts = response.get("items", [])
            print(f"\n📝 초안 ({len(drafts)}개):")
            for draft in drafts:
                print(f"  • {draft['title']} (ID: {draft['id']})")

            return drafts

        except Exception as e:
            print(f"  ❌ 초안 목록 조회 실패: {e}")
            return []

    def publish_draft(self, post_id: str) -> dict:
        """초안을 발행 상태로 변경"""
        if not self.service:
            self.authenticate()
        if not self.blog_id:
            self.get_blog_id()

        try:
            response = self.service.posts().publish(
                blogId=self.blog_id,
                postId=post_id,
            ).execute()
            print(f"  🚀 초안 발행 완료: {response.get('title', 'N/A')}")
            print(f"    URL: {response.get('url', 'N/A')}")
            return response
        except Exception as e:
            print(f"  ❌ 초안 발행 실패: {e}")
            raise


if __name__ == "__main__":
    publisher = BloggerPublisher()
    publisher.authenticate()
    publisher.get_blog_id()
