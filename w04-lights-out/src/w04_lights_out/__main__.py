import asyncio
from .workflow import lights_out_flow

def main():
    asyncio.run(lights_out_flow())
