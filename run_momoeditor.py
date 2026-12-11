"""PyInstaller でアプリにまとめるときの入口。"""

import sys

from momoeditor.app import main

if __name__ == "__main__":
    sys.exit(main())
