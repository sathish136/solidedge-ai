"""Run the wtt_design package from anywhere: python <plugin>/wtt.py <command> ...  (see python wtt.py -h)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wtt_design.cli import main  # noqa: E402

sys.exit(main())
