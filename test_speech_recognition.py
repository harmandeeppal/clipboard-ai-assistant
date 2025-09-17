import os
import speech_recognition as sr
from config.ai_config import GOOGLE_APPLICATION_CREDENTIALS

def test_speech_recognition():
    # Check if credentials file exists
    if not os.path.exists(GOOGLE_APPLICATION_CREDENTIALS):
        print(f"Error: Credentials file not found at {GOOGLE_APPLICATION_CREDENTIALS}")
        return False
    
    # Set the environment variable
    os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = GOOGLE_APPLICATION_CREDENTIALS
    print(f"Using credentials from: {GOOGLE_APPLICATION_CREDENTIALS}")
    
    # Initialize recognizer
    recognizer = sr.Recognizer()
    
    print("=== Speech Recognition Test ===")
    print("1. Make sure your microphone is connected and working.")
    print("2. When you see 'Listening...', speak clearly into the microphone.")
    print("3. Speak for up to 5 seconds.")
    print("4. The system will then attempt to transcribe your speech.")
    print("\nPress Enter to start recording...")
    input()
    
    try:
        with sr.Microphone() as source:
            print("Adjusting for ambient noise (please wait 1 second)...")
            recognizer.adjust_for_ambient_noise(source, duration=1.0)
            print("Listening... (speak now)")
            
            # Listen for audio input with a 5-second timeout
            audio = recognizer.listen(source, timeout=5, phrase_time_limit=5)
            
            print("Processing your speech...")
            
            try:
                # Use Google Cloud Speech-to-Text
                text = recognizer.recognize_google_cloud(
                    audio,
                    language='en-US',
                    preferred_phrases=["test", "hello", "speech recognition"]
                )
                
                print("\n=== Transcription Result ===")
                print(f"You said: {text}")
                return True
                
            except sr.UnknownValueError:
                print("Google Cloud Speech could not understand the audio")
            except sr.RequestError as e:
                print(f"Could not request results from Google Cloud Speech service; {e}")
            except Exception as e:
                print(f"Error: {str(e)}")
                
    except Exception as e:
        print(f"Error during recording: {str(e)}")
    
    return False

if __name__ == "__main__":
    test_speech_recognition()
    print("\nTest complete. Press Enter to exit...")
    input()
