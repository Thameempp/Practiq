# Run the backend

Run these commands from the `backend` directory. Python 3.13 is used by the
existing development environment.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Create a local environment file if you do not already have one:

```bash
cp -n .env.example .env
```

Set `GROQ_API_KEY`, `GOOGLE_API_KEY`, and `PINECONE_API_KEY` in `.env` to your
provider credentials.

Start the backend:

```bash
python main.py
```

