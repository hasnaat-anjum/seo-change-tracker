"""Allow ``python -m seo_change_tracker`` to run the CLI."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
