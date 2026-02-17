#!/bin/bash
# Helper script to add default user credentials to .env file
# This script prompts for credentials and appends them to .env

set -e

ENV_FILE=".env"

if [ ! -f "$ENV_FILE" ]; then
    echo "Error: .env file not found in current directory"
    exit 1
fi

echo "================================================"
echo "Default User Configuration"
echo "================================================"
echo ""
echo "This script will add default user credentials to your .env file."
echo "These credentials will be used to automatically create a user on startup."
echo ""

# Check if default user config already exists
if grep -q "^DEFAULT_USER_USERNAME=" "$ENV_FILE" 2>/dev/null; then
    echo "Warning: Default user configuration already exists in .env"
    read -p "Do you want to update it? (y/n): " update
    if [ "$update" != "y" ]; then
        echo "Aborted."
        exit 0
    fi
    # Remove old config
    sed -i '/^DEFAULT_USER_USERNAME=/d' "$ENV_FILE"
    sed -i '/^DEFAULT_USER_ABS_API_KEY=/d' "$ENV_FILE"
    sed -i '/^DEFAULT_USER_ABS_PASSWORD=/d' "$ENV_FILE"
    sed -i '/^DEFAULT_USER_BOOKWYRM_USERNAME=/d' "$ENV_FILE"
    sed -i '/^DEFAULT_USER_BOOKWYRM_PASSWORD=/d' "$ENV_FILE"
fi

# Prompt for credentials
read -p "Audiobookshelf username: " abs_username
echo ""
echo "Choose authentication method:"
echo "1) API Key (recommended)"
echo "2) Password"
read -p "Enter choice (1 or 2): " auth_choice

abs_api_key=""
abs_password=""

if [ "$auth_choice" = "1" ]; then
    read -p "Audiobookshelf API key: " abs_api_key
else
    read -sp "Audiobookshelf password: " abs_password
    echo ""
fi

read -p "BookWyrm username: " bw_username
read -sp "BookWyrm password: " bw_password
echo ""
echo ""

# Validate inputs
if [ -z "$abs_username" ]; then
    echo "Error: Audiobookshelf username is required"
    exit 1
fi

if [ -z "$abs_api_key" ] && [ -z "$abs_password" ]; then
    echo "Error: Either API key or password is required"
    exit 1
fi

if [ -z "$bw_username" ]; then
    echo "Error: BookWyrm username is required"
    exit 1
fi

if [ -z "$bw_password" ]; then
    echo "Error: BookWyrm password is required"
    exit 1
fi

# Append to .env file
echo "" >> "$ENV_FILE"
echo "# Default User Configuration" >> "$ENV_FILE"
echo "DEFAULT_USER_USERNAME=$abs_username" >> "$ENV_FILE"

if [ -n "$abs_api_key" ]; then
    echo "DEFAULT_USER_ABS_API_KEY=$abs_api_key" >> "$ENV_FILE"
else
    echo "DEFAULT_USER_ABS_PASSWORD=$abs_password" >> "$ENV_FILE"
fi

echo "DEFAULT_USER_BOOKWYRM_USERNAME=$bw_username" >> "$ENV_FILE"
echo "DEFAULT_USER_BOOKWYRM_PASSWORD=$bw_password" >> "$ENV_FILE"

echo ""
echo "✅ Default user configuration added to .env"
echo ""
echo "Next steps:"
echo "1. Rebuild the Docker image: docker-compose build"
echo "2. Restart the container: docker-compose down && docker-compose up -d"
echo "3. Check logs: docker logs audiobook-sync -f"
echo ""
