import asyncio
import contextlib
import os
from pathlib import Path

from dotenv import load_dotenv
from unitelabs.sdk import AsyncApiClient
from unitelabs.sdk.core.error.client_error import TransportError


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

    async with AsyncApiClient(
        base_url=base_url,
        auth_url=auth_url,
        client_id=client_id,
        client_secret=client_secret,
    ) as client:
        # Get all workflows
        print("Fetching all workflows...\n")
        workflows_response = await client.get(url="/workflows")
        if isinstance(workflows_response, list):
            workflows = workflows_response
        elif isinstance(workflows_response, dict):
            workflows = workflows_response.get("data", [])
        else:
            workflows = []

        if not workflows:
            print("No workflows found.")
            return

        # Display workflows
        print(f"Found {len(workflows)} workflow(s):\n")
        print("-" * 80)

        for i, workflow in enumerate(workflows, 1):
            print(f"{i}. {workflow.get('name', 'Unnamed Workflow')}")
            print(f"   ID: {workflow.get('id', 'N/A')}")
            print(f"   Description: {workflow.get('description', 'No description')}")
            print(f"   Entrypoint: {workflow.get('entrypoint', 'N/A')}")

            # Display tags if available
            tags = workflow.get("tags", [])
            if tags:
                print(f"   Tags: {', '.join(tags)}")
            print()

        print("-" * 80)

        # Ask user to select a workflow
        while True:
            try:
                selection = input(f"\nSelect a workflow to run (1-{len(workflows)}) or 'q' to quit: ").strip()

                if selection.lower() == "q":
                    print("Exiting...")
                    return

                index = int(selection) - 1
                if 0 <= index < len(workflows):
                    selected_workflow = workflows[index]
                    break
                print(f"Please enter a number between 1 and {len(workflows)}")
            except ValueError:
                print("Invalid input. Please enter a number or 'q' to quit.")

        workflow_id = selected_workflow.get("id")
        workflow_name = selected_workflow.get("name", "Unnamed Workflow")

        print(f"\nSelected: {workflow_name} (ID: {workflow_id})")

        # Ask for run name
        run_name = input("Enter a name for this run (or press Enter for default): ").strip()
        if not run_name:
            run_name = f"Run from python - {workflow_name}"

        # Ask for parameters
        print("\nEnter parameters as key=value pairs (press Enter without input to finish):")
        print("  Boolean values: True/False  |  Numbers: 42, 3.14  |  Strings: anything else")
        parameters = {}
        while True:
            param_input = input("Parameter (key=value): ").strip()
            if not param_input:
                break

            if "=" in param_input:
                key, value = param_input.split("=", 1)
                value = value.strip()
                # Coerce to appropriate JSON types
                if value.lower() == "true":
                    value = True
                elif value.lower() == "false":
                    value = False
                elif value.isdigit():
                    value = int(value)
                else:
                    with contextlib.suppress(ValueError):
                        value = float(value)
                parameters[key.strip()] = value
            else:
                print("Invalid format. Use key=value")

        # Show what parameters will be sent
        if parameters:
            print(f"Using parameters: {parameters}")
        else:
            print("No parameters provided - using workflow defaults")

        # Create a workflow run
        print("\nTriggering workflow run...")
        try:
            response = await client.post(
                url=f"/workflows/{workflow_id}/runs",
                json={"name": run_name, "parameters": parameters},
            )

            print("\nWorkflow run created successfully!")
            print("-" * 80)
            print(f"Run ID: {response.get('id', 'N/A')}")
            print(f"Run Name: {response.get('name', 'N/A')}")
            print(f"State: {response.get('state', {}).get('name', 'N/A')}")
            print(f"Parameters: {response.get('parameters', {})}")
            print("-" * 80)
        except TransportError as e:
            print(f"\nError triggering workflow: {e}")
            # Extract response body from the underlying httpx error if available
            if e.__cause__ and hasattr(e.__cause__, "response"):
                print(f"Response body: {e.__cause__.response.text}")
            raise


if __name__ == "__main__":
    asyncio.run(main())
