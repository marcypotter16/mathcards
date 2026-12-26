"""Generate bundled cache entries with the same Typst inputs as the game."""

import argparse
from json import dumps
from pathlib import Path

from mathematics.ring import ZZ
from mathcards.card_visual import CARD_STYLES, Formula, appearance
from mathcards.formula_renderer import TypstFormulaRenderer
from mathcards.headless.card_catalog import ALL_BASE_CARDS
from mathcards.inline_math import InlineMath
from mathcards.main_menu_animation import GREEK, SYMBOLS
from mathcards.menu import MainMenuState
from mathcards.rules_overlay import RulesOverlay


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--typst", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    executable = args.typst.resolve(strict=True)
    output = args.output.resolve()

    with TypstFormulaRenderer(output, typst_executable=executable, seed_directory=output) as renderer:
        jobs = {}

        def remember(source, formula):
            jobs[formula.future] = source

        def queue(source, **options):
            remember(source, Formula(renderer, source, **options))

        queue(MainMenuState.TITLE_SOURCE, fill="#ffffff")
        for _, source, _ in MainMenuState.ITEMS:
            for name in CARD_STYLES:
                queue(source.replace("{style}", dumps(name.replace("-", " "))), fill="#ffffff", margin_pt=0.5)
        for source in (*GREEK, *SYMBOLS, *(str(number) for number in range(100))):
            queue(source, fill="#ffffff", margin_pt=0.5)
        queue(ZZ().typst_str)
        queue('bb("CRing")')

        inline = InlineMath(renderer)
        for value in (RulesOverlay.GOAL, RulesOverlay.TURN, *RulesOverlay.CASH_IN):
            inline.prepare(value)
        fills = {style.FORMULA_FILL for style in CARD_STYLES.values()}
        for cards in ALL_BASE_CARDS.values():
            for card in cards.values():
                _, formula, _, _, _ = appearance(card)
                for fill in fills:
                    queue(formula, fill=fill, margin_pt=0.5)
                inline.prepare(card.description)
                inline.prepare(card.comment)
        for run in inline.formulas.values():
            remember(run.source, run.formula)

        failed = []
        for future, source in jobs.items():
            assert future is not None
            result = future.result()
            if not result.success:
                failed.append(source)
                print(f"{source!r}: {result.stderr}", flush=True)
        if failed:
            raise SystemExit(f"{len(failed)} static formulas failed to compile.")
        print(f"Prepared {len(jobs)} Typst formulas in {output}")


if __name__ == "__main__":
    main()
