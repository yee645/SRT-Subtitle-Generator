# Common Patterns

## Skeleton Projects

For new functionality, start from a well-maintained skeleton or reference project when one fits: compare candidates on security, extensibility and relevance, then build within the chosen structure.

## Design Patterns

### Repository Pattern

Encapsulate data access behind a consistent interface (findAll, findById, create, update, delete). Business logic depends on the interface, not the storage mechanism, so data sources can be swapped and mocked.

### API Response Format

Use a consistent envelope for all API responses:
- A success/status indicator
- The data payload (nullable on error)
- An error message field (nullable on success)
- Metadata for paginated responses (total, page, limit)
