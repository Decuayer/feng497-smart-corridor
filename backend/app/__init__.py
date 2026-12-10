import logging

# Configured here, before any submodule runs, so warnings raised at import time (auth settings)
# get a level and a logger name.
logging.basicConfig(level=logging.INFO)
