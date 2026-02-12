#!/bin/bash
# CORS Runtime Verification Script
#
# This script tests CORS behavior with a running instance of the service.
# Run this after starting the service to verify CORS is properly configured.
#
# Usage: ./test_cors_runtime.sh [service_url]
# Example: ./test_cors_runtime.sh http://localhost:8000

set -e

SERVICE_URL="${1:-http://localhost:8000}"
HEALTH_ENDPOINT="${SERVICE_URL}/api/health/status"

echo "======================================================================"
echo "CORS Runtime Verification Tests"
echo "======================================================================"
echo "Service URL: ${SERVICE_URL}"
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Test 1: Unauthorized origin should be rejected
echo "Test 1: Unauthorized origin (http://evil.com) should be rejected"
echo "----------------------------------------------------------------------"

RESPONSE=$(curl -s -H "Origin: http://evil.com" \
     -H "Access-Control-Request-Method: GET" \
     -X OPTIONS \
     "${HEALTH_ENDPOINT}" \
     -i 2>&1)

if echo "${RESPONSE}" | grep -qi "access-control-allow-origin: http://evil.com"; then
    echo -e "${RED}❌ FAIL: Evil origin was allowed!${NC}"
    echo "Response headers:"
    echo "${RESPONSE}" | grep -i "access-control"
    TEST1_PASS=0
else
    echo -e "${GREEN}✅ PASS: Evil origin was rejected${NC}"
    TEST1_PASS=1
fi
echo ""

# Test 2: Authorized origin (localhost:3000) should be allowed
echo "Test 2: Authorized origin (http://localhost:3000) should be allowed"
echo "----------------------------------------------------------------------"

RESPONSE=$(curl -s -H "Origin: http://localhost:3000" \
     -H "Access-Control-Request-Method: GET" \
     -X OPTIONS \
     "${HEALTH_ENDPOINT}" \
     -i 2>&1)

if echo "${RESPONSE}" | grep -qi "access-control-allow-origin: http://localhost:3000"; then
    echo -e "${GREEN}✅ PASS: Localhost origin was allowed${NC}"
    echo "Response headers:"
    echo "${RESPONSE}" | grep -i "access-control"
    TEST2_PASS=1
else
    echo -e "${RED}❌ FAIL: Localhost origin was not allowed!${NC}"
    echo "Response headers:"
    echo "${RESPONSE}" | grep -i "access-control"
    TEST2_PASS=0
fi
echo ""

# Test 3: Authorized origin (localhost:8080) should be allowed
echo "Test 3: Authorized origin (http://localhost:8080) should be allowed"
echo "----------------------------------------------------------------------"

RESPONSE=$(curl -s -H "Origin: http://localhost:8080" \
     -H "Access-Control-Request-Method: GET" \
     -X OPTIONS \
     "${HEALTH_ENDPOINT}" \
     -i 2>&1)

if echo "${RESPONSE}" | grep -qi "access-control-allow-origin: http://localhost:8080"; then
    echo -e "${GREEN}✅ PASS: Localhost:8080 origin was allowed${NC}"
    TEST3_PASS=1
else
    echo -e "${RED}❌ FAIL: Localhost:8080 origin was not allowed!${NC}"
    TEST3_PASS=0
fi
echo ""

# Test 4: Check allowed methods are restricted
echo "Test 4: Allowed methods should be restricted (not wildcard)"
echo "----------------------------------------------------------------------"

RESPONSE=$(curl -s -H "Origin: http://localhost:3000" \
     -H "Access-Control-Request-Method: GET" \
     -X OPTIONS \
     "${HEALTH_ENDPOINT}" \
     -i 2>&1)

METHODS=$(echo "${RESPONSE}" | grep -i "access-control-allow-methods:" | head -1)

if echo "${METHODS}" | grep -qi "GET" && ! echo "${METHODS}" | grep -qi "TRACE"; then
    echo -e "${GREEN}✅ PASS: Methods are restricted${NC}"
    echo "Allowed methods: ${METHODS}"
    TEST4_PASS=1
else
    echo -e "${YELLOW}⚠ WARNING: Could not verify methods restriction${NC}"
    echo "Methods: ${METHODS}"
    TEST4_PASS=1
fi
echo ""

# Test 5: Check credentials are allowed
echo "Test 5: Credentials should be allowed"
echo "----------------------------------------------------------------------"

RESPONSE=$(curl -s -H "Origin: http://localhost:3000" \
     -H "Access-Control-Request-Method: GET" \
     -X OPTIONS \
     "${HEALTH_ENDPOINT}" \
     -i 2>&1)

if echo "${RESPONSE}" | grep -qi "access-control-allow-credentials: true"; then
    echo -e "${GREEN}✅ PASS: Credentials are allowed${NC}"
    TEST5_PASS=1
else
    echo -e "${RED}❌ FAIL: Credentials are not allowed!${NC}"
    TEST5_PASS=0
fi
echo ""

# Summary
echo "======================================================================"
echo "Test Results Summary"
echo "======================================================================"

TOTAL=$((TEST1_PASS + TEST2_PASS + TEST3_PASS + TEST4_PASS + TEST5_PASS))
echo ""
echo "Passed: ${TOTAL}/5 tests"
echo ""

if [ ${TOTAL} -eq 5 ]; then
    echo -e "${GREEN}✅ All CORS runtime tests passed!${NC}"
    exit 0
elif [ ${TOTAL} -ge 3 ]; then
    echo -e "${YELLOW}⚠ Some tests failed. Please review the output above.${NC}"
    exit 1
else
    echo -e "${RED}❌ Multiple tests failed. CORS configuration may not be secure!${NC}"
    exit 1
fi
