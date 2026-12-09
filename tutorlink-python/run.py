import os
from dotenv import load_dotenv
from tutorlink import create_app

load_dotenv()
app = create_app()

if __name__ == "__main__":
    debug_mode = os.getenv("FLASK_DEBUG", "1") == "1"
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=debug_mode)
