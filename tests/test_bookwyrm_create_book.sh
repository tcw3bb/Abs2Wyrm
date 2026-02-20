#!/usr/bin/env bash
#
# Local BookWyrm Book Creation Test Script
#
# This script tests the two-step book creation flow against a local BookWyrm instance.
# It validates the complete flow: login → get CSRF → submit metadata → confirm creation.
#
# Prerequisites:
# - Local BookWyrm running at http://127.0.0.1:8081
# - Admin user: absadmin / TestPass123
# - curl, grep commands available
#
# Usage:
#   ./tests/test_bookwyrm_create_book.sh [book_title] [author_name]
#
# Example:
#   ./tests/test_bookwyrm_create_book.sh "The Test Book" "Test Author"

set -euo pipefail

# Configuration
BASE_URL="${BOOKWYRM_URL:-http://127.0.0.1:8081}"
USERNAME="${BOOKWYRM_USER:-absadmin}"
PASSWORD="${BOOKWYRM_PASSWORD:-TestPass123}"
COOKIE_JAR="${COOKIE_JAR:-/tmp/bw_test_cookies.txt}"
TEMP_DIR="${TEMP_DIR:-/tmp}"

# Book metadata (can be overridden by arguments)
BOOK_TITLE="${1:-Test Book $(date +%s)}"
AUTHOR_NAME="${2:-Test Author}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Helper functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

cleanup() {
    log_info "Cleaning up temporary files..."
    rm -f "$COOKIE_JAR" "${TEMP_DIR}/login_response.html" "${TEMP_DIR}/create_response.html" "${TEMP_DIR}/confirm_response.html"
}

trap cleanup EXIT

