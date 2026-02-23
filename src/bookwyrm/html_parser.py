"""HTML parsing utilities for BookWyrm form handling."""

import logging
import re
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

logger = logging.getLogger(__name__)


def parse_confirm_form(html: str) -> dict[str, Any]:
    """
    Parse the confirm page form to extract action URL and all form fields.

    Args:
        html: HTML content of the confirm page.

    Returns:
        Dictionary with 'action' (form action URL) and 'fields' (dict of all form inputs).
    """
    soup = BeautifulSoup(html, "lxml")

    # Find the main book edit form (it should have the data-book attribute or be
    # the form with create/edit action)
    form = soup.find("form", {"data-book": True})
    if not form:
        # Fallback: find any form with action containing 'create-book' or 'edit-book'
        form = soup.find("form", {"action": re.compile(r"(create-book|edit-book)")})
    if not form:
        logger.warning("Could not find confirm form in HTML")
        return {"action": None, "fields": {}}

    # Extract action URL (may or may not have trailing slash)
    if not isinstance(form, Tag):
        logger.warning("Found form is not a Tag element")
        return {"action": None, "fields": {}}

    action = form.get("action", "")
    # Normalize: ensure it starts with / but handle various formats
    if action and isinstance(action, str) and not action.startswith("http"):
        action = action.lstrip("/")
        action = f"/{action}"
    logger.debug(f"Parsed form action: {action}")

    # Extract all input fields (hidden and visible)
    fields: dict[str, str] = {}
    for input_tag in form.find_all("input"):
        if not isinstance(input_tag, Tag):
            continue
        name = input_tag.get("name")
        value = input_tag.get("value", "")
        if name and isinstance(name, str):
            fields[name] = value if isinstance(value, str) else ""

    # Extract all select fields (for dropdown selections)
    for select_tag in form.find_all("select"):
        if not isinstance(select_tag, Tag):
            continue
        name = select_tag.get("name")
        if name and isinstance(name, str):
            # Get the selected option value
            selected = select_tag.find("option", {"selected": True})
            if selected and isinstance(selected, Tag):
                value = selected.get("value", "")
                fields[name] = value if isinstance(value, str) else ""
            else:
                # Use first option if nothing selected
                first_option = select_tag.find("option")
                if first_option and isinstance(first_option, Tag):
                    value = first_option.get("value", "")
                    fields[name] = value if isinstance(value, str) else ""

    # Extract textarea fields
    for textarea in form.find_all("textarea"):
        if not isinstance(textarea, Tag):
            continue
        name = textarea.get("name")
        if name and isinstance(name, str):
            fields[name] = textarea.get_text(strip=True)

    logger.debug(f"Parsed {len(fields)} form fields")
    logger.debug(f"Form fields: {list(fields.keys())}")

    return {"action": action, "fields": fields}


def extract_form_errors(html: str) -> list[str]:
    """
    Extract Django form validation errors from HTML response.

    Args:
        html: HTML content containing potential form errors.

    Returns:
        List of error messages found in the HTML.
    """
    soup = BeautifulSoup(html, "lxml")
    errors: list[str] = []

    # Helper to check if an element is hidden
    def is_hidden(elem: Tag | None) -> bool:
        if elem is None:
            return False
        classes = elem.get("class", [])
        if isinstance(classes, list):
            return "is-hidden" in classes or "hidden" in classes
        return "is-hidden" in str(classes) or "hidden" in str(classes)

    # Look for common Django error patterns
    # 1. Field-specific errors (usually in <ul class="errorlist">)
    for error_list in soup.find_all("ul", class_="errorlist"):
        if is_hidden(error_list):
            continue
        for li in error_list.find_all("li"):
            error_text = li.get_text(strip=True)
            if error_text:
                errors.append(error_text)

    # 2. Non-field errors (usually in .errorlist.nonfield)
    for error_div in soup.find_all("div", class_="errorlist"):
        if is_hidden(error_div):
            continue
        error_text = error_div.get_text(strip=True)
        if error_text:
            errors.append(error_text)

    # 3. Generic error messages in .messages or .alert (skip hidden placeholders)
    for message in soup.find_all(
        ["div", "p"], class_=re.compile(r"(error|alert|message)")
    ):
        if not isinstance(message, Tag):
            continue
        if is_hidden(message):
            continue
        error_text = message.get_text(strip=True)
        if error_text and "error" in error_text.lower():
            errors.append(error_text)

    return errors


def extract_csrf_from_html(html: str) -> str | None:
    """
    Extract CSRF token from Django form HTML.

    Args:
        html: HTML content containing a Django form with CSRF token.

    Returns:
        The CSRF token string if found, None otherwise.
    """
    match = re.search(
        r'name=["\']csrfmiddlewaretoken["\']\s+value=["\']([^"\']+)["\']',
        html,
        flags=re.IGNORECASE,
    )
    if match:
        return match.group(1)
    return None


def extract_redirect_location(headers: Any) -> str | None:
    """
    Extract redirect location from standard and htmx headers.

    Args:
        headers: HTTP response headers object with a get() method.

    Returns:
        The redirect location URL if found, None otherwise.
    """
    get_header = getattr(headers, "get", None)
    if not callable(get_header):
        return None
    location = (
        get_header("Location") or get_header("HX-Redirect") or get_header("X-Redirect")
    )
    return location if isinstance(location, str) else None


def extract_book_id_from_location(location: str | None) -> int | None:
    """
    Extract book ID from a redirect location URL.

    Args:
        location: Redirect URL that may contain /book/<id> pattern.

    Returns:
        The extracted book ID as integer if found, None otherwise.
    """
    if not location:
        return None
    match = re.search(r"/book/(\d+)", location)
    if match:
        return int(match.group(1))
    return None


def extract_book_id_from_html(html: str) -> int | None:
    """
    Extract a created book ID from HTML response body.

    Args:
        html: HTML content that may contain a /book/<id> link.

    Returns:
        The extracted book ID as integer if found, None otherwise.
    """
    match = re.search(r"/book/(\d+)", html)
    if match:
        return int(match.group(1))
    return None


def make_absolute_url(base_url: str, location: str) -> str:
    """
    Convert a redirect location to an absolute URL with safety checks.

    Args:
        base_url: The base URL of the BookWyrm instance.
        location: The redirect location (relative or absolute).

    Returns:
        The absolute URL.

    Raises:
        ValueError: If the redirect scheme is invalid or host is unsafe.
    """
    absolute = urljoin(f"{base_url}/", location)
    parsed_target = urlparse(absolute)
    parsed_base = urlparse(base_url)

    if parsed_target.scheme not in {"http", "https"}:
        raise ValueError("Invalid redirect scheme in create-book flow")

    if parsed_target.hostname != parsed_base.hostname:
        raise ValueError("Unsafe redirect host in create-book flow")

    return absolute
