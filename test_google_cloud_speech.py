import os
import io
import sys
from google.cloud import speech
from config.ai_config import GOOGLE_APPLICATION_CREDENTIALS

def test_google_cloud_speech():
    # Set the environment variable
    os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = GOOGLE_APPLICATION_CREDENTIALS
    print(f"Using credentials from: {GOOGLE_APPLICATION_CREDENTIALS}")
    
    # Initialize the client
    try:
        client = speech.SpeechClient()
        print("Successfully initialized Google Cloud Speech client")
    except Exception as e:
        print(f"Error initializing client: {str(e)}")
        return False
    
    # Configure the audio settings
    config = speech.RecognitionConfig(
        encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
        sample_rate_hertz=16000,
        language_code="en-US",
    )
    
    print("\n=== Microphone Test ===")
    print("1. Make sure your microphone is connected and working.")
    print("2. When prompted, speak clearly into the microphone.")
    print("3. Speak for up to 5 seconds after the tone.")
    input("\nPress Enter to start recording...")
    
    try:
        import pyaudio
        import wave
        
        # Audio recording parameters
        FORMAT = pyaudio.paInt16
        CHANNELS = 1
        RATE = 16000
        CHUNK = 1024
        RECORD_SECONDS = 5
        
        # Initialize PyAudio
        audio = pyaudio.PyAudio()
        
        print("Recording... (speak now)")
        
        # Start recording
        stream = audio.open(
            format=FORMAT,
            channels=CHANNELS,
            rate=RATE,
            input=True,
            frames_per_buffer=CHUNK
        )
        
        frames = []
        
        # Record for the specified number of seconds
        for i in range(0, int(RATE / CHUNK * RECORD_SECONDS)):
            data = stream.read(CHUNK)
            frames.append(data)
        
        print("Recording complete. Processing...")
        
        # Stop and close the stream
        stream.stop_stream()
        stream.close()
        audio.terminate()
        
        # Convert audio data to bytes
        audio_data = b''.join(frames)
        
        # Create audio object
        audio_content = speech.RecognitionAudio(content=audio_data)
        
        # Make the API request
        try:
            response = client.recognize(config=config, audio=audio_content)
            
            # Print the transcription
            print("\n=== Transcription Results ===")
            for result in response.results:
                print(f"Transcription: {result.alternatives[0].transcript}")
            
            return True
            
        except Exception as e:
            print(f"Error during speech recognition: {str(e)}")
            return False
            
    except ImportError:
        print("PyAudio is required for microphone input. Installing...")
        try:
            import pip
            pip.main(['install', 'pyaudio'])
            print("PyAudio installed. Please run the script again.")
        except:
            print("Failed to install PyAudio. Please install it manually with: pip install pyaudio")
            return False
    except Exception as e:
        print(f"Error during recording: {str(e)}")
        return False

if __name__ == "__main__":
    test_google_cloud_speech()
    print("\nTest complete. Press Enter to exit...")
    input()
