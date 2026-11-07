#!/usr/bin/env python

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from bot.bot import run_bot

if __name__ == '__main__':
    print("Starting TutorDesk Telegram Bot...")
    run_bot()