import os
import sys
from pathlib import Path

import uvicorn
from argon2 import PasswordHasher

sys.path.insert(0, str(Path.cwd()))
os.environ["READER_PASSWORD_HASH"] = PasswordHasher().hash("browser-fixture")
uvicorn.run("app.main:app", host="127.0.0.1", port=8081, access_log=False)
