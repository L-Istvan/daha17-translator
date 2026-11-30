"""Méretkorlátos szöveges napló: aktív fájl és két mentés, fájlonként 10 MiB.

Egy adatkönyvtárhoz egyszerre egy feldolgozó tartozhat.
"""
import logging
from logging.handlers import RotatingFileHandler

MAX_BYTES = 10 * 1024 * 1024


def append_log(path, line, *, max_bytes=MAX_BYTES):
    handler = RotatingFileHandler(path, maxBytes=max_bytes, backupCount=2, encoding='utf-8')
    try:
        handler.setFormatter(logging.Formatter('%(message)s'))
        # Közvetlen handle: az írási hibák ne tűnjenek el a logging stderr ágában.
        record = logging.LogRecord('pipeline', logging.INFO, '', 0, line, (), None)
        if handler.shouldRollover(record):
            handler.doRollover()
        handler.stream.write(handler.format(record) + '\n')
        handler.flush()
    finally:
        handler.close()
