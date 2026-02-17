#!/bin/bash
# Verification script for Phase 1 setup

echo "=== Audiobookshelf to BookWyrm Sync Service - Phase 1 Verification ==="
echo ""

echo "✓ Checking project structure..."
for dir in src tests docs scripts logs data; do
    if [ -d "$dir" ]; then
        echo "  ✓ $dir/ exists"
    else
        echo "  ✗ $dir/ missing"
    fi
done

echo ""
echo "✓ Checking configuration files..."
for file in pyproject.toml requirements.txt requirements-dev.txt .env.example .gitignore .dockerignore Dockerfile docker-compose.yml; do
    if [ -f "$file" ]; then
        echo "  ✓ $file exists"
    else
        echo "  ✗ $file missing"
    fi
done

echo ""
echo "✓ Checking Python module..."
if [ -f "src/config.py" ]; then
    echo "  ✓ src/config.py exists"
else
    echo "  ✗ src/config.py missing"
fi

echo ""
echo "✓ Checking tests..."
if [ -f "tests/test_config.py" ]; then
    echo "  ✓ tests/test_config.py exists"
else
    echo "  ✗ tests/test_config.py missing"
fi

echo ""
echo "=== Running Tests ==="
source venv/bin/activate && pytest tests/test_config.py -v --tb=short

echo ""
echo "=== Verification Complete ==="
