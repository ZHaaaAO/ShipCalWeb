# -*- coding: utf-8 -*-
"""
Ship Structure Calculator - Desktop GUI Launcher
=============================================================================
Entry point forwarder to apps.desktop_gui.main_window.main()
"""
import sys
import os

# Ensure project root is in sys.path
_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from apps.desktop_gui.main_window import main

if __name__ == "__main__":
    main()
