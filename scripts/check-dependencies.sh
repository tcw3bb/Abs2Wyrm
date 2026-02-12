#!/bin/bash
#
# Dependency Security Check Script
#
# Checks for known vulnerabilities in Python dependencies using pip-audit.
# This script should be run:
# - Before deployment
# - After dependency updates
# - Periodically as part of CI/CD pipeline
#
# Usage:
#   ./scripts/check-dependencies.sh           # Run check and display results
#   ./scripts/check-dependencies.sh --json    # Output JSON format
#   ./scripts/check-dependencies.sh --fix     # Attempt to fix vulnerabilities
#

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Default values
OUTPUT_FORMAT="text"
FIX_MODE=false
STRICT_MODE=false

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --json)
            OUTPUT_FORMAT="json"
            shift
            ;;
        --fix)
            FIX_MODE=true
            shift
            ;;
        --strict)
            STRICT_MODE=true
            shift
            ;;
        -h|--help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --json     Output results in JSON format"
            echo "  --fix      Attempt to upgrade vulnerable packages"
            echo "  --strict   Exit with error if any vulnerabilities found"
            echo "  -h, --help Show this help message"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            echo "Use -h or --help for usage information"
            exit 1
            ;;
    esac
done

echo -e "${YELLOW}=== Dependency Security Check ===${NC}"
echo ""

# Check if pip-audit is installed
if ! command -v pip-audit &> /dev/null; then
    echo -e "${YELLOW}pip-audit not found. Installing...${NC}"
    pip install pip-audit
fi

# Check Python version
PYTHON_VERSION=$(python --version 2>&1 | awk '{print $2}')
echo "Python version: $PYTHON_VERSION"
echo ""

# Run pip-audit
echo -e "${YELLOW}Scanning dependencies for vulnerabilities...${NC}"
echo ""

if [ "$OUTPUT_FORMAT" = "json" ]; then
    # JSON output
    pip-audit -r requirements.txt --format json > dependency-audit.json
    echo -e "${GREEN}Results saved to dependency-audit.json${NC}"
    cat dependency-audit.json

    # Check if vulnerabilities found
    VULN_COUNT=$(jq '.vulnerabilities | length' dependency-audit.json 2>/dev/null || echo "0")

    if [ "$VULN_COUNT" -gt 0 ]; then
        echo ""
        echo -e "${RED}Found $VULN_COUNT vulnerability/vulnerabilities${NC}"
        if [ "$STRICT_MODE" = true ]; then
            exit 1
        fi
    else
        echo ""
        echo -e "${GREEN}No vulnerabilities found${NC}"
    fi
else
    # Text output
    if pip-audit -r requirements.txt --desc; then
        echo ""
        echo -e "${GREEN}✓ No vulnerabilities found${NC}"
        EXIT_CODE=0
    else
        echo ""
        echo -e "${RED}✗ Vulnerabilities detected${NC}"
        EXIT_CODE=1

        if [ "$FIX_MODE" = true ]; then
            echo ""
            echo -e "${YELLOW}Attempting to fix vulnerabilities...${NC}"
            pip-audit -r requirements.txt --fix --dry-run

            read -p "Apply fixes? (y/N) " -n 1 -r
            echo
            if [[ $REPLY =~ ^[Yy]$ ]]; then
                pip-audit -r requirements.txt --fix
                echo -e "${GREEN}Fixes applied. Please test the application.${NC}"
                echo -e "${YELLOW}Update requirements.txt with: pip freeze > requirements.txt${NC}"
            fi
        fi

        if [ "$STRICT_MODE" = true ]; then
            exit $EXIT_CODE
        fi
    fi
fi

echo ""
echo -e "${YELLOW}=== Check Complete ===${NC}"

# Additional checks
echo ""
echo -e "${YELLOW}Checking for outdated packages...${NC}"
pip list --outdated --format=columns

exit 0
