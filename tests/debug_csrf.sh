#!/usr/bin/env bash
# Simple test to debug CSRF/cookie issues

BASE_URL="http://127.0.0.1:8081"
USERNAME="absadmin"
PASSWORD="TestPass123"
COOKIES="/tmp/bw_debug_cookies.txt"

echo "Step 1: Get login page and check Set-Cookie headers"
curl -v -c "$COOKIES" "$BASE_URL/login/" 2>&1 | grep -E "(Set-Cookie|csrftoken)"

echo
echo "Step 2: Check cookies file"
cat "$COOKIES"

echo
echo "Step 3: Extract CSRF from page"
CSRF=$(curl -s -c "$COOKIES" "$BASE_URL/login/" | grep -oP 'name="csrfmiddlewaretoken" value="\K[^"]+' | head -1)
echo "CSRF Token: $CSRF"
echo "CSRF Length: ${#CSRF}"

echo
echo "Step 4: Attempt login with all headers"
curl -v \
  -c "$COOKIES" -b "$COOKIES" \
  -H "Referer: $BASE_URL/login/" \
  -H "Origin: $BASE_URL" \
  -d "csrfmiddlewaretoken=$CSRF" \
  -d "localname=$USERNAME" \
  -d "password=$PASSWORD" \
  "$BASE_URL/login/" 2>&1 | head -50
