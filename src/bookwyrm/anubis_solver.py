"""
Anubis Proof-of-Work solver for bypassing bot protection.

Implements SHA256-based hashcash proof-of-work to solve Anubis challenges
without requiring JavaScript execution.

Based on research from:
- https://github.com/sleeyax/anubis-solver
- https://github.com/eternal-flame-AD/pow-buster
"""

import hashlib
import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)


class AnubisChallenge:
    """Represents an Anubis proof-of-work challenge."""

    def __init__(self, challenge_data: dict):
        """
        Initialize challenge from Anubis challenge JSON.

        Args:
            challenge_data: Challenge data from Anubis page
        """
        self.challenge_id = challenge_data["challenge"]["id"]
        self.random_data = challenge_data["challenge"]["randomData"]
        self.difficulty = challenge_data["challenge"]["difficulty"]
        self.method = challenge_data["challenge"]["method"]
        self.issued_at = challenge_data["challenge"]["issuedAt"]

        logger.debug(
            f"Loaded Anubis challenge: ID={self.challenge_id}, "
            f"difficulty={self.difficulty}, method={self.method}"
        )


class AnubisSolver:
    """Solves Anubis proof-of-work challenges."""

    @staticmethod
    def extract_challenge(html: str) -> AnubisChallenge | None:
        """
        Extract Anubis challenge from HTML page.

        Args:
            html: HTML content from Anubis-protected page

        Returns:
            AnubisChallenge if found, None otherwise
        """
        # Look for anubis challenge script tag
        pattern = (
            r'<script id="anubis_challenge" type="application/json">(.+?)</script>'
        )
        match = re.search(pattern, html, re.DOTALL)

        if not match:
            logger.debug("No Anubis challenge found in HTML")
            return None

        try:
            challenge_json = match.group(1).strip()
            challenge_data = json.loads(challenge_json)
            return AnubisChallenge(challenge_data)
        except (json.JSONDecodeError, KeyError) as e:
            logger.error(f"Failed to parse Anubis challenge: {e}")
            return None

    @staticmethod
    def solve_fast(challenge: AnubisChallenge, max_iterations: int = 10_000_000) -> int:
        """
        Solve Anubis proof-of-work challenge using SHA256.

        Finds a nonce such that SHA256(randomData + nonce) has
        'difficulty' leading zero nibbles (hex digits).

        Args:
            challenge: The Anubis challenge to solve
            max_iterations: Maximum nonce values to try

        Returns:
            Integer nonce that solves the challenge

        Raises:
            RuntimeError: If no solution found within max_iterations
        """
        logger.info(f"Solving Anubis challenge (difficulty={challenge.difficulty})...")

        random_data_bytes = bytes.fromhex(challenge.random_data)
        difficulty = challenge.difficulty

        # Iterate through nonce values
        for nonce in range(max_iterations):
            # Compute SHA256(randomData + nonce)
            # Note: Anubis uses decimal string encoding for the nonce
            nonce_str = str(nonce)
            hash_input = random_data_bytes + nonce_str.encode("utf-8")
            hash_result = hashlib.sha256(hash_input).digest()

            # Check if hash has enough leading zero nibbles
            if AnubisSolver._check_difficulty(hash_result, difficulty):
                logger.info(
                    f"✓ Solved Anubis challenge! Nonce: {nonce} "
                    f"(tried {nonce + 1} iterations)"
                )
                return nonce

        raise RuntimeError(
            f"Failed to solve Anubis challenge within {max_iterations} iterations"
        )

    @staticmethod
    def _check_difficulty(hash_bytes: bytes, difficulty: int) -> bool:
        """
        Check if hash has required number of leading zero nibbles.

        Args:
            hash_bytes: SHA256 hash result
            difficulty: Required number of leading zero nibbles

        Returns:
            True if hash meets difficulty requirement
        """
        # Convert to hex string
        hash_hex = hash_bytes.hex()

        # Check first 'difficulty' hex digits are all zero
        return all(hash_hex[i] == "0" for i in range(difficulty))


