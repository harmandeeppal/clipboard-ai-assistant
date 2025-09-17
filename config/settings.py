"""
Configuration settings for the AI Text Assistant
"""

# API Configuration
GEMINI_API_KEY = "AIzaSyA8YIpp3eT_nHkCbCJJkJUy35i90aHTiN4"
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"

# Hotkey Configuration
START_HOTKEY = 'ctrl+alt+right'  # Hotkey to start voice recording
STOP_HOTKEY = 'enter'            # Hotkey to stop voice recording (changed from ctrl+alt+left)

# UI Configuration
POPUP_TITLE = "AI Voice Assistant"
POPUP_BG_COLOR = "#2c3e50"
POPUP_TEXT_COLOR = "#ecf0f1"
POPUP_ACCENT_COLOR = "#3498db"
POPUP_ERROR_COLOR = "#e74c3c"
POPUP_SUCCESS_COLOR = "#27ae60"

# System Tray Configuration
TRAY_ICON_TITLE = "AI Text Assistant"
TRAY_TOOLTIP = "AI Text Assistant - Running"

# Audio Configuration
AUDIO_TIMEOUT = 1
AUDIO_PHRASE_LIMIT = 3
AUDIO_AMBIENT_NOISE_DURATION = 0.5

# API Configuration
API_TIMEOUT = 30
API_TEMPERATURE = 0.7
API_TOP_K = 40
API_TOP_P = 0.95
API_MAX_OUTPUT_TOKENS = 1024
