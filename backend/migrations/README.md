# Database migrations

After installing backend dependencies, run from `backend/`:

```bash
alembic upgrade head
```

For future schema changes, create a revision with:

```bash
alembic revision --autogenerate -m "describe schema change"
alembic upgrade head
```

Do not use `create_all` as a production migration strategy. The development server currently creates missing tables automatically only when APP_ENV=development.
