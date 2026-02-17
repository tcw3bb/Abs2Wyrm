#!/usr/bin/env python3
"""Check which BookWyrm instances have Anubis protection."""

import asyncio

import aiohttp


async def check_instance(domain):
    """Check if a BookWyrm instance has Anubis protection."""
    url = f"https://{domain}/login"

    try:
        async with (
            aiohttp.ClientSession() as session,
            session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as response,
        ):
            if response.status != 200:
                return domain, "ERROR", f"Status {response.status}"

            html = await response.text()

            # Check for Anubis
            if (
                "anubis" in html.lower()
                or "making sure you're not a bot" in html.lower()
            ):
                return domain, "BLOCKED", "Has Anubis protection"

            # Check for CSRF token (indicates normal login page)
            if "csrfmiddlewaretoken" in html or "csrf" in html.lower():
                return domain, "OPEN", "No Anubis, has login form"

            return domain, "UNKNOWN", "Login page structure unclear"

    except TimeoutError:
        return domain, "TIMEOUT", "Request timed out"
    except Exception as e:
        return domain, "ERROR", str(e)[:50]


async def main():
    """Check multiple BookWyrm instances."""

    # Public instances from joinbookwyrm.com
    instances = [
        "bookwyrm.social",
        "bookrastinating.com",
        "books.theunseen.city",
        "booktoot.club",
        "bookwyrm.com",
        "wyrms.de",
        "libri.lgbt",
        "literal.club",
        "inventaire.io",  # Not BookWyrm but similar
    ]

    print("Checking BookWyrm instances for Anubis protection...")
    print("=" * 70)

    tasks = [check_instance(domain) for domain in instances]
    results = await asyncio.gather(*tasks)

    print(f"\n{'Instance':<30} {'Status':<10} {'Notes'}")
    print("-" * 70)

    for domain, status, notes in sorted(results, key=lambda x: x[1]):
        print(f"{domain:<30} {status:<10} {notes}")

    print("\n" + "=" * 70)
    print("\nOPEN = Can use for sync service")
    print("BLOCKED = Has Anubis or similar protection")
    print("ERROR/TIMEOUT = Instance may be down or unreachable")


if __name__ == "__main__":
    asyncio.run(main())
