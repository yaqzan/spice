"""Runs before `spice` is imported, which is when the rack file is read."""

import os
from pathlib import Path

# A folder that doesn't exist: the tests describe the example rack, so they must not
# read the installer's own data/rack.toml.
os.environ['SPICE_DATA_DIR'] = str(Path(__file__).parent / 'no-such-data')
