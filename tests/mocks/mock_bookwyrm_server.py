"""
Mock BookWyrm server for testing.

Simulates BookWyrm's Django form-based authentication including:
- CSRF token handling
- Session cookie management
- Login flow (GET /login, POST /login)
- Session expiration
- CSRF validation
"""

from http.cookies import SimpleCookie

from aiohttp import ClientSession
from aioresponses import aioresponses
from yarl import URL


class MockBookWyrmServer:
    """
    Mock BookWyrm server for testing session authentication.

    Uses aioresponses to mock HTTP requests to BookWyrm endpoints.
    Simulates Django's CSRF protection and session management.
    """

    def __init__(self, domain: str = "bookwyrm.example.com"):
        """
        Initialize mock BookWyrm server.

        Args:
            domain: BookWyrm domain to mock
        """
        self.domain = domain
        self.base_url = f"https://{domain}"
        self.valid_username = "testuser"
        self.valid_password = "testpass123"
        self.csrf_token = "mock-csrf-token-12345"
        self.session_cookie = "mock-session-id-67890"
        self.session_expired = False

    def setup_mock_responses(self, mock_aiohttp: aioresponses) -> None:
        """
        Setup mock responses for BookWyrm endpoints.

        Args:
            mock_aiohttp: aioresponses instance to configure
        """
        # Mock GET /login - returns login page with CSRF token (allow repeated calls)
        mock_aiohttp.get(
            f"{self.base_url}/login",
            status=200,
            body=self._get_login_page_html(),
            headers={"Set-Cookie": f"csrftoken={self.csrf_token}; Path=/; HttpOnly"},
            repeat=True,
        )

        # Mock POST /login - validate credentials and return session (allow repeated calls)
        # Success case for valid credentials
        mock_aiohttp.post(
            f"{self.base_url}/login",
            status=302,
            headers={
                "Location": f"{self.base_url}/",
                "Set-Cookie": f"sessionid={self.session_cookie}; Path=/; HttpOnly",
            },
            repeat=True,
        )

        # Mock GET / (home page) - check authentication
        mock_aiohttp.get(
            f"{self.base_url}/",
            status=200,
            body="<html><body>Welcome to BookWyrm</body></html>",
        )

    def setup_invalid_credentials(self, mock_aiohttp: aioresponses) -> None:
        """
        Setup mock responses for invalid login credentials.

        Args:
            mock_aiohttp: aioresponses instance to configure
        """
        # Mock GET /login
        mock_aiohttp.get(
            f"{self.base_url}/login",
            status=200,
            body=self._get_login_page_html(),
            headers={"Set-Cookie": f"csrftoken={self.csrf_token}; Path=/; HttpOnly"},
        )

        # Mock POST /login - return 200 with error (no redirect)
        mock_aiohttp.post(
            f"{self.base_url}/login",
            status=200,
            body=self._get_login_error_html(),
        )

    def setup_expired_session(self, mock_aiohttp: aioresponses) -> None:
        """
        Setup mock responses for expired session scenario.

        Args:
            mock_aiohttp: aioresponses instance to configure
        """
        self.session_expired = True

        # Mock GET / - redirect to login if session expired
        mock_aiohttp.get(
            f"{self.base_url}/",
            status=302,
            headers={"Location": f"{self.base_url}/login"},
        )

    def setup_csrf_validation_failure(self, mock_aiohttp: aioresponses) -> None:
        """
        Setup mock responses for CSRF validation failure.

        Args:
            mock_aiohttp: aioresponses instance to configure
        """
        # Mock GET /login
        mock_aiohttp.get(
            f"{self.base_url}/login",
            status=200,
            body=self._get_login_page_html(),
            headers={"Set-Cookie": f"csrftoken={self.csrf_token}; Path=/; HttpOnly"},
        )

        # Mock POST /login - return 403 Forbidden (CSRF failure)
        mock_aiohttp.post(
            f"{self.base_url}/login",
            status=403,
            body="<html><body>CSRF verification failed</body></html>",
        )

    def setup_no_csrf_in_cookies(self, mock_aiohttp: aioresponses) -> None:
        """
        Setup mock response with CSRF only in HTML (not cookies).

        Args:
            mock_aiohttp: aioresponses instance to configure
        """
        # Mock GET /login without CSRF in cookies (only in HTML)
        mock_aiohttp.get(
            f"{self.base_url}/login",
            status=200,
            body=self._get_login_page_html(),
            # No Set-Cookie header
        )

        # Mock POST /login for fallback test
        mock_aiohttp.post(
            f"{self.base_url}/login",
            status=302,
            headers={
                "Location": f"{self.base_url}/",
                "Set-Cookie": f"sessionid={self.session_cookie}; Path=/; HttpOnly",
            },
        )

    def setup_no_csrf_token(self, mock_aiohttp: aioresponses) -> None:
        """
        Setup mock response with no CSRF token at all.

        Args:
            mock_aiohttp: aioresponses instance to configure
        """
        # Mock GET /login with no CSRF token in HTML or cookies
        mock_aiohttp.get(
            f"{self.base_url}/login",
            status=200,
            body="<html><body><form><input name='username'/></form></body></html>",
        )

    def _get_login_page_html(self) -> str:
        """
        Generate mock login page HTML with CSRF token.

        Returns:
            HTML string containing login form with CSRF token
        """
        return f"""
        <!DOCTYPE html>
        <html>
        <head><title>Login - BookWyrm</title></head>
        <body>
            <h1>Login</h1>
            <form method="POST" action="/login">
                <input type="hidden" name="csrfmiddlewaretoken" value="{self.csrf_token}" />
                <input type="text" name="username" placeholder="Username" />
                <input type="password" name="password" placeholder="Password" />
                <button type="submit">Login</button>
            </form>
        </body>
        </html>
        """

    def _get_login_error_html(self) -> str:
        """
        Generate mock login error page HTML.

        Returns:
            HTML string containing login error message
        """
        return """
        <!DOCTYPE html>
        <html>
        <head><title>Login Failed - BookWyrm</title></head>
        <body>
            <h1>Login Failed</h1>
            <p class="error">Invalid username or password</p>
            <form method="POST" action="/login">
                <input type="hidden" name="csrfmiddlewaretoken" value="mock-csrf-token-12345" />
                <input type="text" name="username" placeholder="Username" />
                <input type="password" name="password" placeholder="Password" />
                <button type="submit">Login</button>
            </form>
        </body>
        </html>
        """

    def inject_cookies_into_session(self, session: ClientSession) -> None:
        """
        Inject mock cookies into an aiohttp ClientSession.

        This is needed because aioresponses doesn't automatically populate
        the cookie jar from Set-Cookie headers in mock responses.

        Args:
            session: aiohttp ClientSession to inject cookies into
        """
        cookie_obj = SimpleCookie()
        cookie_obj["csrftoken"] = self.csrf_token
        cookie_obj["sessionid"] = self.session_cookie

        # Set cookie attributes
        for name in ["csrftoken", "sessionid"]:
            cookie_obj[name]["path"] = "/"
            cookie_obj[name]["domain"] = self.domain

        # Inject into session's cookie jar
        session.cookie_jar.update_cookies(cookie_obj, response_url=URL(self.base_url))


def create_mock_server(domain: str = "bookwyrm.example.com") -> MockBookWyrmServer:
    """
    Create a mock BookWyrm server instance.

    Args:
        domain: BookWyrm domain to mock

    Returns:
        MockBookWyrmServer instance
    """
    return MockBookWyrmServer(domain=domain)
