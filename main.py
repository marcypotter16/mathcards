"""Launch Mathcards and retain diagnostics for standalone Windows launches."""

import faulthandler
import sys
import traceback
from datetime import datetime

from mathcards.settings import CACHE_DIR, IS_COMPILED


def run():
    def launch():
        from mathcards.preview import main

        main()

    if not IS_COMPILED or sys.platform != "win32":
        launch()
        return

    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        log = (CACHE_DIR / "mathcards.log").open("a", encoding="utf-8", buffering=1)
    except OSError:
        launch()
        return

    with log:
        stdout, stderr = sys.stdout, sys.stderr
        if stdout is None:
            sys.stdout = log
        if stderr is None:
            sys.stderr = log
        print(f"\nMathcards started at {datetime.now().isoformat(timespec='seconds')}", file=log)
        faulthandler.enable(file=log)
        try:
            launch()
        except Exception:
            traceback.print_exc(file=log)
            raise
        finally:
            faulthandler.disable()
            sys.stdout, sys.stderr = stdout, stderr

if __name__ == "__main__":
    run()
