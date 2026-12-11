"""Prepare and verify the offline model bundle before a runtime deployment."""
import argparse
import hashlib
from pathlib import Path
from shutil import copyfileobj
from urllib.request import urlopen

QWEN = "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/bc640142c66e1fdd12af0bd68f40445458f3869b"
MINILM = (
    "https://huggingface.co/Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q/"
    "resolve/faf4aa4225822f3bc6376869cb1164e8e3feedd0"
)
LLM = {"Qwen3-4B-Q4_K_M.gguf": "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5"}
EMBEDDING = {
    "config.json": "c8ec081fdad2df991bf5abbf18418fec7a5cdaa421f60ffb060a30040b8c376f",
    "model_optimized.onnx": "634d0f66c29dc934c8fa72b8a4fe91dd4d420a22f1d82a241058d4316e659a99",
    "special_tokens_map.json": "8c785abebea9ae3257b61681b4e6fd8365ceafde980c21970d001e834cf10835",
    "tokenizer.json": "fa685fc160bbdbab64058d4fc91b60e62d207e8dc60b9af5c002c5ab946ded00",
    "tokenizer_config.json": "0666eebf692422757e1dddf3c9fb1ded73ba3dc726c5828671fc89e45bf3609f",
}


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare(base: str, directory: Path, files: dict[str, str], verify_only: bool) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, digest in files.items():
        path = directory / name
        if not path.exists():
            if verify_only:
                raise FileNotFoundError(path)
            temporary = path.with_suffix(path.suffix + ".download")
            with urlopen(f"{base}/{name}", timeout=90) as response, temporary.open("wb") as stream:
                copyfileobj(response, stream)
            if checksum(temporary) != digest:
                raise ValueError(f"{temporary}: SHA-256 mismatch")
            temporary.replace(path)
        if checksum(path) != digest:
            raise ValueError(f"{path}: SHA-256 mismatch")
        print(f"{path}  {path.stat().st_size} bytes  {digest}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=["llm", "embedding"])
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "models"
    if args.only != "embedding":
        prepare(QWEN, root, LLM, args.verify_only)
    if args.only != "llm":
        prepare(MINILM, root / "embedding", EMBEDDING, args.verify_only)


if __name__ == "__main__":
    main()
