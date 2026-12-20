#!/usr/bin/env python
"""命令行入口：py run.py "https://tieba.baidu.com/p/1234567890" """

from tieba_extractor.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