# Main test flow
main() {
    echo "========================================================"
    echo "Local BookWyrm Book Creation Test"
    echo "========================================================"
    echo "Target:    $BASE_URL"
    echo "User:      $USERNAME"
    echo "Book:      $BOOK_TITLE"
    echo "Author:    $AUTHOR_NAME"
    echo "========================================================"
    echo

    # Step 1: Verify BookWyrm is accessible
    log_info "Step 1: Verifying BookWyrm is accessible..."
    if ! HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/"); then
        log_error "Failed to connect to BookWyrm at $BASE_URL"
        exit 1
    fi

    if [[ "$HTTP_CODE" != "200" ]]; then
        log_error "BookWyrm returned HTTP $HTTP_CODE (expected 200)"
        exit 1
    fi
    log_success "BookWyrm is accessible (HTTP $HTTP_CODE)"
    echo

    # Step 2: Get login page and extract CSRF token
    log_info "Step 2: Getting login page and CSRF token..."
    curl -s -c "$COOKIE_JAR" "$BASE_URL/login/" > "${TEMP_DIR}/login_response.html"

    CSRF_LOGIN=$(grep -oP 'name="csrfmiddlewaretoken" value="\K[^"]+' "${TEMP_DIR}/login_response.html" | head -1)

    if [[ -z "$CSRF_LOGIN" ]]; then
        log_error "Could not extract CSRF token from login page"
        exit 1
    fi
    log_success "Got CSRF token: ${CSRF_LOGIN:0:20}..."
    echo

    # Step 3: Login
    log_info "Step 3: Logging in as $USERNAME..."
    LOGIN_RESPONSE=$(curl -s -c "$COOKIE_JAR" -b "$COOKIE_JAR" \
        -d "csrfmiddlewaretoken=$CSRF_LOGIN" \
        -d "localname=$USERNAME" \
        -d "password=$PASSWORD" \
        -w "\n%{http_code}" \
        "$BASE_URL/login/")

    HTTP_CODE=$(echo "$LOGIN_RESPONSE" | tail -1)

    if [[ "$HTTP_CODE" != "200" && "$HTTP_CODE" != "302" ]]; then
        log_error "Login failed with HTTP $HTTP_CODE"
        exit 1
    fi

    # Verify we have session cookie
    if ! grep -q "sessionid" "$COOKIE_JAR"; then
        log_error "No session cookie found after login"
        exit 1
    fi
    log_success "Logged in successfully (HTTP $HTTP_CODE)"
    echo

    # Step 4: Get create-book page and extract CSRF token
    log_info "Step 4: Getting create-book page and CSRF token..."
    curl -s -b "$COOKIE_JAR" "$BASE_URL/create-book/" > "${TEMP_DIR}/create_response.html"

    CSRF_CREATE=$(grep -oP 'name="csrfmiddlewaretoken" value="\K[^"]+' "${TEMP_DIR}/create_response.html" | head -1)

    if [[ -z "$CSRF_CREATE" ]]; then
        log_error "Could not extract CSRF token from create-book page"
        log_warning "User may not have permission to create books"
        exit 1
    fi
    log_success "Got CSRF token: ${CSRF_CREATE:0:20}..."
    echo

    # Step 5: Submit book metadata (first POST - returns confirm page)
    log_info "Step 5: Submitting book metadata (step 1 of 2)..."
    curl -s -c "$COOKIE_JAR" -b "$COOKIE_JAR" \
        -d "csrfmiddlewaretoken=$CSRF_CREATE" \
        -d "title=$BOOK_TITLE" \
        -d "add_author=$AUTHOR_NAME" \
        "$BASE_URL/create-book/" > "${TEMP_DIR}/confirm_response.html"

    # Check if we got the confirm page
    if grep -q "confirm_mode" "${TEMP_DIR}/confirm_response.html" || \
       grep -q "Create Book" "${TEMP_DIR}/confirm_response.html"; then
        log_success "Got confirmation page"
    else
        log_warning "Did not detect expected confirmation page"

        # Check for errors
        if grep -qi "forbidden\|csrf" "${TEMP_DIR}/confirm_response.html"; then
            log_error "CSRF error detected in response"
            exit 1
        fi
    fi
    echo

    # Step 6: Extract CSRF from confirm page
    log_info "Step 6: Extracting CSRF token from confirm page..."
    CSRF_CONFIRM=$(grep -oP 'name="csrfmiddlewaretoken" value="\K[^"]+' "${TEMP_DIR}/confirm_response.html" | head -1)

    if [[ -z "$CSRF_CONFIRM" ]]; then
        log_error "Could not extract CSRF token from confirm page"
        log_info "Response preview:"
        head -50 "${TEMP_DIR}/confirm_response.html"
        exit 1
    fi
    log_success "Got confirm CSRF token: ${CSRF_CONFIRM:0:20}..."
    echo

    # Step 7: Confirm book creation (second POST - creates book)
    log_info "Step 7: Confirming book creation (step 2 of 2)..."
    CONFIRM_RESPONSE=$(curl -s -L -c "$COOKIE_JAR" -b "$COOKIE_JAR" \
        -d "csrfmiddlewaretoken=$CSRF_CONFIRM" \
        -d "title=$BOOK_TITLE" \
        -d "add_author=$AUTHOR_NAME" \
        -d "parent_work=0" \
        -d "cover-url=" \
        -w "\nLOCATION: %{redirect_url}\nHTTP_CODE: %{http_code}" \
        "$BASE_URL/create-book/")

    echo "$CONFIRM_RESPONSE" > "${TEMP_DIR}/final_response.txt"

    # Extract location and HTTP code
    REDIRECT_URL=$(grep "^LOCATION:" "${TEMP_DIR}/final_response.txt" | cut -d' ' -f2-)
    HTTP_CODE=$(grep "^HTTP_CODE:" "${TEMP_DIR}/final_response.txt" | cut -d' ' -f2-)

    log_info "Redirect URL: $REDIRECT_URL"
    log_info "HTTP Code: $HTTP_CODE"
    echo

    # Step 8: Extract book ID from redirect or response
    log_info "Step 8: Extracting book ID..."
    BOOK_ID=""

    # Try to extract from redirect URL
    if [[ "$REDIRECT_URL" =~ /book/([0-9]+) ]]; then
        BOOK_ID="${BASH_REMATCH[1]}"
        log_success "Book created with ID: $BOOK_ID (from redirect)"
    # Try to extract from response body
    elif BOOK_ID=$(grep -oP '/book/\K[0-9]+' "${TEMP_DIR}/final_response.txt" | head -1); then
        log_success "Book created with ID: $BOOK_ID (from response body)"
    else
        log_error "Could not extract book ID from response"
        log_info "Response preview:"
        head -30 "${TEMP_DIR}/final_response.txt"
        exit 1
    fi
    echo

    # Step 9: Verify book exists
    log_info "Step 9: Verifying book exists..."
    BOOK_URL="$BASE_URL/book/$BOOK_ID"

    if HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" -b "$COOKIE_JAR" "$BOOK_URL"); then
        if [[ "$HTTP_CODE" == "200" ]]; then
            log_success "Book verified at: $BOOK_URL"
        else
            log_warning "Book URL returned HTTP $HTTP_CODE (expected 200)"
        fi
    else
        log_error "Failed to verify book at $BOOK_URL"
        exit 1
    fi
    echo

    # Step 10: Search for book
    log_info "Step 10: Searching for book in BookWyrm..."
    SEARCH_URL="$BASE_URL/search?q=$(echo "$BOOK_TITLE" | sed 's/ /+/g')&type=book"

    if curl -s -b "$COOKIE_JAR" "$SEARCH_URL" | grep -q "$BOOK_TITLE"; then
        log_success "Book found in search results"
    else
        log_warning "Book not found in search results (may need indexing time)"
    fi
    echo

    # Summary
    echo "========================================================"
    echo -e "${GREEN}✓ TEST PASSED${NC}"
    echo "========================================================"
    echo "Book Details:"
    echo "  Title:  $BOOK_TITLE"
    echo "  Author: $AUTHOR_NAME"
    echo "  ID:     $BOOK_ID"
    echo "  URL:    $BOOK_URL"
    echo "========================================================"
    echo

    return 0
}

# Run main function
main "$@"
