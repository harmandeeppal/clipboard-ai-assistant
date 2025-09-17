"""
Project Orator - Minimal Working Version
----------------------------------------
A lightweight voice-to-text and AI text enhancement tool.
"""

import os
import sys
import io
import time
import json
import keyboard
import pyperclip
import threading
import pyaudio
from google.cloud import speech
from google.oauth2 import service_account
from dotenv import load_dotenv
from pynput import keyboard as pynput_keyboard
import requests

# Add the project root directory to Python path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from config.ai_config import GEMINI_API_KEY, GOOGLE_APPLICATION_CREDENTIALS, GEMINI_API_URL, API_TEMPERATURE

# Load environment variables
load_dotenv()

# Configuration
CONFIG = {
    'hotkey_dictate': 'ctrl+alt+space',
    'hotkey_refine': 'ctrl+alt+right',
    'gemini_api_key': GEMINI_API_KEY,
    'google_application_credentials': GOOGLE_APPLICATION_CREDENTIALS,
    'gemini_api_url': GEMINI_API_URL if 'GEMINI_API_URL' in locals() else 'https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent',
    'temperature': API_TEMPERATURE if 'API_TEMPERATURE' in locals() else 0.7,
    'status_timeout': 3,
}

# Set Google Application Credentials environment variable
if CONFIG['google_application_credentials'] and os.path.exists(CONFIG['google_application_credentials']):
    os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = CONFIG['google_application_credentials']

# Print debug info
print("Configuration loaded from ai_config.py")
print(f"Gemini API Key: {'Set' if GEMINI_API_KEY else 'Not set'}")
print(f"Google Application Credentials: {'Set' if CONFIG.get('google_application_credentials') else 'Not set'}")

# Global state
state = {
    'is_listening': False,
    'recognizer': None,
    'speech_client': None,
    'status_message': 'Ready',
    'status_expiry': 0,
}

def show_status(message, duration=3):
    """Show a status message in the console."""
    global state
    state['status_message'] = message
    state['status_expiry'] = time.time() + duration
    print(f"\n[STATUS] {message}")

def get_selected_text():
    """Get the currently selected text using clipboard."""
    try:
        original = pyperclip.paste()
        pyperclip.copy('')  # Clear clipboard
        time.sleep(0.1)
        keyboard.press_and_release('ctrl+c')
        time.sleep(0.2)  # Give time for clipboard operation
        selected = pyperclip.paste()
        pyperclip.copy(original)  # Restore original
        return selected.strip() if selected else None
    except Exception as e:
        show_status(f"Error: {str(e)}", 5)
        return None

def initialize_speech_client():
    """Initialize the Google Cloud Speech client."""
    try:
        if state['speech_client'] is None:
            credentials = service_account.Credentials.from_service_account_file(
                CONFIG['google_application_credentials'],
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )
            state['speech_client'] = speech.SpeechClient(credentials=credentials)
        return state['speech_client']
    except Exception as e:
        print(f"Error initializing speech client: {e}")
        return None

def transcribe_audio(audio_data, sample_rate=16000):
    """Transcribe audio using Google Cloud Speech-to-Text."""
    try:
        client = initialize_speech_client()
        if not client:
            return None
            
        audio = speech.RecognitionAudio(content=audio_data)
        config = speech.RecognitionConfig(
            encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
            sample_rate_hertz=sample_rate,
            language_code="en-US",
        )
        
        response = client.recognize(config=config, audio=audio)
        if response.results:
            return response.results[0].alternatives[0].transcript
    except Exception as e:
        print(f"Error in transcription: {e}")
    return None

def call_gemini(prompt, text):
    """Call Gemini API to process text with improved error handling."""
    if not CONFIG.get('gemini_api_key'):
        show_status("Error: Gemini API key not configured. Please check your ai_config.py file.", 5)
        return None

    # Construct the API URL
    base_url = CONFIG.get('gemini_api_url', 'https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent')
    api_key = CONFIG['gemini_api_key']
    
    # Ensure the URL has the API key
    if 'key=' not in base_url:
        url = f"{base_url}?key={api_key}"
    else:
        url = base_url
    
    # Create a clear instruction for the model
    full_prompt = f"""Please process the following text according to this instruction:
    
    {prompt}
    
    Here is the text to process:
    {text}
    
    Please provide only the processed text without any additional commentary or formatting.
    """
    
    try:
        show_status("Sending request to Gemini API...")
        response = requests.post(
            url,
            json={
                "contents": [{"parts": [{"text": full_prompt}]}],
                "generationConfig": {
                    "temperature": CONFIG.get('temperature', 0.7),
                    "maxOutputTokens": 1000,
                }
            },
            timeout=30
        )
        
        if response.status_code == 200:
            result = response.json()
            # Extract the response text safely
            try:
                if 'candidates' in result and len(result['candidates']) > 0:
                    if 'content' in result['candidates'][0]:
                        if 'parts' in result['candidates'][0]['content']:
                            if len(result['candidates'][0]['content']['parts']) > 0:
                                return result['candidates'][0]['content']['parts'][0].get('text', '').strip()
                show_status("Unexpected API response format", 5)
                return None
            except Exception as e:
                show_status(f"Error processing API response: {str(e)}", 5)
                return None
        else:
            error_msg = f"API Error: {response.status_code}"
            try:
                error_details = response.json()
                if 'error' in error_details and 'message' in error_details['error']:
                    error_msg += f" - {error_details['error']['message']}"
            except:
                error_msg += f" - {response.text}"
            show_status(error_msg, 5)
            return None
            
    except requests.exceptions.Timeout:
        show_status("Request timed out. Please try again.", 5)
        return None
    except requests.exceptions.RequestException as e:
        show_status(f"Network error: {str(e)}", 5)
        return None
    except Exception as e:
        show_status(f"Unexpected error: {str(e)}", 5)
        return None

