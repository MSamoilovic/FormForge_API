import sys

import uvicorn


def run_dev():
    """Run the development server with hot reload on http://localhost:8001."""
    uvicorn.run("app.main:app", port=8001, reload=True)


def seed_db():

    from app.database.seed import run_seed

    clear = "--clear" in sys.argv

    if clear:
        response = input("This deletes all existing data. Continue? (yes/no): ")
        if response.lower() not in ["yes", "y"]:
            print("❌ Operation cancelled")
            return

    run_seed(clear=clear)


def reset_db():
    """Delete all data and reseed the database."""
    response = input("Are you sure? (yes/no): ")
    if response.lower() not in ["yes", "y"]:
        print("❌ Operation cancelled")
        return

    from app.database.seed import run_seed

    run_seed(clear=True)


def make_admin():
    """Give an existing user the super_admin role: make-admin <username or email>."""
    if len(sys.argv) != 2:
        print("Usage: uv run make-admin <username or email>")
        sys.exit(2)

    import asyncio

    from app.database.make_admin import make_admin as promote
    from app.infrastructure.database.session import engine

    async def run():
        try:
            return await promote(sys.argv[1])
        finally:
            await engine.dispose()

    user = asyncio.run(run())
    if user is None:
        print(f"❌ No user with username or email '{sys.argv[1]}'")
        sys.exit(1)
    print(f"✅ {user.username} is now a super_admin")
    if not user.is_active:
        print("⚠️  The account is deactivated: it can't log in until activated")
