# AI Text Assistant - AutoHotkey Alternative

A Python script that replicates the functionality of an AutoHotkey-based AI text assistant. It runs continuously in the background and listens for a global hotkey to process selected text using Google's Gemini AI.

## Features

- **Global Hotkey Detection**: Works with `Ctrl+Alt+Right Arrow` from any application
- **Automatic Text Selection**: Copies selected text and replaces it with AI-generated content
- **Voice & Text Input**: Real-time voice recording or text input with popup display
- **Google Gemini Integration**: Uses the latest Gemini 1.5 Flash model
- **System Tray Integration**: Minimize to system tray with easy access controls
- **Lightweight Popup**: Minimal, sleek popup similar to Windows speech recognizer
- **Improved Hotkeys**: Use Enter key to finish voice recording (instead of Ctrl+Alt+Left Arrow)
- **Error Handling**: Comprehensive error handling and user feedback
- **Background Operation**: Runs silently without interfering with other applications
- **Organized Structure**: Clean project organization with separate config and source files

## Installation

### 1. Install Python Dependencies

```bash
pip install -r requirements.txt
```

Or install manually:
```bash
pip install keyboard pyperclip requests speech_recognition pyaudio pystray pillow
```

**Note for pyaudio**: This package may require additional system dependencies:
- **Ubuntu/Debian**: `sudo apt-get install portaudio19-dev python3-pyaudio`
- **macOS**: `brew install portaudio`
- **Windows**: Should work directly with pip

### 2. Get Google Gemini API Key

1. Visit [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Sign in with your Google account
3. Create a new API key
4. Copy the API key

### 3. Configure the Script

1. Open `config/settings.py` in a text editor
2. Find the line: `GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"`
3. Replace `"YOUR_GEMINI_API_KEY"` with your actual API key
4. Save the file

## Usage

### Running the Script

**Option 1: Using the launcher (Recommended)**
```bash
python launch.py
```

**Option 2: Using the batch file (Windows)**
```bash
launch.bat
```

**Option 3: Direct execution**
```bash
python src/ai_assistant.py
```

The script will:
1. Check dependencies and API key configuration
2. Display startup information
3. Run silently in the background (no visible window)
4. Listen for the hotkey to show lightweight popup
5. Appear in the system tray for easy access

### Using the Assistant

#### **Hold-to-Record Mode (Recommended)**
1. **Select Text**: Highlight any text in any application
2. **Hold Hotkey**: Hold `Ctrl+Alt+Right Arrow` to start recording
3. **Speak Command**: Speak your command while holding the key
4. **Release Key**: Release the key to automatically process the command
5. **Get Results**: The AI will process your text and replace the selection

#### **Popup Mode (Alternative)**
1. **Select Text**: Highlight any text in any application
2. **Trigger Hotkey**: Press `Ctrl+Alt+Right Arrow` once
3. **Enter Command**: 
   - **Voice**: Start speaking immediately (voice will appear in the text area)
   - **Text**: Type your command directly in the text area
   - **Both**: You can mix voice and text input seamlessly
4. **Process**: Press `Enter` to process the command
5. **Get Results**: The AI will process your text and replace the selection

### System Tray Controls

The application runs in the system tray with the following options:
- **Show**: Bring the main window to the front
- **Minimize**: Hide the main window to the tray
- **Quit**: Exit the application completely

The main window includes:
- **Minimize Button**: Hide to system tray
- **Close Button**: Exit the application
- **Status Display**: Shows current operation status

### Example Voice Commands

You can speak any of these commands naturally:

- **"Rewrite this more professionally"**
- **"Fix grammar and spelling"**
- **"Make this shorter"**
- **"Translate to Spanish"**
- **"Summarize this text"**
- **"Make this more casual"**
- **"Add more detail to this"**
- **"Change the tone to be more formal"**
- **"Explain this in simpler terms"**

**Input Tips:**
- A lightweight popup appears when you press `Ctrl+Alt+Right Arrow`
- Voice recording starts automatically when the popup opens
- **Voice Input**: Speak clearly and see real-time transcription
- **Text Input**: Type directly (stops voice recording automatically)
- **Mixed Input**: You can speak and type in the same session
- Press `Enter` to execute the command (popup closes automatically)
- Press `Escape` to cancel and close the popup
- The system automatically adjusts for ambient noise

## Stopping the Script

**Option 1: Using the GUI**
- Click the "Close" button in the main window, or
- Right-click the system tray icon and select "Quit"

**Option 2: Using the terminal**
- Press `Ctrl+C` in the terminal where the script is running, or
- Close the terminal window

## Troubleshooting

### Common Issues

1. **"Missing dependency" error**
   - Run: `pip install keyboard pyperclip requests`

2. **"Please configure your Gemini API key"**
   - Make sure you've replaced `YOUR_GEMINI_API_KEY` with your actual API key

3. **Hotkey not working**
   - Make sure the script is running and no other application is using the same hotkey
   - On some systems, you may need to run as administrator

4. **Dialog not appearing**
   - Make sure no other application is blocking the popup
   - Try clicking on the taskbar icon of the script

5. **API errors**
   - Check your internet connection
   - Verify your API key is correct and has sufficient quota
   - Check the Google AI Studio for any service issues

### System Requirements

- **Operating System**: Windows, macOS, or Linux
- **Python**: 3.7 or higher
- **Internet Connection**: Required for API calls
- **Permissions**: May require administrator privileges for global hotkeys on some systems

## Security Notes

- Your API key is stored in plain text in the script file
- Keep your API key secure and don't share it
- The script only sends text to Google's servers when you explicitly trigger it
- No data is stored locally beyond the current session

## License

This project is provided as-is for educational and personal use.
