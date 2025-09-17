# Project Structure

This document describes the organization of the AI Text Assistant project.

## Directory Structure

```
HAR_01_Clipboard_AI/
├── src/                    # Source code directory
│   └── ai_assistant.py    # Main application file
├── config/                 # Configuration files
│   └── settings.py        # Application settings and constants
├── assets/                 # Static assets (icons, images, etc.)
├── docs/                   # Documentation
│   └── PROJECT_STRUCTURE.md
├── launch.py              # Main launcher script
├── launch.bat             # Windows batch file launcher
├── requirements.txt       # Python dependencies
└── README.md             # Main documentation
```

## File Descriptions

### Core Application Files

- **`src/ai_assistant.py`**: Main application file containing all the core functionality
  - Global hotkey detection
  - Voice recording and speech recognition
  - AI API integration
  - System tray integration
  - GUI components

- **`config/settings.py`**: Configuration file containing all application settings
  - API keys and URLs
  - Hotkey definitions
  - UI colors and styling
  - Audio and API parameters

### Launcher Files

- **`launch.py`**: Python launcher script that sets up the correct Python path
- **`launch.bat`**: Windows batch file for easy launching

### Documentation

- **`README.md`**: Main documentation with installation and usage instructions
- **`docs/PROJECT_STRUCTURE.md`**: This file, describing the project organization

### Dependencies

- **`requirements.txt`**: Lists all required Python packages with version constraints

## Configuration

All configuration is centralized in `config/settings.py`. This includes:

- **API Configuration**: Gemini API key and endpoint
- **Hotkey Configuration**: Start and stop hotkeys
- **UI Configuration**: Colors, fonts, and window settings
- **Audio Configuration**: Timeout and phrase limits
- **System Tray Configuration**: Icon and tooltip settings

## Benefits of This Structure

1. **Separation of Concerns**: Code, configuration, and documentation are clearly separated
2. **Maintainability**: Easy to find and modify specific components
3. **Scalability**: Easy to add new features or modules
4. **Portability**: Clear structure makes it easy to move or share the project
5. **Configuration Management**: All settings in one place for easy modification

## Adding New Features

When adding new features:

1. **Core functionality**: Add to `src/ai_assistant.py`
2. **Configuration**: Add new settings to `config/settings.py`
3. **Dependencies**: Update `requirements.txt` if new packages are needed
4. **Documentation**: Update `README.md` and add to `docs/` if needed
