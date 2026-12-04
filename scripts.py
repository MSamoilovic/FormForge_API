import sys

import uvicorn


def run_dev():
    """Run the development server with hot reload."""
    uvicorn.run("app.main:app", reload=True)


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
