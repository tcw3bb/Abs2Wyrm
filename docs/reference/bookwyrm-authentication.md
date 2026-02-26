# BookWyrm Authentication: Critical Understanding

**BookWyrm uses TWO different authentication methods**:
1. **User Actions** (what we're implementing): Session-based authentication with cookies + CSRF tokens
2. **Federation** (server-to-server): ActivityPub with HTTP signatures

**CRITICAL**: We are NOT implementing a federated server. We are acting as a USER.

## Correct Implementation

```python
# Step 1: GET /login to get CSRF token
response = session.get('https://bookwyrm.example.com/login')
csrf_token = session.cookies.get('csrftoken')

# Step 2: POST login with credentials
session.post('/login', data={
    'username': username,
    'password': password,
    'csrfmiddlewaretoken': csrf_token
})

# Step 3: All subsequent requests use session + CSRF
session.post('/reading-status/start', data={
    'book': book_id,
    'csrfmiddlewaretoken': session.cookies.get('csrftoken')
})
```

## All BookWyrm POST requests require

- Valid session cookie (from login)
- CSRF token in request data
- Form-encoded data (not JSON)

## CSRF Token Handling

- CSRF token is in cookies as `csrftoken`
- Must be included in POST data as `csrfmiddlewaretoken` (note the "token" suffix)
- Token can expire - always get fresh token before POST
- Django may also require `X-CSRFToken` header in some cases

## Session Expiration Detection

- BookWyrm sessions expire after inactivity
- Returns 401 or redirects to /login when expired
- Must detect expiration and re-login automatically
- Store session expiry time in database
