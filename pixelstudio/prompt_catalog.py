"""Catálogo de instruções em texto, independente da interface."""
from dataclasses import dataclass
from pathlib import Path
import unicodedata


BUNDLED_PROMPTS = Path(__file__).with_name("prompts")
MAX_PROMPT_BYTES = 64 * 1024


@dataclass(frozen=True)
class Prompt:
    filename: str
    personal: bool
    title: str
    summary: str
    text: str

    @property
    def is_example(self):
        return not self.personal and self.filename == "17-gato-cavaleiro.txt"


def search_key(text):
    return "".join(
        char for char in unicodedata.normalize("NFD", text.casefold())
        if not unicodedata.combining(char)
    )


def personal_directory(workspace, create=False):
    directory = Path(workspace).resolve() / "local" / "prompts"
    if directory.resolve() != directory:
        raise ValueError("A pasta de prompts pessoais não pode apontar para outra pasta.")
    if create:
        directory.mkdir(parents=True, exist_ok=True)
    return directory


def _read_prompt(path, personal):
    if path.resolve().parent != path.parent or path.is_symlink() or not path.is_file():
        raise ValueError("O prompt precisa ser um arquivo regular na pasta do catálogo.")
    with path.open("rb") as source:
        raw = source.read(MAX_PROMPT_BYTES + 1)
    if len(raw) > MAX_PROMPT_BYTES:
        raise ValueError("O prompt excede 64 KiB.")
    try:
        lines = raw.decode("utf-8-sig").splitlines()
    except UnicodeError as error:
        raise ValueError("Salve o arquivo como texto UTF-8.") from error
    separator = next((i for i, line in enumerate(lines) if line.strip() == "PROMPT"), len(lines))
    header = [line.strip() for line in lines[:separator] if line.strip()]
    body = "\n".join(lines[separator + 1:]).strip()
    if len(header) != 2 or not body or "\x00" in body or any("\x00" in line for line in header):
        raise ValueError("Use um nome, um resumo e o texto após a linha PROMPT.")
    return Prompt(path.name, personal, *header, body)


def load_catalog(workspace, *, include_personal=True):
    prompts = []
    issues = []
    locations = [(BUNDLED_PROMPTS.resolve(), False)]
    if include_personal:
        try:
            locations.append((personal_directory(workspace), True))
        except (OSError, RuntimeError, ValueError) as error:
            issues.append(str(error))
    for directory, is_personal in locations:
        try:
            files = sorted(directory.iterdir(), key=lambda path: path.name.casefold())
        except FileNotFoundError:
            if not is_personal:
                issues.append("A pasta de prompts do estúdio não foi encontrada.")
            continue
        except OSError:
            issues.append("Não foi possível ler a pasta " + ("pessoal." if is_personal else "do estúdio."))
            continue
        for path in files:
            if path.suffix.lower() != ".txt":
                continue
            try:
                prompts.append(_read_prompt(path, is_personal))
            except (OSError, RuntimeError, ValueError) as error:
                if isinstance(error, (OSError, RuntimeError)):
                    issues.append(f"{path.name} — não foi possível ler o arquivo.")
                else:
                    issues.append(f"{path.name} — {error}")
    return prompts, issues
