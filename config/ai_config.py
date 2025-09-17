#!/usr/bin/env python3
"""
AI Configuration Settings
Contains all AI-related parameters and API configurations
"""

# =============================================================================
# GEMINI API CONFIGURATION
# =============================================================================

# Your Gemini API Key - Get it from: https://makersuite.google.com/app/apikey
GEMINI_API_KEY = "AIzaSyA8YIpp3eT_nHkCbCJJkJUy35i90aHTiN4"

# Path to Google Cloud credentials JSON file
# This is the service account key file you downloaded from Google Cloud Console
import os
GOOGLE_APPLICATION_CREDENTIALS = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    'credentials',
    'voicetotextproject-001-1f19a3cbe08c.json'
)

# Your Google Cloud Speech-to-Text API Key - This is no longer needed with service account
# SPEECH_API_KEY = "AIzaSyCEmyRp8geK1QGBieGQ2ii51oGwnG4aV1g"  # You can remove this line

# Gemini API URL (automatically constructed with your API key)
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"

# =============================================================================
# AI MODEL PARAMETERS
# =============================================================================

# Temperature: Controls randomness (0.0 = deterministic, 1.0 = very random)
# Lower values make responses more focused and deterministic
API_TEMPERATURE = 0.7

# Top-K: Limits vocabulary to top K most likely tokens
# Lower values make responses more focused
API_TOP_K = 40

# Top-P: Nucleus sampling parameter (0.0 to 1.0)
# Lower values make responses more focused
API_TOP_P = 0.95

# Maximum output tokens: Limits response length
# Adjust based on your needs (higher = longer responses)
API_MAX_OUTPUT_TOKENS = 100

# API request timeout in seconds
API_TIMEOUT = 30

# =============================================================================
# VOICE RECOGNITION PARAMETERS
# =============================================================================

# Audio timeout for speech recognition (seconds)
AUDIO_TIMEOUT = 1

# Maximum phrase length for speech recognition (seconds)
AUDIO_PHRASE_LIMIT = 3

# Duration to adjust for ambient noise (seconds)
AUDIO_AMBIENT_NOISE_DURATION = 0.5

# =============================================================================
# QUICK VOICE RECOGNITION PARAMETERS (for instant popup)
# =============================================================================

# Faster parameters for the instant popup
QUICK_AUDIO_TIMEOUT = 0.3
QUICK_AUDIO_PHRASE_LIMIT = 1.5
QUICK_AUDIO_AMBIENT_NOISE_DURATION = 0.1

# =============================================================================
# PROMPT TEMPLATES
# =============================================================================

# Default prompt template for text processing
DEFAULT_PROMPT_TEMPLATE = "{command}: \"{text}\""

# System prompt for better AI responses
SYSTEM_PROMPT = """You are a helpful AI assistant that processes text based on user commands. 
Your responses should be:
- Clear and concise
- Directly address the user's request
- Maintain the original context when appropriate
- Be professional and helpful

User command: {command}
Text to process: {text}"""

# =============================================================================
# ERROR MESSAGES
# =============================================================================

ERROR_MESSAGES = {
    "no_api_key": "Error: Please configure your Gemini API key in config/ai_config.py",
    "api_timeout": "Error: API request timed out. Please try again.",
    "api_error": "Error calling Gemini API: {error}",
    "no_response": "Error: No response generated from API.",
    "invalid_response": "Error: Invalid response structure from API.",
    "parse_error": "Error parsing API response: {error}",
    "unexpected_error": "Unexpected error: {error}"
}

# =============================================================================
# VALIDATION FUNCTIONS
# =============================================================================

def validate_config():
    """Validate the AI configuration"""
    errors = []
    
    if GEMINI_API_KEY == "YOUR_GEMINI_API_KEY":
        errors.append("GEMINI_API_KEY is not configured")
    
    if not (0.0 <= API_TEMPERATURE <= 1.0):
        errors.append("API_TEMPERATURE must be between 0.0 and 1.0")
    
    if not (0.0 <= API_TOP_P <= 1.0):
        errors.append("API_TOP_P must be between 0.0 and 1.0")
    
    if API_MAX_OUTPUT_TOKENS <= 0:
        errors.append("API_MAX_OUTPUT_TOKENS must be positive")
    
    if API_TIMEOUT <= 0:
        errors.append("API_TIMEOUT must be positive")
    
    return errors

def get_error_message(error_key, **kwargs):
    """Get formatted error message"""
    if error_key in ERROR_MESSAGES:
        return ERROR_MESSAGES[error_key].format(**kwargs)
    return f"Unknown error: {error_key}"
