#!/usr/bin/env python3
"""
Installation Test Script for AI Text Assistant
==============================================

This script tests if all required dependencies are properly installed
and the application can be imported correctly.
"""

import sys
import os

def test_imports():
    """Test if all required modules can be imported"""
    print("Testing imports...")
    
    # Test core dependencies
    try:
        import keyboard
        print("✅ keyboard - OK")
    except ImportError as e:
        print(f"❌ keyboard - FAILED: {e}")
        return False
    
    try:
        import pyperclip
        print("✅ pyperclip - OK")
    except ImportError as e:
        print(f"❌ pyperclip - FAILED: {e}")
        return False
    
    try:
        import requests
        print("✅ requests - OK")
    except ImportError as e:
        print(f"❌ requests - FAILED: {e}")
        return False
    
    try:
        import tkinter
        print("✅ tkinter - OK")
    except ImportError as e:
        print(f"❌ tkinter - FAILED: {e}")
        return False
    
    try:
        import speech_recognition
        print("✅ speech_recognition - OK")
    except ImportError as e:
        print(f"❌ speech_recognition - FAILED: {e}")
        return False
    
    try:
        import pyaudio
        print("✅ pyaudio - OK")
    except ImportError as e:
        print(f"❌ pyaudio - FAILED: {e}")
        return False
    
    # Test optional dependencies
    try:
        import pystray
        from PIL import Image
        print("✅ pystray & PIL - OK (system tray available)")
    except ImportError as e:
        print(f"⚠️  pystray/PIL - NOT AVAILABLE: {e}")
        print("   System tray functionality will be disabled")
    
    return True

def test_config():
    """Test if configuration can be loaded"""
    print("\nTesting configuration...")
    
    # Add config directory to path
    config_path = os.path.join(os.path.dirname(__file__), 'config')
    sys.path.insert(0, config_path)
    
    try:
        from settings import GEMINI_API_KEY, START_HOTKEY, STOP_HOTKEY
        print("✅ Configuration loaded - OK")
        
        if GEMINI_API_KEY == "YOUR_GEMINI_API_KEY":
            print("⚠️  API key not configured - update config/settings.py")
        else:
            print("✅ API key configured - OK")
            
        print(f"   Start hotkey: {START_HOTKEY}")
        print(f"   Stop hotkey: {STOP_HOTKEY}")
        
    except ImportError as e:
        print(f"❌ Configuration - FAILED: {e}")
        return False
    
    return True

def test_application():
    """Test if the main application can be imported"""
    print("\nTesting application import...")
    
    # Add src directory to path
    src_path = os.path.join(os.path.dirname(__file__), 'src')
    sys.path.insert(0, src_path)
    
    try:
        import ai_assistant
        print("✅ Main application - OK")
    except ImportError as e:
        print(f"❌ Main application - FAILED: {e}")
        return False
    
    return True

def main():
    """Run all tests"""
    print("=" * 50)
    print("AI Text Assistant - Installation Test")
    print("=" * 50)
    
    all_passed = True
    
    # Test imports
    if not test_imports():
        all_passed = False
    
    # Test configuration
    if not test_config():
        all_passed = False
    
    # Test application
    if not test_application():
        all_passed = False
    
    print("\n" + "=" * 50)
    if all_passed:
        print("✅ All tests passed! The application should work correctly.")
        print("\nTo run the application:")
        print("  python launch.py")
        print("  or")
        print("  launch.bat (Windows)")
    else:
        print("❌ Some tests failed. Please check the errors above.")
        print("\nTo install missing dependencies:")
        print("  pip install -r requirements.txt")
    print("=" * 50)

if __name__ == "__main__":
    main()