def on_dictate():
    """Handle dictate hotkey press with improved speech recognition."""
    if state['is_listening']:
        return
        
    state['is_listening'] = True
    show_status("Listening... (Speak now)")
    
    try:
        # Audio recording parameters
        FORMAT = pyaudio.paInt16
        CHANNELS = 1
        RATE = 16000
        CHUNK = 1024
        RECORD_SECONDS = 10  # Maximum recording time
        
        # Initialize PyAudio
        audio = pyaudio.PyAudio()
        
        # Start recording
        stream = audio.open(
            format=FORMAT,
            channels=CHANNELS,
            rate=RATE,
            input=True,
            frames_per_buffer=CHUNK
        )
        
        frames = []
        
        # Record until user stops or timeout
        print("Recording... (press ESC to stop)")
        for i in range(0, int(RATE / CHUNK * RECORD_SECONDS)):
            if keyboard.is_pressed('esc'):  # Allow early stopping with ESC key
                break
            data = stream.read(CHUNK, exception_on_overflow=False)
            frames.append(data)
        
        print("Processing your speech...")
        
        # Stop and close the stream
        stream.stop_stream()
        stream.close()
        audio.terminate()
        
        # Convert audio data to bytes
        audio_data = b''.join(frames)
        
        # Transcribe the audio
        text = transcribe_audio(audio_data, RATE)
        
        if text:
            # Type out the recognized text
            keyboard.write(text + " ")
            show_status("Dictation complete")
        else:
            show_status("Could not transcribe audio", 3)
            
    except Exception as e:
        show_status(f"Error: {str(e)}", 5)
    finally:
        state['is_listening'] = False

def on_refine():
    """Handle refine hotkey press with improved text selection and speech recognition."""
    if state['is_listening']:
        return
        
    show_status("Getting selected text...")
    
    # Get selected text with retry mechanism
    selected_text = None
    for _ in range(3):  # Try up to 3 times
        selected_text = get_selected_text()
        if selected_text:
            break
        time.sleep(0.2)
    
    if not selected_text:
        show_status("No text selected. Please select text first.", 3)
        return
    
    show_status(f"Selected {len(selected_text)} characters. Listening for command... (Speak now)")
    
    try:
        # Audio recording parameters
        FORMAT = pyaudio.paInt16
        CHANNELS = 1
        RATE = 16000
        CHUNK = 1024
        RECORD_SECONDS = 10  # Maximum recording time
        
        # Initialize PyAudio
        audio = pyaudio.PyAudio()
        
        # Start recording
        stream = audio.open(
            format=FORMAT,
            channels=CHANNELS,
            rate=RATE,
            input=True,
            frames_per_buffer=CHUNK
        )
        
        frames = []
        
        # Record until user stops or timeout
        print("Recording... (press ESC to stop)")
        for i in range(0, int(RATE / CHUNK * RECORD_SECONDS)):
            if keyboard.is_pressed('esc'):  # Allow early stopping with ESC key
                break
            data = stream.read(CHUNK, exception_on_overflow=False)
            frames.append(data)
        
        print("Processing your command...")
        
        # Stop and close the stream
        stream.stop_stream()
        stream.close()
        audio.terminate()
        
        # Convert audio data to bytes
        audio_data = b''.join(frames)
        
        # Transcribe the audio
        command = transcribe_audio(audio_data, RATE)
        
        if command:
            command = command.strip()
            show_status(f"Command: '{command}'. Processing...")
            
            # Call Gemini with the command and selected text
            result = call_gemini(command, selected_text)
            
            if result:
                # Replace the selected text with the result
                keyboard.press_and_release('delete')  # Delete selected text
                time.sleep(0.1)  # Small delay
                keyboard.write(result)  # Write the new text
                show_status("Text refined successfully!")
            else:
                show_status("Failed to process text. Please try again.", 3)
        
    except Exception as e:
        show_status(f"Error: {str(e)}", 5)
    finally:
        state['is_listening'] = False

def main():
    """Main application entry point."""
    print("Project Orator - Minimal Working Version")
    print(f"Dictation Hotkey: {CONFIG['hotkey_dictate']}")
    print(f"Refine Hotkey: {CONFIG['hotkey_refine']}")
    print("Press Ctrl+C to exit\n")
    
    # Set up hotkeys
    keyboard.add_hotkey(CONFIG['hotkey_dictate'], on_dictate)
    keyboard.add_hotkey(CONFIG['hotkey_refine'], on_refine)
    
    # Keep the script running
    try:
        keyboard.wait()
    except KeyboardInterrupt:
        print("\nExiting...")
        sys.exit(0)

if __name__ == "__main__":
    main()