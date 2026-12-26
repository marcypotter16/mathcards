import json
import subprocess
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from re import search
from typing import Any, Self
from uuid import NAMESPACE_DNS, uuid4, uuid5

from mathcards.settings import ASSET_DIR, BUNDLED_TYPST, FORMULA_SEED_DIR, IS_COMPILED


@dataclass(frozen=True)
class FormulaResult:
    name: str
    png_path: Path
    success: bool
    return_code: int
    stdout: str
    stderr: str
    # Mantiene le coordinate esatte (x, y, width, height) in punti (pt) per ogni elemento tracciato
    layout_data: dict[str, dict[str, float]] = field(default_factory=dict)


class TypstFormulaRenderer:

    def __init__(
        self,
        cache_directory: Path | str = "cache",
        padding_pt: float = 1.0,
        *,
        typst_executable: Path | str | None = None,
        seed_directory: Path = FORMULA_SEED_DIR,
    ) -> None:
        self.cache_directory = Path(cache_directory)
        self.padding_pt = padding_pt
        self.seed_directory = seed_directory
        if typst_executable is None:
            typst_executable = BUNDLED_TYPST if IS_COMPILED or BUNDLED_TYPST.is_file() else "typst"
        self.typst_executable = str(typst_executable)
        self.font_options = ["--font-path", str(ASSET_DIR / "fonts"), "--ignore-system-fonts"]
        self.executor = ThreadPoolExecutor(
            max_workers=2,
            thread_name_prefix="typst",
        )
        self.pending: dict[str, Future[FormulaResult]] = {}

    def _formula_source(
        self,
        formula:        str,
        frac_inline:    bool = True,
        query_block:    str | None = None,  # Accetta direttamente l'intero blocco magico Typst
        custom_header:  str | None = None   # Accetta un header personalizzato
    )                   -> str:
        # 1. Configurazione della testata fissa
        header = (
            "#set page("
            "width: auto, height: auto, "
            f"margin: {self.padding_pt}pt, fill: none"
            ")\n"
            "#set text(size: 12pt, fill: white)\n"
            f"#set math.frac(style: \"{'horizontal' if frac_inline else 'skewed'}\")\n\n"
        ) if custom_header is None else custom_header + "\n"

        # Se viene passato un blocco di query, definiamo anche la macro di target in cima per comodità
        if query_block:
            header += (
                "// Macro generata per tracciare la geometria esatta dei singoli elementi\n"
                "#let target(id, body) = context [\n"
                "  #body\n"
                "  #metadata((\n"
                "    width: measure(body).width / 1pt,\n"
                "    height: measure(body).height / 1pt\n"
                "  ))#label(id)\n"
                "]\n\n"
            )

        # Se c'è un blocco magico, lo appendiamo in fondo
        footer = f"\n{query_block}\n" if query_block else ""

        return f"{header}{formula}{footer}"

    def _cached_result(self, name: str, ppi: int, source: str, query_block: str | None) -> FormulaResult | None:
        for directory in (self.cache_directory, self.seed_directory):
            cached = self._read_cached(directory / f"{name}@{ppi}ppi", name, source, query_block)
            if cached is not None:
                return cached
        return None

    @staticmethod
    def _read_cached(stem: Path, name: str, source: str, query_block: str | None) -> FormulaResult | None:
        png_path = stem.with_suffix(".png")
        try:
            if stem.with_suffix(".typ").read_text(encoding="utf-8") != source:
                return None
            # Reject empty or interrupted PNG writes.
            with png_path.open("rb") as png:
                if png.read(8) != b"\x89PNG\r\n\x1a\n":
                    return None
                png.seek(-12, 2)
                if png.read() != b"\x00\x00\x00\x00IEND\xaeB\x60\x82":
                    return None
            layout_data = {}
            if query_block:
                layout_data = json.loads(stem.with_suffix(".json").read_text(encoding="utf-8"))
                if not isinstance(layout_data, dict):
                    return None
            return FormulaResult(name, png_path, True, 0, "", "", layout_data)
        except (OSError, ValueError):
            return None

    def compile_formula(
        self,
        formula: str,
        name: str,
        ppi: int,
        frac_inline: bool = True,
        query_block: str | None = None,
        custom_header: str | None = None,
    ) -> FormulaResult:
        typst_code = self._formula_source(formula, frac_inline, query_block, custom_header)
        cached = self._cached_result(name, ppi, typst_code, query_block)
        if cached is not None:
            return cached
        self.cache_directory.mkdir(parents=True, exist_ok=True)
        typ_path = self.cache_directory / f"{name}@{ppi}ppi.typ"
        png_path = self.cache_directory / f"{name}@{ppi}ppi.png"
        layout_path = self.cache_directory / f"{name}@{ppi}ppi.json"
        # A failed compile must not leave an older image paired with new source.
        png_path.unlink(missing_ok=True)
        layout_path.unlink(missing_ok=True)
        typ_path.write_text(typst_code, encoding="utf-8")
        temporary_png = png_path.with_name(f"{name}-{uuid4()}.png")
        process: subprocess.CompletedProcess[str] | None = None

        try:
            # 2. Compilazione dell'immagine PNG
            process = subprocess.run(
                [
                    self.typst_executable,
                    "compile",
                    str(typ_path),
                    str(temporary_png),
                    "--ppi",
                    str(ppi),
                    *self.font_options,
                ],
                check=False,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=30,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as error:
            return FormulaResult(
                name=name,
                png_path=png_path,
                success=False,
                return_code=-1,
                stdout="",
                stderr=f"Could not start Typst: {error}",
            )
        except subprocess.TimeoutExpired as error:
            return FormulaResult(
                name=name,
                png_path=png_path,
                success=False,
                return_code=-1,
                stdout=error.stdout or "",  # type: ignore
                stderr=f"Typst timed out: {error.stderr or ''}",
            )
        finally:
            # Publish only a completed image. Partial output is never a cache hit.
            if temporary_png.is_file():
                if process is not None and process.returncode == 0:
                    temporary_png.replace(png_path)
                else:
                    temporary_png.unlink()

        assert process is not None
        # 3. Estrazione dei dati (Solo se l'utente ha iniettato un blocco magico e la compilazione è riuscita)
        layout_data = {}
        query_json: list[dict[str, Any]]
        if query_block and process.returncode == 0 and png_path.is_file():
            # Estraggo automaticamente il nome della label dal blocco magico usando una regex (es: <layout_data> -> layout_data)
            label_match = search(r"<([a-zA-Z0-9_-]+)>", query_block)

            if label_match:
                label_name = label_match.group(1)
                try:
                    query_process = subprocess.run(
                        [
                            self.typst_executable,
                            "query",
                            str(typ_path),
                            f"<{label_name}>",
                            *self.font_options,
                        ],
                        check=False,
                        stdin=subprocess.DEVNULL,
                        capture_output=True,
                        text=True,
                        timeout=10,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    if (
                        query_process.returncode == 0
                        and query_process.stdout.strip()
                    ):
                        query_json = json.loads(query_process.stdout)
                        if (
                            isinstance(query_json, list)
                            and len(query_json) > 0
                        ):
                            layout_data = query_json[0].get("value", {})
                            temporary_layout = layout_path.with_name(f"{name}-{uuid4()}.json")
                            temporary_layout.write_text(json.dumps(layout_data), encoding="utf-8")
                            temporary_layout.replace(layout_path)
                except Exception:  # noqa: BLE001
                    layout_data = {}

        return FormulaResult(
            name=name,
            png_path=png_path,
            success=process.returncode == 0 and png_path.is_file(),
            return_code=process.returncode,
            stdout=process.stdout,
            stderr=process.stderr,
            layout_data=layout_data,
        )

    def queue_formula(
        self, 
        formula:        str, 
        ppi:            int, 
        frac_inline:    bool = True, 
        query_block:    str | None = None,
        custom_header:  str | None = None
    ) -> Future[FormulaResult]:
        source = self._formula_source(formula, frac_inline, query_block, custom_header)
        name = str(uuid5(NAMESPACE_DNS, json.dumps([source, ppi])))
        existing = self.pending.get(name)
        if existing is not None:
            if not existing.done() or (existing.exception() is None and existing.result().success):
                return existing

        cached = self._cached_result(name, ppi, source, query_block)
        if cached is not None:
            future: Future[FormulaResult] = Future()
            future.set_result(cached)
            self.pending[name] = future
            return future

        future = self.executor.submit(
            self.compile_formula, formula, name, ppi, frac_inline=frac_inline, query_block=query_block, custom_header=custom_header
        )
        self.pending[name] = future
        return future

    def shutdown(self) -> None:
        self.executor.shutdown(wait=True)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.shutdown()
