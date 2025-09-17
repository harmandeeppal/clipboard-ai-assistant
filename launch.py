#!/usr/bin/env python3
"""
AI Text Assistant Launcher
==========================

Simple launcher script for the AI Text Assistant.
This script ensures the correct Python path and launches the main application.
"""

import sys
import os

# Add the src directory to Python path
script_dir = os.path.dirname(os.path.abspath(__file__))
src_dir = os.path.join(script_dir, 'src')
sys.path.insert(0, src_dir)

# Import and run the main application
if __name__ == "__main__":
    try:
        from ai_assistant import main
        main()
    except ImportError as e:
        print(f"Error importing ai_assistant: {e}")
        print("Make sure you're running this from the project root directory.")
        input("Press Enter to exit...")
    except Exception as e:
        print(f"Error launching application: {e}")
        input("Press Enter to exit...")
