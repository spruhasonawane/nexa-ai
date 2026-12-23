# NEXA AI – Intelligent Web Assistant

NEXA AI is an AI-powered web assistant developed using Python and Flask. It brings multiple intelligent features together in one web application to simplify everyday tasks and improve productivity.

## Features

- **AI Chat Assistant** – Interact with an AI-powered chatbot.
- **Task Management** – Add and manage daily tasks.
- **Weather Updates** – Get weather information.
- **AI Image Generation** – Generate images using AI models.
- **Web Search** – Search for information online.
- **File Operations** – Open files through the assistant.
- **Daily Briefing** – Access useful daily information.
- **Automation** – Perform supported tasks through the web interface.

## Technologies Used

- Python
- Flask
- HTML, CSS and JavaScript
- SQLite
- Groq API
- Hugging Face API
- OpenWeatherMap API

## Project Structure

```text
nexa-ai/
├── app.py
├── migrate_db.py
├── config.env.example
├── .gitignore
├── generated/
├── static/
└── templates/
```

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/spruhasonawane/nexa-ai.git
cd nexa-ai
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

### 3. Activate the environment (Windows)

```bash
venv\Scripts\activate
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure API keys

Create a `config.env` file in the project root and add your own API credentials.

Refer to `config.env.example` for the required variable names.

Never upload actual API keys or tokens.

### 6. Run the application

```bash
python app.py
```

Open your browser at:

```text
http://127.0.0.1:5000
```

## Security

- API keys are stored locally in environment configuration.
- Secret files are excluded using `.gitignore`.
- Never commit personal credentials or sensitive data.

## Future Improvements

- Enhanced AI capabilities.
- More automation features.
- Improved user experience.
- Additional integrations.

## Author

**Spruha Sonawane**

GitHub: [@spruhasonawane](https://github.com/spruhasonawane)

---

*Built with Python, AI and a passion for exploring emerging technologies.*
