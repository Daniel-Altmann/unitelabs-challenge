"""Prepare the local team's config without overwriting existing credentials."""
import re
from pathlib import Path


def prepare(root):
    template = (root / ".env.example").read_text(encoding="utf-8-sig")
    for key,value in {"TEAM_NAME":"team-reagent","DEVICE_SET":"sim-7","CLIENT_SECRET":"","OPENAI_API_KEY":""}.items():
        template = re.sub(rf"^{key}=.*$",f"{key}={value}",template,flags=re.M)
    try:
        with (root/".env").open("x", encoding="utf-8") as file:
            file.write(template)
    except FileExistsError:
        pass


if __name__=="__main__":
    prepare(Path(__file__).resolve().parents[1])
