# gunicorn.conf.py
# Copyright (c) 2026 Louie Bloomberg
# SPDX-License-Identifier: AGPL-3.0-only

# Gunicorn reads this file automatically when it is started from the project folder.
# Command-line flags such as --workers and --bind still win.

import gc

# Load the app once and share it between the master and its workers instead of loading it twice
preload_app = True
workers = 1


def when_ready(server):
    # Keep the garbage collector from touching, and so un-sharing, everything loaded so far
    gc.collect()
    gc.freeze()