class AnubisSession:
    """Manages Anubis authentication for HTTP sessions."""

    @staticmethod
    async def solve_and_authenticate(session: Any, url: str) -> bool:
        """
        Solve Anubis challenge and authenticate session.

        Args:
            session: aiohttp ClientSession
            url: URL to access (will get Anubis challenge)

        Returns:
            True if successfully authenticated, False otherwise
        """
        logger.info(f"Checking for Anubis protection on {url}")
        logger.debug(f"URL type: {type(url)}, URL repr: {repr(url)}")

        # Fetch page (will get Anubis challenge if protected)
        async with session.get(url) as response:
            html = await response.text()
            page_url = str(response.url)  # Get final URL after redirects

            logger.debug(f"Page length: {len(html)} bytes")

            # Check if Anubis is present
            challenge = AnubisSolver.extract_challenge(html)

            if not challenge:
                logger.debug("No Anubis protection detected")
                return True

            logger.info("Anubis protection detected, solving challenge...")
            logger.info(
                f"Challenge difficulty: {challenge.difficulty}, method: {challenge.method}"
            )

            # Solve the challenge (returns integer nonce)
            nonce = AnubisSolver.solve_fast(challenge)

            # Submit solution to pass-challenge endpoint
            from urllib.parse import urlparse

            parsed_url = urlparse(page_url)
            base_url = f"{parsed_url.scheme}://{parsed_url.netloc}"

            # Compute the response hash (same way we computed it during solving)
            random_data_bytes = bytes.fromhex(challenge.random_data)
            nonce_str = str(nonce)
            hash_result = hashlib.sha256(
                random_data_bytes + nonce_str.encode("utf-8")
            ).hexdigest()

            # Build pass-challenge endpoint URL (using GET with query params!)
            pass_challenge_url = (
                f"{base_url}/.within.website/x/cmd/anubis/api/pass-challenge"
            )

            # Build query parameters (browser uses GET, not POST!)
            params = {
                "id": challenge.challenge_id,
                "response": hash_result,
                "nonce": str(nonce),  # Decimal string
                "redir": page_url,  # Redirect back to original URL
                "elapsedTime": "1000",  # Milliseconds taken (approx)
            }

            # Check if we have the verification cookie
            cookies_present = []
            for cookie in session.cookie_jar:
                if "anubis" in cookie.key.lower():
                    cookies_present.append(f"{cookie.key}={cookie.value[:30]}...")

            logger.info(f"Submitting solution via GET to {pass_challenge_url}")
            logger.debug(f"Params: id={challenge.challenge_id}, nonce={nonce}")
            logger.debug(f"Anubis cookies present: {cookies_present}")

            # Use GET with params in query string (not POST!)
            async with session.get(
                pass_challenge_url, params=params, allow_redirects=True
            ) as pass_response:
                logger.debug(f"Pass-challenge response status: {pass_response.status}")
                final_url = str(pass_response.url)
                logger.debug(f"Final URL after redirects: {final_url}")

                response_text = await pass_response.text()

                # Check status codes
                if pass_response.status == 403:
                    logger.error(
                        "Got 403 Forbidden - Challenge may have expired or solution rejected"
                    )
                    logger.error(f"Response: {response_text[:500]}")
                    return False
                if pass_response.status in (200, 302):
                    # Check if we got redirected back (success!)
                    if "anubis_challenge" not in response_text:
                        logger.info("✓ Anubis challenge passed!")
                        logger.info("✓ Successfully bypassed Anubis protection!")
                        return True
                    logger.warning("Still seeing Anubis after passing challenge!")
                    return False
                logger.warning(f"Unexpected status: {pass_response.status}")
                logger.debug(f"Response: {response_text[:500]}")
                # Try anyway
                return "anubis_challenge" not in response_text
