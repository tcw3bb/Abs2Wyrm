"""Enhanced BookWyrm search with confidence scoring."""

import logging

from src.bookwyrm.client import BookWyrmClient

logger = logging.getLogger(__name__)


class BookWyrmSearchService:
    """Enhanced BookWyrm search with confidence scoring."""

    def __init__(self, bookwyrm_client: BookWyrmClient):
        self.bookwyrm_client = bookwyrm_client

    async def search_with_confidence(
        self, title: str, author: str | None = None, isbn: str | None = None
    ) -> list[dict]:
        """
        Search BookWyrm and score results by confidence.

        Args:
            title: Book title (required)
            author: Author name (optional)
            isbn: ISBN (optional)

        Returns:
            List of search results with confidence scores, sorted by confidence desc

        Example:
            [
                {
                    "id": "12345",
                    "title": "Dune",
                    "author": "Frank Herbert",
                    "year": None,
                    "isbn": "9780441013593",
                    "confidence": 0.98
                }
            ]
        """
        logger.info(f"Searching BookWyrm for: '{title}' by '{author}' (ISBN: {isbn})")

        # Try ISBN lookup first if provided
        if isbn:
            try:
                book = await self.bookwyrm_client.get_book_by_isbn(isbn)
                if book:
                    logger.info(f"Found exact ISBN match: {book.title} (ID: {book.id})")
                    return [
                        {
                            "id": str(book.id),
                            "title": book.title,
                            "author": book.author,
                            "year": None,
                            "isbn": book.isbn,
                            "confidence": 0.99,  # ISBN match = very high confidence
                        }
                    ]
            except Exception as e:
                logger.warning(f"ISBN lookup failed: {e}")

        # Perform text search
        try:
            results = await self.bookwyrm_client.search_book(title, author=author)
        except Exception as e:
            logger.error(f"BookWyrm search failed: {e}", exc_info=True)
            return []

        if not results:
            logger.info(f"No search results found for '{title}' by '{author}'")
            return []

        logger.debug(f"Found {len(results)} search results")

        # Score each result
        scored_results = []
        for book in results:
            try:
                # Calculate confidence score
                confidence = self._calculate_confidence(
                    query_title=title,
                    query_author=author or "",
                    query_isbn=isbn,
                    result_title=book.title,
                    result_author=book.author,
                    result_isbn=book.isbn,
                )

                scored_results.append(
                    {
                        "id": str(book.id),
                        "title": book.title,
                        "author": book.author,
                        "year": None,  # BookWyrmBook doesn't have year field
                        "isbn": book.isbn,
                        "confidence": confidence,
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to score result {book.id} ({book.title}): {e}")
                continue

        # Sort by confidence descending
        scored_results.sort(key=lambda x: x["confidence"], reverse=True)  # type: ignore[arg-type, return-value]

        # Return top 10 results
        top_results = scored_results[:10]
        if top_results:
            top_conf = top_results[0]["confidence"]
            logger.info(
                f"Returning {len(top_results)} results "
                f"(top confidence: {top_conf:.2f})"
            )
        else:
            logger.info("No results to return")

        return top_results

    def _calculate_confidence(
        self,
        query_title: str,
        query_author: str,
        query_isbn: str | None,
        result_title: str,
        result_author: str,
        result_isbn: str | None,
    ) -> float:
        """
        Calculate confidence score for a search result.

        Args:
            query_title: Query title
            query_author: Query author
            query_isbn: Query ISBN (optional)
            result_title: Result title
            result_author: Result author
            result_isbn: Result ISBN (optional)

        Returns:
            Confidence score (0.0-1.0)
        """
        from src.matching.fuzzy_match import fuzzy_match_author, fuzzy_match_title
        from src.matching.normalizers import normalize_isbn

        # Check for ISBN match first
        if query_isbn and result_isbn:
            norm_query_isbn = normalize_isbn(query_isbn)
            norm_result_isbn = normalize_isbn(result_isbn)
            if norm_query_isbn and norm_result_isbn == norm_query_isbn:
                return 0.99  # Very high confidence for ISBN match

        # Calculate fuzzy match scores
        title_score = fuzzy_match_title(query_title, result_title)
        author_score = (
            fuzzy_match_author(query_author, result_author) if query_author else 0.5
        )

        # Weighted average: 60% title, 40% author
        base_score = (title_score * 0.6) + (author_score * 0.4)

        # Boost if ISBN is present (even if doesn't match query)
        if result_isbn:
            base_score = min(base_score + 0.05, 1.0)

        return round(base_score, 3)
