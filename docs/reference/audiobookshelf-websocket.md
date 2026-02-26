# Audiobookshelf WebSocket Events

## Connection

- Use Socket.IO, not raw WebSocket
- Authenticate with JWT token in `auth` parameter

## Key Event: `user_media_progress_updated`

Progress data includes:
- `libraryItemId`: Unique identifier for the audiobook
- `progress`: Float 0.0-1.0 (percentage complete)
- `currentTime`: Current playback position in seconds
- `duration`: Total duration in seconds
- `isFinished`: Boolean indicating completion

## Pause Detection

No explicit "stopped listening" event - must infer from inactivity.

Multiple triggers needed (not just timeout):
- **Inactivity**: 2 minutes (configurable)
- **Progress delta**: Sync every 5% change
- **Explicit pause**: If ABS sends pause event
- **Completion**: Always sync when `isFinished=true`
- **Minimum interval**: Never sync more than once per 60 seconds
