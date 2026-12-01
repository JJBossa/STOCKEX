"""Identifica el arranque del servicio antes de crear el maestro de Gunicorn."""

import os
import sys
from uuid import uuid4


def main():
    os.environ["STOCKEX_WEB_BOOT_ID"] = uuid4().hex
    argumentos = sys.argv[1:]
    if os.environ.get("SOPORTE_SUPABASE_URL"):
        # Reserve HTTP capacity for operations while up to three Storage calls are active.
        argumentos = ["--threads", "5", *argumentos]
    os.execvp("gunicorn", ["gunicorn", *argumentos, "control_stock.wsgi:application"])


if __name__ == "__main__":
    main()
