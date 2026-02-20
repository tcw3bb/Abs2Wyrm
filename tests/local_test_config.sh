# Local Test Configuration
# This file sets environment variables for testing with local BookWyrm

# Point to local BookWyrm instance
export BOOKWYRM_DOMAIN=localhost:8081
export BOOKWYRM_PROTOCOL=http  # Local uses HTTP not HTTPS

# Keep production ABS
export ABS_URL=https://audiobook.webbs.page

# Test user credentials
export DEFAULT_USER_USERNAME=twebb
export DEFAULT_USER_ABS_API_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJrZXlJZCI6IjMxNTQ4ZjE1LTA1MDctNDU5MC05YzU2LTIyM2Y0NzQ3N2ZkZSIsIm5hbWUiOiJzdHVmZiIsInR5cGUiOiJhcGkiLCJpYXQiOjE3Njk5ODg5NjV9.0eMC0gOjEoPkS6yFrxqwT6iDHaef0vKXLSmgeBjTDmI
export DEFAULT_USER_BOOKWYRM_USERNAME=absadmin
export DEFAULT_USER_BOOKWYRM_PASSWORD=TestPass123

# Database (use local test DB or the existing one)
export DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/abs2wyrm

# Encryption key (same as production for compatibility)
export ENCRYPTION_KEY=$(grep ENCRYPTION_KEY .env | cut -d= -f2)

echo "Local test configuration loaded!"
echo "BookWyrm: http://localhost:8081"
echo "ABS: $ABS_URL"
echo "Test user: absadmin"
