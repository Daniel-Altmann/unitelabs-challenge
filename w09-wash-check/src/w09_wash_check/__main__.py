import asyncio
from .workflow import photometry_flow

def main():
    asyncio.run(photometry_flow())
