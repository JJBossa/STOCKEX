"""Identifica el arranque del servicio antes de crear el maestro de Gunicorn."""

import os
import sys
from uuid import uuid4


def main():
    os.environ["STOCKEX_WEB_BOOT_ID"] = uuid4().hex
    os.execvp("gunicorn", ["gunicorn", *sys.argv[1:], "control_stock.wsgi:application"])


if __name__ == "__main__":
    main()
