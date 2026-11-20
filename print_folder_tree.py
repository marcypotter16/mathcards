from pathlib import Path

ESCLUDI = {".venv", "__pycache__", ".git", ".gitignore", "cache"}


def genera_albero(percorso: str | Path = ".", escludi: set[str] | None = None) -> str:
    if escludi is None:
        escludi = ESCLUDI

    radice = Path(percorso).resolve()
    righe = [f"{radice.name}/"]

    def _esplora(cartella: Path, prefisso: str = ""):
        elementi = sorted(
            [e for e in cartella.iterdir() if e.name not in escludi],
            key=lambda x: (not x.is_dir(), x.name.lower()),
        )

        for indice, elemento in enumerate(elementi):
            ultimo = indice == len(elementi) - 1
            connettore = "└── " if ultimo else "├── "
            righe.append(f"{prefisso}{connettore}{elemento.name}")

            if elemento.is_dir():
                estensione = "    " if ultimo else "│   "
                _esplora(elemento, prefisso + estensione)

    _esplora(radice)
    return "\n".join(righe)


if __name__ == "__main__":
    albero = genera_albero(".")
    print(albero)
    
    with open("folder_tree.txt", "w", encoding="utf-8") as f:
        f.write(albero)
