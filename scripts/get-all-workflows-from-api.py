import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from unitelabs.sdk import AsyncApiClient


async def main():
    # Load environment variables from .env file
    env_path = Path(__file__).parent.parent / ".env"
    load_dotenv(env_path)

    # Get required environment variables
    base_url = os.getenv("BASE_URL")
    auth_url = os.getenv("AUTH_URL")
    client_id = os.getenv("CLIENT_ID")
    client_secret = os.getenv("CLIENT_SECRET")

    # Validate required variables
    required_vars = {
        "BASE_URL": base_url,
        "AUTH_URL": auth_url,
        "CLIENT_ID": client_id,
        "CLIENT_SECRET": client_secret,
    }

    missing_vars = [var for var, value in required_vars.items() if not value]
    if missing_vars:
        msg = f"Missing required environment variables: {', '.join(missing_vars)}. Please set them in your .env file."
        raise ValueError(msg)

    # Normalize BASE_URL - ensure single trailing slash
    base_url = base_url.rstrip("/") + "/"

    print(f"Connecting to API: {base_url}")
    print("Fetching all workflows...\n")

    async with AsyncApiClient(
        base_url=base_url,
        auth_url=auth_url,
        client_id=client_id,
        client_secret=client_secret,
    ) as client:
        # Get all workflows (SDK handles /v1/ prefix)
        response = await client.get(url="/workflows")

        if isinstance(response, list):
            workflows = response
        elif isinstance(response, dict):
            workflows = response.get("data", [])
        else:
            workflows = []

        if not workflows:
            print("No workflows found.")
        else:
            print(f"Found {len(workflows)} workflow(s):\n")
            print("-" * 80)

            for i, workflow in enumerate(workflows, 1):
                print(f"\n{i}. {workflow.get('name', 'Unnamed Workflow')}")
                print(f"   ID: {workflow.get('id', 'N/A')}")
                print(f"   Description: {workflow.get('description', 'No description')}")
                print(f"   Entrypoint: {workflow.get('entrypoint', 'N/A')}")
                print(f"   Enabled: {workflow.get('enabled', 'N/A')}")

                # Display tags if available
                tags = workflow.get("tags", [])
                if tags:
                    print(f"   Tags: {', '.join(tags)}")

                # Display dependencies if available
                dependencies = workflow.get("dependencies")
                if dependencies:
                    print(f"   Dependencies: {dependencies}")

            print("\n" + "-" * 80)


if __name__ == "__main__":
    asyncio.run(main())
