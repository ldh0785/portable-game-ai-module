"""Create a source zip and an executable Python zipapp without a package manager."""

import zipfile
from pathlib import Path

base = Path(__file__).resolve().parents[1]
out = base / "dist"
out.mkdir(exist_ok=True)
for suffix in ["zip", "pyz"]:
    path = out / ("game-ai." + suffix)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for src in sorted((base / "game_ai").glob("*.py")):
            archive.write(src, src.relative_to(base).as_posix())
        for src in sorted((base / "game_ai" / "rules").glob("*.json")):
            archive.write(src, src.relative_to(base).as_posix())
        for src in sorted((base / "csharp" / "GameAi").glob("*.cs*")):
            archive.write(src, src.relative_to(base).as_posix())
        for name in (
            "LICENSE",
            "NOTICE",
            "docs/PROTOCOL.md",
            "docs/TRADE_KO.md",
            "docs/TRADE.md",
            "examples/trading/demo.py",
            "game_ai/sample.jsonl",
            "docs/PORTING_KO.md",
            "docs/PORTING.md",
            "docs/TUNING_KO.md",
            "docs/TUNING.md",
            "docs/GUIDE_KO.md",
            "docs/GUIDE.md",
            "docs/STUDIO_KO.md",
            "docs/STUDIO.md",
            "csharp/README.md",
            "examples/node/bridge.mjs",
            "examples/node/live.mjs",
            "examples/luanti/init.lua",
            "examples/luanti/mod.conf",
            "examples/luanti_shop/init.lua",
            "examples/luanti_shop/mod.conf",
            "examples/luanti_shop/README.md",
            "examples/stendhal/game_ai.lua",
            "examples/stendhal/README.md",
            "examples/chatbot/chat.py",
            "examples/npc/my-game.ko.json",
            "examples/npc/my-game.en.json",
            "pyproject.toml",
            "scripts/build_portable.py",
        ):
            archive.write(base / name, name)
        if suffix == "pyz":
            archive.writestr(
                "__main__.py", "from game_ai.bridge import main\nmain()\n"
            )
    print(path)
